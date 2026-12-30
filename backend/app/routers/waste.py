from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import User, WasteLog
from ..schemas import Reason
from ..security import current_user
from ..services import waste
from ..services.access import ALL, KITCHEN, require_guid, require_member

router = APIRouter(prefix="/api/restaurants/{rid}/waste", tags=["waste"])


class WasteIn(BaseModel):
    client_event_id: str = Field(min_length=8, max_length=64)
    dish_id: str | None = None
    ingredient_id: str | None = None
    quantity: float = Field(ge=0.001, le=100000, allow_inf_nan=False)
    reason: Reason


def entry_out(e: WasteLog) -> dict:
    return {"id": e.id, "type": e.entry_type, "dish_id": e.dish_id, "ingredient_id": e.ingredient_id,
            "quantity": e.quantity, "reason": e.reason, "value": e.cost_value, "client_event_id": e.client_event_id}


@router.post("")
def log_waste(rid: str, body: WasteIn, response: Response, user: User = Depends(current_user),
              db: Session = Depends(get_session)):
    m = require_member(db, user, rid, ALL)
    entry, created = waste.log(db, m.restaurant_id, user.id, body.client_event_id, body.reason, body.quantity,
                               require_guid(body.dish_id) if body.dish_id else None,
                               require_guid(body.ingredient_id) if body.ingredient_id else None)
    db.commit()
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return entry_out(entry) | {"duplicate": not created}


@router.post("/{wid}/reverse", status_code=status.HTTP_201_CREATED)
def reverse(rid: str, wid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, KITCHEN)
    e = db.get(WasteLog, require_guid(wid))
    if e is None or e.restaurant_id != m.restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Waste entry not found.")
    rev = waste.reverse(db, e, user.id)
    db.commit()
    return entry_out(rev)


@router.get("/report")
def report(rid: str, start: date | None = None, end: date | None = None, user: User = Depends(current_user),
           db: Session = Depends(get_session)):
    m = require_member(db, user, rid, KITCHEN)
    return waste.report(db, m.restaurant_id, start, end)


@router.get("/export.{fmt}")
def export(rid: str, fmt: str, start: date | None = None, end: date | None = None, user: User = Depends(current_user),
           db: Session = Depends(get_session)):
    m = require_member(db, user, rid, KITCHEN)
    rep = waste.report(db, m.restaurant_id, start, end)
    if fmt == "csv":
        return Response(waste.to_csv(rep), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="waste-report.csv"'})
    if fmt == "xlsx":
        return Response(waste.to_xlsx(rep), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": 'attachment; filename="waste-report.xlsx"'})
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown format; use csv or xlsx.")
