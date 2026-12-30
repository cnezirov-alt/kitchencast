from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Batch, Dish, Ingredient, Restaurant, StockMovement, WasteLog
from ..engine import fifo
from . import stock
from .procurement import _safe

REASONS = ("EXPIRED", "OVER_PREPPED", "ERROR", "STAFF_MEAL", "SUPPLIER_REJECT", "CUSTOMER_RETURN")


def log(db: Session, restaurant_id: str, user_id: str, client_event_id: str, reason: str, quantity: float,
        dish_id: str | None = None, ingredient_id: str | None = None) -> tuple[WasteLog, bool]:
    existing = db.scalar(select(WasteLog).where(WasteLog.restaurant_id == restaurant_id,
                                                WasteLog.client_event_id == client_event_id))
    if existing is not None:
        return existing, False
    if (dish_id is None) == (ingredient_id is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Choose exactly one dish or one ingredient.")
    if reason not in REASONS or quantity <= 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Quantity must be above 0 and the reason one of "
                                                                  + ", ".join(REASONS) + ".")
    if dish_id:
        dish = db.get(Dish, dish_id)
        if dish is None or dish.restaurant_id != restaurant_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Dish not found.")
        gross = stock.gross_map(db, restaurant_id)
        parts = [(ing, quantity * q) for (d, ing), q in gross.items() if d == dish_id]
    else:
        ing = db.get(Ingredient, ingredient_id)
        if ing is None or ing.restaurant_id != restaurant_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingredient not found.")
        parts = [(ingredient_id, quantity)]
    parts.sort(key=lambda pair: pair[0])
    rest = db.get(Restaurant, restaurant_id)
    tz = rest.timezone if rest else "Asia/Baku"
    value = 0.0
    for ing_id, q in parts:
        lots = stock.open_lots(db, ing_id)
        takes, short = fifo.allocate([fifo.Lot(b.id, b.qty_remaining, b.expires_at, b.unit_cost) for b in lots],
                                     round(q, 3))
        value += fifo.value(takes) + short * (db.get(Ingredient, ing_id).cost_per_unit or 0)
    entry = WasteLog(restaurant_id=restaurant_id, dish_id=dish_id, ingredient_id=ingredient_id, entry_type="WASTE",
                     quantity=quantity, reason=reason, cost_value=round(value, 2), client_event_id=client_event_id,
                     logged_by=user_id, occurred_at=stock.business_now(tz))
    db.add(entry)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        again = db.scalar(select(WasteLog).where(WasteLog.restaurant_id == restaurant_id,
                                                 WasteLog.client_event_id == client_event_id))
        if again is None:
            raise
        return again, False
    for ing_id, q in parts:
        stock.consume(db, ing_id, round(q, 3), "WASTE", user_id, waste_id=entry.id)
    return entry, True


def reverse(db: Session, original: WasteLog, user_id: str) -> WasteLog:
    if original.entry_type != "WASTE":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a waste entry can be reversed.")
    if db.scalar(select(WasteLog).where(WasteLog.reverses_waste_id == original.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This entry has already been reversed.")
    rest = db.get(Restaurant, original.restaurant_id)
    tz = rest.timezone if rest else "Asia/Baku"
    rev = WasteLog(restaurant_id=original.restaurant_id, dish_id=original.dish_id, ingredient_id=original.ingredient_id,
                   entry_type="REVERSAL", reverses_waste_id=original.id, quantity=original.quantity,
                   reason=original.reason, cost_value=original.cost_value,
                   client_event_id=f"rev-{original.id}", logged_by=user_id, occurred_at=stock.business_now(tz))
    db.add(rev)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This entry has already been reversed.")
    moves = db.scalars(select(StockMovement).where(
        StockMovement.waste_id == original.id,
        StockMovement.movement_type.in_(("WASTE", "SHORTFALL"))
    ).order_by(StockMovement.batch_id.nulls_last())).all()
    for mv in moves:
        if mv.batch_id:
            b = db.scalar(select(Batch).where(Batch.id == mv.batch_id).with_for_update())
            if b is not None:
                b.qty_remaining = round(min(b.qty_received, b.qty_remaining - mv.quantity), 3)
        db.add(StockMovement(ingredient_id=mv.ingredient_id, batch_id=mv.batch_id, waste_id=rev.id,
                             movement_type="REVERSAL", quantity=-mv.quantity, unit_cost=mv.unit_cost,
                             business_date=stock.business_date(), created_by=user_id))
    db.flush()
    return rev


def report(db: Session, restaurant_id: str, start: date | None, end: date | None) -> dict:
    q = select(WasteLog).where(WasteLog.restaurant_id == restaurant_id).order_by(WasteLog.occurred_at.desc())
    entries = db.scalars(q).all()
    names = {d.id: d.name for d in db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id))}
    names |= {i.id: i.name for i in db.scalars(select(Ingredient).where(Ingredient.restaurant_id == restaurant_id))}
    reversed_ids = {e.reverses_waste_id for e in entries if e.reverses_waste_id}
    by_reason, by_item = defaultdict(float), defaultdict(float)
    rows = []
    for e in entries:
        day = e.occurred_at.date()
        if (start and day < start) or (end and day > end):
            continue
        sign = 1 if e.entry_type == "WASTE" else -1
        item = names.get(e.dish_id or e.ingredient_id, "?")
        by_reason[e.reason] += sign * e.cost_value
        by_item[item] += sign * e.cost_value
        rows.append({"id": e.id, "type": e.entry_type, "item": item, "kind": "dish" if e.dish_id else "ingredient",
                     "quantity": e.quantity, "reason": e.reason, "value": e.cost_value,
                     "occurred_at": e.occurred_at.isoformat(), "reversed": e.id in reversed_ids})
    return {"total": round(sum(by_reason.values()), 2),
            "by_reason": {k: round(v, 2) for k, v in by_reason.items()},
            "by_item": dict(sorted(((k, round(v, 2)) for k, v in by_item.items()), key=lambda x: -x[1])),
            "entries": rows}


def to_csv(rep: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["occurred_at", "type", "item", "kind", "quantity", "reason", "value"])
    for r in rep["entries"]:
        w.writerow([r["occurred_at"], r["type"], _safe(r["item"]), r["kind"], r["quantity"], r["reason"], r["value"]])
    return buf.getvalue().encode("utf-8-sig")


def to_xlsx(rep: dict) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Waste"
    ws.append(["Occurred at", "Type", "Item", "Kind", "Quantity", "Reason", "Value"])
    for r in rep["entries"]:
        ws.append([r["occurred_at"], r["type"], _safe(r["item"]), r["kind"], r["quantity"], r["reason"], r["value"]])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
