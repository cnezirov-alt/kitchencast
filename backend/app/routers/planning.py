from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import DemandForecast, Dish, PlanningInput, Restaurant, User
from ..schemas import Slot, Weather
from ..security import current_user
from ..services import az_calendar, importer, planning, stock, weather_sync
from ..services.access import ALL, KITCHEN, require_guid, require_member

router = APIRouter(prefix="/api/restaurants/{rid}", tags=["planning"])
MAX_UPLOAD = 5 * 1024 * 1024


class InputIn(BaseModel):
    target_date: date
    meal_slot: Slot
    weather: Weather = "SUNNY"
    special_event: bool = False
    is_promotion: bool = False
    confirmed_covers: int = Field(default=0, ge=0, le=99999)
    notes: str | None = Field(default=None, max_length=400)


class OverrideIn(BaseModel):
    min: int | None = Field(default=None, ge=0, le=99999)
    target: int | None = Field(default=None, ge=0, le=99999)
    max: int | None = Field(default=None, ge=0, le=99999)

    @model_validator(mode="after")
    def all_or_none(self):
        vals = (self.min, self.target, self.max)
        if any(v is None for v in vals) and any(v is not None for v in vals):
            raise ValueError("Give min, target and max together, or none of them to remove the override.")
        return self


class EodIn(BaseModel):
    day: date | None = None


def _restaurant(db: Session, user: User, rid: str, roles) -> Restaurant:
    m = require_member(db, user, rid, roles)
    return db.get(Restaurant, m.restaurant_id)


@router.get("/inputs")
def inputs(rid: str, start: date | None = None, days: int = Query(14, ge=1, le=31),
           user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, ALL)
    start = start or stock.business_date()
    planning.ensure_auto_inputs(db, r, start, days)
    db.commit()
    rows = planning.inputs_for(db, r.id, start, days)
    zone = r.location_zone or "TOURIST"
    out = []
    for k in range(days):
        d = start + timedelta(days=k)
        for s in ("BREAKFAST", "LUNCH", "DINNER"):
            out.append(planning.serialize_input(d, s, rows.get((d, s)), zone))
    return out


@router.post("/inputs/sync")
def sync_inputs(rid: str, overwrite_manual: bool = Query(False),
                user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    out = planning.sync_external_inputs(db, r, stock.business_date(), planning.HORIZON_DAYS,
                                        overwrite_manual=overwrite_manual)
    db.commit()
    return out


@router.put("/inputs")
def save_input(rid: str, body: InputIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    x = db.scalar(select(PlanningInput).where(PlanningInput.restaurant_id == r.id,
                                              PlanningInput.target_date == body.target_date,
                                              PlanningInput.meal_slot == body.meal_slot))
    if x is None:
        x = PlanningInput(restaurant_id=r.id, target_date=body.target_date, meal_slot=body.meal_slot)
        db.add(x)
    for k, v in body.model_dump(exclude={"target_date", "meal_slot"}).items():
        setattr(x, k, v)
    x.is_manual = True
    if x.temp_max_c is None:
        lat, lon = weather_sync.resolve_coords(r.city, r.latitude, r.longitude)
        wx_map, _ = weather_sync.fetch_daily_weather(lat, lon, body.target_date, 1)
        wx = wx_map[body.target_date]
        x.temp_max_c = wx["temp_max_c"]
        x.precip_mm = wx["precip_mm"]
    ev = az_calendar.day_event(body.target_date)
    x.auto_reason = ev["code"] if ev else None
    planning.generate(db, r, body.target_date, 1)
    db.commit()
    return {"status": "saved"}


@router.get("/plan")
def prep_plan(rid: str, day: date | None = None, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, ALL)
    out = planning.plan(db, r, day or stock.business_date())
    db.commit()
    return out


@router.post("/forecast")
def regenerate(rid: str, start: date | None = None, days: int = Query(14, ge=1, le=31),
               user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    n = planning.generate(db, r, start or stock.business_date(), min(days, planning.HORIZON_DAYS))
    db.commit()
    return {"forecasts": n}


@router.get("/forecasts")
def forecasts(rid: str, start: date | None = None, days: int = Query(14, ge=1, le=31),
              user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, ALL)
    start = start or stock.business_date()
    rows = db.execute(select(DemandForecast, Dish.name).join(Dish).where(
        Dish.restaurant_id == r.id, DemandForecast.forecast_date >= start,
        DemandForecast.forecast_date < start + timedelta(days=days))
        .order_by(DemandForecast.forecast_date, DemandForecast.meal_slot, Dish.name)).all()
    return [{"id": f.id, "date": f.forecast_date.isoformat(), "slot": f.meal_slot, "dish": name,
             "effective": list(f.effective), "model": [f.p10_portions, f.p50_portions, f.p90_portions],
             "actual": f.actual_qty} for f, name in rows]


@router.put("/forecasts/{fid}/override")
def override(rid: str, fid: str, body: OverrideIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    f = db.get(DemandForecast, require_guid(fid))
    if f is None or db.get(Dish, f.dish_id).restaurant_id != r.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Forecast not found.")
    planning.set_override(db, f, body.min, body.target, body.max, user.id)
    db.commit()
    return {"effective": list(f.effective)}


@router.get("/accuracy")
def accuracy(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    return planning.accuracy(db, r.id)


@router.post("/models/retrain")
def retrain(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    out = planning.retrain(db, r)
    db.commit()
    return out


@router.post("/sales/import")
def import_sales(rid: str, file: UploadFile = File(...), user: User = Depends(current_user),
                 db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    content = file.file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The file is larger than 5 MB.")
    report = importer.import_csv(db, r, content)
    if report.get("error"):
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, report["error"])
    if report["imported"] > 0 or report["updated"] > 0:
        planning.backfill_imported_accuracy(db, r)
        planning.sync_external_inputs(db, r, stock.business_date(), planning.HORIZON_DAYS, overwrite_manual=False)
    db.commit()
    return report


@router.post("/eod")
def end_of_day(rid: str, body: EodIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    r = _restaurant(db, user, rid, KITCHEN)
    out = planning.eod_close(db, r, body.day or stock.business_date(), user.id)
    db.commit()
    return out
