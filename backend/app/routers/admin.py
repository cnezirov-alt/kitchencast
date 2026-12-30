import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..db import get_session, set_context
from ..models import AuditLog, DemandForecast, ModelVersion, Restaurant, User
from ..security import require_admin
from ..services.access import require_guid

router = APIRouter(prefix="/api/admin", tags=["admin"])
TABLES = ("USERS", "RESTAURANTS", "MEMBERSHIPS", "SUPPLIERS", "INGREDIENTS", "DISHES", "RECIPE_ITEMS",
          "MODEL_REGISTRY", "DAILY_PLANNING_INPUTS", "SALES_RECORDS", "DEMAND_FORECASTS", "PURCHASE_ORDERS",
          "PO_LINES", "INGREDIENT_BATCHES", "WASTE_LOGS", "STOCK_MOVEMENTS", "AUDIT_LOG")


class UserPatch(BaseModel):
    is_active: bool


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "is_admin": u.is_admin, "is_active": u.is_active,
            "deleted": u.deleted_at is not None}


def _user(db: Session, admin: User, uid: str) -> User:
    uid = require_guid(uid)
    if uid == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own account here.")
    u = db.get(User, uid)
    if u is None or u.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")
    return u


@router.get("/users")
def users(admin: User = Depends(require_admin), db: Session = Depends(get_session)):
    return [user_out(u) for u in db.scalars(select(User).where(User.deleted_at.is_(None)).order_by(User.created_at))]


@router.patch("/users/{uid}")
def activate(uid: str, body: UserPatch, admin: User = Depends(require_admin), db: Session = Depends(get_session)):
    u = _user(db, admin, uid)
    u.is_active = body.is_active
    if not body.is_active:
        u.token_version += 1
    db.add(AuditLog(actor_email=admin.email, action="ACTIVATE" if body.is_active else "DEACTIVATE", entity="USER",
                    entity_id=u.id, details={"email": u.email}))
    db.commit()
    return user_out(u)


@router.delete("/users/{uid}", status_code=status.HTTP_204_NO_CONTENT)
def delete(uid: str, admin: User = Depends(require_admin), db: Session = Depends(get_session)):
    u = _user(db, admin, uid)
    db.add(AuditLog(actor_email=admin.email, action="DELETE", entity="USER", entity_id=u.id, details={"email": u.email}))
    from ..models import Membership
    for m in db.scalars(select(Membership).join(Restaurant).where(Membership.user_id == u.id, Restaurant.deleted_at.is_(None))):
        if m.role == "OWNER" and db.scalar(select(func.count()).select_from(Membership).where(
                Membership.restaurant_id == m.restaurant_id, Membership.role == "OWNER")) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "This user is the last owner of a restaurant; "
                                                          "make someone else owner first.")
        db.delete(m)
    u.email = f"deleted-{u.id[:12]}@deleted.invalid"
    u.full_name, u.is_active, u.totp_secret, u.is_admin = "Deleted user", False, None, False
    u.password_hash, u.deleted_at = "!", datetime.now(timezone.utc)
    u.token_version += 1
    db.commit()


@router.get("/restaurants")
def restaurants(admin: User = Depends(require_admin), db: Session = Depends(get_session)):
    rows = db.execute(text(
        "SELECT r.id, r.name, r.city, r.currency, r.plan_tier, "
        " (SELECT COUNT(*) FROM memberships m WHERE m.restaurant_id = r.id) members, "
        " (SELECT COUNT(*) FROM dishes d WHERE d.restaurant_id = r.id AND d.is_active = 1) dishes, "
        " (SELECT NVL(SUM(w.waste_value), 0) FROM v_waste_summary w WHERE w.restaurant_id = r.id) waste_value, "
        " (SELECT ROUND(SUM(a.wmape * a.rows_scored) / NULLIF(SUM(a.rows_scored), 0), 4) "
        "    FROM v_forecast_accuracy a WHERE a.restaurant_id = r.id) wmape "
        "FROM restaurants r WHERE r.deleted_at IS NULL ORDER BY r.name")).all()
    return [{"id": r.id.hex(), "name": r.name, "city": r.city, "currency": r.currency, "plan_tier": r.plan_tier,
             "members": int(r.members), "dishes": int(r.dishes), "waste_value": float(r.waste_value),
             "wmape": float(r.wmape) if r.wmape is not None else None}
            for r in rows]


@router.get("/health")
def health(admin: User = Depends(require_admin), db: Session = Depends(get_session)):
    t = time.perf_counter()
    db.execute(text("SELECT 1 FROM dual"))
    ping_ms = round((time.perf_counter() - t) * 1000, 1)
    counts = {n: db.execute(text(f"SELECT COUNT(*) FROM {n}")).scalar_one() for n in TABLES}
    since = text("SYSTIMESTAMP - INTERVAL '1' DAY")
    recent = db.scalar(select(func.count()).select_from(DemandForecast).where(DemandForecast.generated_at > since))
    avg_ms = db.scalar(select(func.avg(DemandForecast.duration_ms)).where(DemandForecast.generated_at > since))
    models = db.execute(select(Restaurant.name, ModelVersion.version, ModelVersion.wmape, ModelVersion.coverage)
                        .join(Restaurant, Restaurant.id == ModelVersion.restaurant_id)
                        .where(ModelVersion.is_active == 1, Restaurant.deleted_at.is_(None))).all()
    job = db.execute(text("SELECT state, TO_CHAR(next_run_date, 'YYYY-MM-DD HH24:MI') FROM user_scheduler_jobs "
                          "WHERE job_name = 'PURGE_ARCHIVED_DATA_JOB'")).first()
    return {"db": "ok", "db_ping_ms": ping_ms, "tables": counts, "forecasts_last_24h": recent,
            "avg_forecast_ms": None if avg_ms is None else round(float(avg_ms), 1),
            "active_models": [{"restaurant": n, "version": v, "wmape": w, "coverage": c} for n, v, w, c in models],
            "purge_job": {"state": job[0], "next_run": job[1]} if job else None}


@router.get("/audit")
def audit(limit: int = 100, admin: User = Depends(require_admin), db: Session = Depends(get_session)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(max(limit, 1), 500))).all()
    return [{"id": a.id, "created_at": a.created_at.isoformat(), "user": a.actor_email, "action": a.action,
             "entity": a.entity, "entity_id": a.entity_id, "restaurant_id": a.restaurant_id, "details": a.details}
            for a in rows]
