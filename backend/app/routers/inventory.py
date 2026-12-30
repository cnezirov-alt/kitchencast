from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Batch, Ingredient, Restaurant, StockMovement, User
from ..security import current_user
from ..services import planning, stock
from ..services.access import ALL, MANAGERS, PURCHASING, require_guid, require_member

router = APIRouter(prefix="/api/restaurants/{rid}", tags=["inventory"])


class ReceiveIn(BaseModel):
    ingredient_id: str
    quantity: float = Field(ge=0.001, le=1_000_000, allow_inf_nan=False)
    unit_cost: float | None = Field(default=None, ge=0, le=100_000, allow_inf_nan=False)


class CountIn(BaseModel):
    ingredient_id: str
    counted: float = Field(ge=0, le=1_000_000, allow_inf_nan=False)


def _ingredient(db: Session, rid: str, iid: str) -> Ingredient:
    i = db.get(Ingredient, require_guid(iid))
    if i is None or i.restaurant_id != rid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingredient not found.")
    return i


@router.get("/stock")
def stock_view(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, MANAGERS)
    rows = db.execute(text(
        "SELECT s.ingredient_id, s.name, s.unit, s.on_hand, s.stock_value, s.next_expiry, s.shelf_life_days, "
        "sp.name AS supplier FROM v_ingredient_stock s LEFT JOIN suppliers sp ON sp.id = s.supplier_id "
        "WHERE s.restaurant_id = :r ORDER BY s.name"), {"r": bytes.fromhex(m.restaurant_id)}).all()
    return [{"ingredient_id": r.ingredient_id.hex(), "name": r.name, "unit": r.unit, "on_hand": float(r.on_hand),
             "value": round(float(r.stock_value), 2), "next_expiry": r.next_expiry.isoformat() if r.next_expiry else None,
             "supplier": r.supplier} for r in rows]


@router.get("/alerts")
def alerts(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, ALL)
    return planning.expiry_alerts(db, m.restaurant_id)


@router.get("/ingredients/{iid}/batches")
def batches(rid: str, iid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, MANAGERS)
    ing = _ingredient(db, m.restaurant_id, iid)
    rows = db.scalars(select(Batch).where(Batch.ingredient_id == ing.id).order_by(Batch.expires_at.desc())).all()
    return [{"id": b.id, "qty_received": b.qty_received, "qty_remaining": b.qty_remaining, "unit_cost": b.unit_cost,
             "received_at": b.received_at.isoformat(), "expires_at": b.expires_at.isoformat(),
             "from_order": b.po_line_id is not None} for b in rows]


@router.post("/stock/receive", status_code=status.HTTP_201_CREATED)
def receive(rid: str, body: ReceiveIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, PURCHASING)
    rest = db.get(Restaurant, m.restaurant_id)
    ing = _ingredient(db, m.restaurant_id, body.ingredient_id)
    b = stock.receive(db, ing, body.quantity, body.unit_cost if body.unit_cost is not None else ing.cost_per_unit,
                      user.id, tz=rest.timezone if rest else "Asia/Baku")
    db.commit()
    return {"batch_id": b.id, "on_hand": stock.on_hand(db, ing.id)}


@router.post("/stock/count")
def count(rid: str, body: CountIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, PURCHASING)
    rest = db.get(Restaurant, m.restaurant_id)
    ing = _ingredient(db, m.restaurant_id, body.ingredient_id)
    diff = stock.count(db, ing, body.counted, user.id, tz=rest.timezone if rest else "Asia/Baku")
    db.commit()
    return {"difference": diff, "on_hand": stock.on_hand(db, ing.id)}


@router.get("/stock/movements")
def movements(rid: str, ingredient_id: str | None = None, limit: int = Query(200, ge=1, le=1000),
              user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, MANAGERS)
    q = (select(StockMovement, Ingredient.name, Ingredient.unit).join(Ingredient)
         .where(Ingredient.restaurant_id == m.restaurant_id))
    if ingredient_id:
        q = q.where(StockMovement.ingredient_id == require_guid(ingredient_id))
    rows = db.execute(q.order_by(StockMovement.created_at.desc()).limit(limit)).all()
    return [{"id": mv.id, "ingredient": name, "unit": unit, "type": mv.movement_type, "quantity": mv.quantity,
             "unit_cost": mv.unit_cost, "business_date": mv.business_date.isoformat(), "batch_id": mv.batch_id,
             "waste_id": mv.waste_id, "created_at": mv.created_at.isoformat()} for mv, name, unit in rows]
