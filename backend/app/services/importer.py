from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..engine.forecast import CSV_DISH_ALIASES
from ..models import DemandForecast, Dish, Restaurant, SalesRecord
from . import starter, stock

SLOTS = {"BREAKFAST", "LUNCH", "DINNER"}
WEATHER = {"SUNNY", "CLOUDY", "RAINY"}
TRUE = {"TRUE", "1", "YES", "Y", "BƏLİ", "ДА"}

COL_MAP = {
    "date": ("date", "opendate", "sale_date", "business_date", "order_date", "tarix", "дата"),
    "dish": ("menu_item_name", "dish", "dishname", "dish_name", "product", "item_name", "məhsul", "yemək", "наименование"),
    "qty": ("quantity_sold", "quantity", "qty", "amount", "dishamountint", "count", "miqdar", "количество"),
    "meal_type": ("meal_type", "meal_slot", "shift", "session", "növbə"),
    "time": ("time", "order_time", "open_time", "saat", "время"),
    "price": ("actual_selling_price", "unit_price", "price", "qiymət", "цена"),
    "channel": ("channel", "order_type", "ordertype", "service_mode", "source", "kanal", "тип заказа"),
    "weather": ("weather_condition", "weather", "hava"),
    "special_event": ("special_event", "event", "tədbir"),
    "has_promotion": ("has_promotion", "is_promotion", "promo", "aksiya"),
    "sold_out": ("sold_out", "is_stockout", "stockout"),
    "restaurant_id": ("restaurant_id", "branch_id"),
}

CHANNEL_MAP = {
    "": "DINE_IN",
    "DINE_IN": "DINE_IN",
    "DINE-IN": "DINE_IN",
    "DINE IN": "DINE_IN",
    "HALL": "DINE_IN",
    "ZAL": "DINE_IN",
    "ЗАЛ": "DINE_IN",
    "WOLT": "WOLT",
    "BOLT": "BOLT_FOOD",
    "BOLT_FOOD": "BOLT_FOOD",
    "BOLT FOOD": "BOLT_FOOD",
    "BOLTFOOD": "BOLT_FOOD",
    "DELIVERY": "DELIVERY",
    "ÇATDIRILMA": "DELIVERY",
    "ДОСТАВКА": "DELIVERY",
    "TAKEAWAY": "TAKEAWAY",
    "TAKEOUT": "TAKEAWAY",
    "TAKE AWAY": "TAKEAWAY",
    "ÖZÜ APAR": "TAKEAWAY",
    "С СОБОЙ": "TAKEAWAY",
}


def slot_from_time(value: str) -> str:
    parts = value.strip().split(":")
    hh = int(parts[0])
    mm = int(parts[1]) if len(parts) > 1 else 0
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ValueError(f"invalid time '{value}'")
    return "BREAKFAST" if hh < 11 else "LUNCH" if hh < 16 else "DINNER"


def parse_date(value: str) -> date:
    s = value.strip().split(" ")[0]
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unknown date format '{value}'")


def _resolve_col(cols: set[str], key: str) -> str | None:
    for alias in COL_MAP[key]:
        if alias in cols:
            return alias
    return None


def _normalize_channel(raw: str) -> str:
    key = raw.strip().upper()
    if key in CHANNEL_MAP:
        return CHANNEL_MAP[key]
    if "WOLT" in key:
        return "WOLT"
    if "BOLT" in key:
        return "BOLT_FOOD"
    if "DELIV" in key or "ÇATDIR" in key or "ДОСТАВ" in key:
        return "DELIVERY"
    if "TAKE" in key or "APAR" in key or "СОБОЙ" in key:
        return "TAKEAWAY"
    raise ValueError(f"unknown channel '{raw}'")


def import_csv(db: Session, restaurant: Restaurant, content: bytes, max_errors: int = 50) -> dict:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    cols = {c.strip().lower() for c in (reader.fieldnames or [])}
    c_date = _resolve_col(cols, "date")
    c_dish = _resolve_col(cols, "dish")
    c_qty = _resolve_col(cols, "qty")
    c_slot = _resolve_col(cols, "meal_type")
    c_time = _resolve_col(cols, "time")
    missing = []
    if not c_date:
        missing.append("date")
    if not c_dish:
        missing.append("menu_item_name")
    if not c_qty:
        missing.append("quantity_sold")
    if not (c_slot or c_time):
        missing.append("meal_type or time")
    if missing:
        return {"imported": 0, "updated": 0, "skipped_other_restaurants": 0, "rejected": [], "rejected_count": 0,
                "error": f"Missing columns: {', '.join(missing)}"}

    c_price = _resolve_col(cols, "price")
    c_chan = _resolve_col(cols, "channel")
    c_weather = _resolve_col(cols, "weather")
    c_event = _resolve_col(cols, "special_event")
    c_promo = _resolve_col(cols, "has_promotion")
    c_stockout = _resolve_col(cols, "sold_out")
    c_rid = _resolve_col(cols, "restaurant_id")

    raw_rows = list(reader)
    dishes = {d.name.lower(): d for d in db.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant.id, Dish.category != "PREP")
    )}
    if not dishes and raw_rows:
        discovered: dict[str, float | None] = {}
        for raw in raw_rows:
            row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
            nm = row.get(c_dish, "").strip()
            if not nm:
                continue
            mapped = CSV_DISH_ALIASES.get(nm.lower(), nm)
            if mapped not in discovered:
                pr = None
                if c_price and row.get(c_price):
                    try:
                        pr = float(row[c_price])
                    except ValueError:
                        pr = None
                discovered[mapped] = pr
        if discovered:
            starter.ensure_starter_catalog(db, restaurant, discovered)
            dishes = {d.name.lower(): d for d in db.scalars(
                select(Dish).where(Dish.restaurant_id == restaurant.id, Dish.category != "PREP")
            )}

    existing_sales = {
        (r.dish_id, r.sale_date, r.meal_slot, r.channel): r
        for r in db.scalars(select(SalesRecord).join(Dish).where(Dish.restaurant_id == restaurant.id))
    }
    bday = stock.business_date()
    imported = updated = skipped = rejected_total = 0
    rejected: list[dict] = []
    seen: dict[tuple, SalesRecord] = {}
    touched_slots: set[tuple[str, date, str]] = set()

    for line_no, raw in enumerate(raw_rows, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        try:
            if restaurant.source_ref is not None and c_rid and row.get(c_rid):
                if int(float(row[c_rid])) != restaurant.source_ref:
                    skipped += 1
                    continue
            day = parse_date(row[c_date])
            raw_dish = row[c_dish]
            mapped = CSV_DISH_ALIASES.get(raw_dish.lower(), raw_dish)
            dish = dishes.get(raw_dish.lower()) or dishes.get(mapped.lower())
            if dish is None:
                raise ValueError(f"unknown dish '{raw_dish}'")
            slot_val = row.get(c_slot, "") if c_slot else ""
            time_val = row.get(c_time, "") if c_time else ""
            slot = slot_val.upper() if slot_val else slot_from_time(time_val)
            if slot not in SLOTS:
                raise ValueError(f"unknown meal type '{slot}'")
            raw_q = float(row[c_qty])
            if not math.isfinite(raw_q) or raw_q > 999999 or not raw_q.is_integer():
                raise ValueError("invalid quantity")
            if raw_q < 0:
                raise ValueError("quantity cannot be negative")
            qty = int(raw_q)
            channel = _normalize_channel(row[c_chan]) if c_chan and row.get(c_chan) else "DINE_IN"
            weather = (row.get(c_weather) or "").upper() or None if c_weather else None
            if weather and weather not in WEATHER:
                raise ValueError(f"unknown weather '{weather}'")
            price = float(row[c_price]) if c_price and row.get(c_price) else None
            if price is not None and (not math.isfinite(price) or price < 0 or price > 9999999):
                raise ValueError("invalid selling price")
        except (ValueError, KeyError, OverflowError) as exc:
            rejected_total += 1
            if len(rejected) < max_errors:
                rejected.append({"line": line_no, "reason": str(exc)})
            continue

        key = (dish.id, day, slot, channel)
        rec = seen.get(key) or existing_sales.get(key)
        ev = bool(c_event and row.get(c_event, "").upper() in TRUE)
        pr = bool(c_promo and row.get(c_promo, "").upper() in TRUE)
        so = bool(c_stockout and row.get(c_stockout, "").upper() in TRUE)
        if key in seen:
            rec.quantity += qty
            if price is not None:
                rec.unit_price = price
            if weather is not None:
                rec.weather = weather
            rec.special_event = bool(rec.special_event) or ev
            rec.is_promotion = bool(rec.is_promotion) or pr
            rec.is_stockout = bool(rec.is_stockout) or so
        elif rec is None:
            rec = SalesRecord(dish_id=dish.id, sale_date=day, meal_slot=slot, quantity=qty, unit_price=price,
                              channel=channel, weather=weather, special_event=ev, is_promotion=pr, is_stockout=so,
                              usage_posted=day < bday)
            db.add(rec)
            existing_sales[key] = rec
            imported += 1
        else:
            rec.quantity = qty
            rec.unit_price = price
            rec.weather = weather
            rec.special_event = ev
            rec.is_promotion = pr
            rec.is_stockout = so
            updated += 1
        seen[key] = rec
        touched_slots.add((dish.id, day, slot))

    db.flush()
    existing_fc = {
        (f.dish_id, f.forecast_date, f.meal_slot): f
        for f in db.scalars(select(DemandForecast).join(Dish).where(Dish.restaurant_id == restaurant.id))
    }
    if existing_fc:
        slot_totals: dict[tuple[str, date, str], tuple[int, bool]] = {}
        for (did, d, sl, _ch), srec in existing_sales.items():
            sk = (did, d, sl)
            if sk in touched_slots and sk in existing_fc:
                pq, pso = slot_totals.get(sk, (0, False))
                slot_totals[sk] = (pq + int(srec.quantity), pso or bool(srec.is_stockout))
        for sk, (tot_q, any_so) in slot_totals.items():
            f = existing_fc[sk]
            f.actual_qty = tot_q
            f.is_stockout = any_so
    return {"imported": imported, "updated": updated, "skipped_other_restaurants": skipped,
            "rejected": rejected, "rejected_count": rejected_total, "error": None}
