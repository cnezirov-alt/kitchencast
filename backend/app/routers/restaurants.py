from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_session
from ..models import Membership, PurchaseOrder, Restaurant, User
from ..schemas import LocationZone, RestaurantType, Role, TrimmedName
from ..security import current_user
from ..services import planning, tiers, weather_sync
from ..services.access import ALL, OWNER_ONLY, protect_last_owner, require_guid, require_member

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


class RestaurantIn(BaseModel):
    name: TrimmedName
    city: str | None = Field(default=None, max_length=60)
    restaurant_type: RestaurantType = "Casual Dining"
    currency: str = Field(default="AZN", pattern="^[A-Z]{3}$")
    vat_rate: float = Field(default=0.18, ge=0.0, le=0.50, allow_inf_nan=False)
    plan_tier: str = Field(default="STARTER", pattern="^(STARTER|PRO|CHAIN)$")
    location_zone: LocationZone = "TOURIST"
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)


class MemberIn(BaseModel):
    email: str = Field(max_length=255)
    role: Role


class RoleIn(BaseModel):
    role: Role


def out(db: Session, r: Restaurant, role: str | None = None) -> dict:
    return {"id": r.id, "name": r.name, "city": r.city, "restaurant_type": r.restaurant_type, "currency": r.currency,
            "vat_rate": float(r.vat_rate), "plan_tier": r.plan_tier, "location_zone": r.location_zone or "TOURIST",
            "latitude": float(r.latitude) if r.latitude is not None else None,
            "longitude": float(r.longitude) if r.longitude is not None else None,
            "timezone": r.timezone, "role": role,
            "business_date": get_settings().business_date.isoformat(),
            "tier_info": tiers.tier_summary(db, r)}


@router.get("")
def my_restaurants(user: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = db.execute(select(Restaurant, Membership.role).join(Membership, Membership.restaurant_id == Restaurant.id)
                      .where(Membership.user_id == user.id, Restaurant.deleted_at.is_(None))
                      .order_by(Restaurant.name)).all()
    return [out(db, r, role) for r, role in rows]


@router.get("/hq")
def chain_hq(user: User = Depends(current_user), db: Session = Depends(get_session)):
    rows = db.execute(
        select(Restaurant, Membership.role)
        .join(Membership, Membership.restaurant_id == Restaurant.id)
        .where(
            Membership.user_id == user.id,
            Membership.role.in_(("OWNER", "CHEF")),
            Restaurant.deleted_at.is_(None),
        )
        .order_by(Restaurant.name)
    ).all()
    branches = []
    pending_orders = []
    tot_stock = 0.0
    tot_waste = 0.0
    tot_alerts = 0
    tot_red = 0
    for r, role in rows:
        rb = bytes.fromhex(r.id)
        stock_val = float(db.execute(
            text("SELECT NVL(SUM(stock_value), 0) FROM v_ingredient_stock WHERE restaurant_id = :r"), {"r": rb}
        ).scalar() or 0)
        waste_val = float(db.execute(
            text("SELECT NVL(SUM(waste_value), 0) FROM v_waste_summary WHERE restaurant_id = :r"), {"r": rb}
        ).scalar() or 0)
        alerts = planning.expiry_alerts(db, r.id)
        red_cnt = sum(1 for a in alerts if a["level"] in ("RED", "EXPIRED"))
        acc = planning.accuracy(db, r.id)
        drafts = db.scalars(
            select(PurchaseOrder).where(PurchaseOrder.restaurant_id == r.id, PurchaseOrder.status == "DRAFT")
            .order_by(PurchaseOrder.created_at.desc())
        ).all()
        for po in drafts:
            pending_orders.append({
                "id": po.id, "number": po.id[:8].upper(), "restaurant_id": r.id, "restaurant_name": r.name,
                "currency": r.currency, "supplier": po.supplier.name, "supplier_phone": po.supplier.phone,
                "subtotal": po.subtotal, "vat_amount": po.vat_amount, "total_cost": po.total_cost,
                "order_date": po.order_date.isoformat(), "can_approve": role == "OWNER",
                "lines_count": len(po.lines),
            })
        tot_stock += stock_val
        tot_waste += waste_val
        tot_alerts += len(alerts)
        tot_red += red_cnt
        branches.append({
            "id": r.id, "name": r.name, "city": r.city, "restaurant_type": r.restaurant_type,
            "location_zone": r.location_zone or "TOURIST",
            "plan_tier": r.plan_tier, "currency": r.currency, "role": role,
            "stock_value": round(stock_val, 2), "waste_value": round(waste_val, 2),
            "alert_count": len(alerts), "red_alerts": red_cnt, "pending_pos": len(drafts),
            "wmape": acc["overall"]["wmape"] if acc["overall"] else None,
            "coverage": acc["overall"]["coverage"] if acc["overall"] else None,
            "channels": acc["channels"],
        })
    return {
        "branch_count": len(branches),
        "total_stock_value": round(tot_stock, 2),
        "total_waste_value": round(tot_waste, 2),
        "total_alerts": tot_alerts,
        "red_alerts": tot_red,
        "pending_pos_count": len(pending_orders),
        "branches": branches,
        "pending_orders": pending_orders,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create(body: RestaurantIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    data = body.model_dump()
    if data["latitude"] is None or data["longitude"] is None:
        data["latitude"], data["longitude"] = weather_sync.resolve_coords(data["city"], data["latitude"], data["longitude"])
    r = Restaurant(**data)
    db.add(r)
    db.flush()
    db.add(Membership(restaurant_id=r.id, user_id=user.id, role="OWNER"))
    db.commit()
    return out(db, r, "OWNER")


@router.get("/{rid}")
def get(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, ALL)
    return out(db, db.get(Restaurant, m.restaurant_id), m.role)


@router.put("/{rid}")
def update(rid: str, body: RestaurantIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, OWNER_ONLY)
    r = db.get(Restaurant, m.restaurant_id)
    prev = (r.location_zone, r.city, r.latitude, r.longitude)
    data = body.model_dump()
    city_changed = (data["city"] or "").strip().lower() != (r.city or "").strip().lower()
    if data["latitude"] is None or data["longitude"] is None or (city_changed and data["latitude"] == r.latitude and data["longitude"] == r.longitude):
        data["latitude"], data["longitude"] = weather_sync.resolve_coords(data["city"], None if city_changed else data["latitude"], None if city_changed else data["longitude"])
    for k, v in data.items():
        setattr(r, k, v)
    db.flush()
    if (r.location_zone, r.city, r.latitude, r.longitude) != prev:
        planning.sync_external_inputs(db, r, overwrite_manual=False)
    db.commit()
    return out(db, r, m.role)


@router.delete("/{rid}", status_code=status.HTTP_204_NO_CONTENT)
def delete(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, OWNER_ONLY)
    db.get(Restaurant, m.restaurant_id).deleted_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/{rid}/members")
def members(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, ALL)
    rows = db.scalars(select(Membership).where(Membership.restaurant_id == m.restaurant_id)
                      .order_by(Membership.joined_at)).all()
    return [{"id": x.id, "user_id": x.user_id, "email": x.user.email, "full_name": x.user.full_name, "role": x.role,
             "joined_at": x.joined_at.isoformat()} for x in rows]


@router.post("/{rid}/members", status_code=status.HTTP_201_CREATED)
def add_member(rid: str, body: MemberIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, OWNER_ONLY)
    rest = db.get(Restaurant, m.restaurant_id)
    tiers.check_member_allowed(db, rest)
    target = db.scalar(select(User).where(func.lower(User.email) == body.email.strip().lower(),
                                          User.deleted_at.is_(None)))
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No registered user has this e-mail; ask them to register first.")
    if db.scalar(select(Membership).where(Membership.restaurant_id == m.restaurant_id, Membership.user_id == target.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This user is already a member.")
    db.add(Membership(restaurant_id=m.restaurant_id, user_id=target.id, role=body.role))
    db.commit()
    return {"status": "added"}


def _member(db: Session, rid: str, mid: str) -> Membership:
    x = db.get(Membership, require_guid(mid))
    if x is None or x.restaurant_id != rid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found.")
    return x


@router.put("/{rid}/members/{mid}")
def change_role(rid: str, mid: str, body: RoleIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, OWNER_ONLY)
    x = _member(db, m.restaurant_id, mid)
    protect_last_owner(db, x, body.role)
    x.role = body.role
    db.commit()
    return {"status": "updated"}


@router.delete("/{rid}/members/{mid}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(rid: str, mid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, OWNER_ONLY)
    x = _member(db, m.restaurant_id, mid)
    protect_last_owner(db, x, None)
    db.delete(x)
    db.commit()
