from __future__ import annotations

import hashlib
import logging
import math
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import pandas as pd
from fastapi import HTTPException, status
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..engine import forecast as fc
from ..models import DemandForecast, Dish, Ingredient, ModelVersion, PlanningInput, Restaurant, SalesRecord
from . import az_calendar, stock, weather_sync, zones

log = logging.getLogger("kitchencast.planning")
HORIZON_DAYS = 14
_cache: dict[str, fc.Models] = {}
_lock = threading.Lock()


def kaggle_frame() -> pd.DataFrame:
    return fc.load_kaggle_csv(get_settings().kaggle_path)


def own_sales_frame(db: Session, after: date) -> pd.DataFrame:
    rows = db.execute(
        select(SalesRecord.sale_date, SalesRecord.meal_slot,
               func.sum(SalesRecord.quantity).label("quantity"),
               func.avg(SalesRecord.unit_price).label("unit_price"),
               func.max(SalesRecord.weather).label("weather"),
               func.max(SalesRecord.special_event).label("special_event"),
               func.max(SalesRecord.is_promotion).label("is_promotion"),
               Dish.name, Dish.menu_price, Restaurant.restaurant_type, Restaurant.source_ref, Restaurant.id)
        .join(Dish, Dish.id == SalesRecord.dish_id).join(Restaurant, Restaurant.id == Dish.restaurant_id)
        .where(SalesRecord.sale_date > after, SalesRecord.is_stockout == 0, Dish.category != "PREP")
        .group_by(SalesRecord.sale_date, SalesRecord.meal_slot, Dish.name, Dish.menu_price,
                  Restaurant.restaurant_type, Restaurant.source_ref, Restaurant.id)
    ).all()
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame([{
        "date": pd.Timestamp(r.sale_date), "restaurant_ref": ref_of(r.source_ref, r.id),
        "restaurant_type": r.restaurant_type, "dish": r.name, "meal_slot": r.meal_slot,
        "quantity": float(r.quantity), "unit_price": float(r.unit_price or r.menu_price),
        "special_event": int(r.special_event or 0), "is_promotion": int(r.is_promotion or 0),
        "weather": r.weather or "SUNNY",
    } for r in rows])


def ref_of(source_ref: int | None, restaurant_id: str) -> str:
    return str(source_ref) if source_ref is not None else f"R{restaurant_id[:8]}"


def training_frame(db: Session) -> pd.DataFrame:
    k = kaggle_frame()
    own = own_sales_frame(db, k["date"].max().date())
    k["restaurant_ref"] = k["restaurant_ref"].astype(str)
    return pd.concat([k, own], ignore_index=True) if not own.empty else k


def model_dir():
    d = get_settings().model_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def _compatible(m: fc.Models) -> bool:
    b = m.boosters.get("p50")
    return b is not None and b.feature_name() == fc.FEATURES and bool(m.baseline_covers)


def load_models(version: str) -> fc.Models:
    with _lock:
        if version not in _cache:
            _cache[version] = fc.load(model_dir(), version)
        return _cache[version]


def active_model(db: Session, restaurant_id: str) -> ModelVersion | None:
    return db.scalar(select(ModelVersion).where(ModelVersion.restaurant_id == restaurant_id,
                                                ModelVersion.is_active == 1))


def restaurant_holdout(m: fc.Models, ref: str) -> dict:
    if "holdout_start" not in m.metrics:
        return {"rows": 0}
    df = kaggle_frame()
    df["restaurant_ref"] = df["restaurant_ref"].astype(str)
    hold = df[(df["date"] >= m.metrics["holdout_start"]) & (df["date"] < m.metrics["end"])].copy()
    if hold.empty:
        return {"rows": 0}
    hold["p10"], hold["p50"], hold["p90"], _ = fc.predict(m, hold)
    return _restaurant_metrics(hold, ref)


def _restaurant_metrics(hold: pd.DataFrame, ref: str) -> dict:
    mine = hold[hold["restaurant_ref"].astype(str) == ref]
    if mine.empty:
        return {"rows": 0}
    w = fc.wmape(mine["quantity"], mine["p50"])
    c = fc.coverage(mine["quantity"], mine["p10"], mine["p90"])
    return {"rows": int(len(mine)),
            "wmape": round(w, 4) if math.isfinite(w) else None,
            "coverage": round(c, 4) if math.isfinite(c) else None}


def train_version(db: Session, version: str, end: date) -> tuple[fc.Models, pd.DataFrame, str]:
    df = training_frame(db)
    m, hold = fc.fit(df, pd.Timestamp(end), version)
    _, digest = fc.save(m, model_dir())
    with _lock:
        _cache[version] = m
    return m, hold, digest


def _refresh_forecasts(db: Session, restaurant: Restaurant, mv: ModelVersion) -> None:
    """Recalculate stored forecasts after the active model was rebuilt.

    Rows are updated in place, so actual sales, stock-out flags and chef overrides are kept.
    """
    rows = db.execute(select(DemandForecast, Dish.name).join(Dish)
                      .where(Dish.restaurant_id == restaurant.id)).all()
    today = stock.business_date()
    future_days = sorted({f.forecast_date for f, _ in rows if f.forecast_date >= today})
    past = [(f, name) for f, name in rows
            if f.forecast_date < today and (f.features or {}).get("backtest")]
    if past:
        context = {(r.dish_id, r.sale_date, r.meal_slot): r for r in db.execute(
            select(SalesRecord.dish_id, SalesRecord.sale_date, SalesRecord.meal_slot,
                   func.max(SalesRecord.special_event).label("event"),
                   func.max(SalesRecord.is_promotion).label("promotion"))
            .join(Dish, Dish.id == SalesRecord.dish_id).where(Dish.restaurant_id == restaurant.id)
            .group_by(SalesRecord.dish_id, SalesRecord.sale_date, SalesRecord.meal_slot))}
        frame = []
        for f, name in past:
            sale = context.get((f.dish_id, f.forecast_date, f.meal_slot))
            frame.append({"date": pd.Timestamp(f.forecast_date), "restaurant_type": restaurant.restaurant_type,
                          "restaurant_ref": ref_of(restaurant.source_ref, restaurant.id), "dish": name,
                          "meal_slot": f.meal_slot, "weather": f.features.get("weather") or "SUNNY",
                          "special_event": int(bool(sale and sale.event)),
                          "is_promotion": int(bool(sale and sale.promotion))})
        p10, p50, p90, _ = fc.predict(load_models(mv.version), pd.DataFrame(frame))
        now = datetime.now(timezone.utc)
        for i, (f, _) in enumerate(past):
            zone, mult = f.features.get("location_zone"), 1.0
            if zone:
                mult = zones.zone_multiplier(zone, f.forecast_date, f.meal_slot, frame[i]["weather"],
                                             az_calendar.day_event(f.forecast_date))
            f.p10_portions, f.p50_portions, f.p90_portions = (
                max(0, int(round(float(p[i]) * mult))) for p in (p10, p50, p90))
            f.model_id, f.generated_at = mv.id, now
    db.flush()
    for day in future_days:
        generate(db, restaurant, day, 1)


def _clear_outdated_scores(db: Session, restaurant_id: str) -> None:
    """Scores of old versions that used other inputs cannot be compared with the active model."""
    for old in db.scalars(select(ModelVersion).where(ModelVersion.restaurant_id == restaurant_id,
                                                     ModelVersion.is_active == 0)):
        try:
            outdated = not _compatible(load_models(old.version))
        except Exception:  # files are gone: nothing to check, keep the stored score
            outdated = False
        if outdated:
            old.wmape = old.coverage = None
            old.metrics = {"note": "Scored with inputs that are no longer used"}


def ensure_model(db: Session, restaurant: Restaurant) -> ModelVersion:
    mv = active_model(db, restaurant.id)
    if mv is not None:
        mp = model_dir() / mv.version / "manifest.json"
        needs_rebuild = not mp.exists()
        if not needs_rebuild:
            try:
                if not _compatible(load_models(mv.version)):
                    needs_rebuild = True
            except Exception:
                needs_rebuild = True
        rebuilt_elsewhere = not needs_rebuild and hashlib.sha256(mp.read_bytes()).hexdigest() != mv.artifact_sha256
        if needs_rebuild or rebuilt_elsewhere:
            end = (mv.metrics or {}).get("end") or get_settings().business_date.isoformat()
            if needs_rebuild:
                log.warning("Rebuilding model %s for updated feature schema", mv.version)
                with _lock:
                    _cache.pop(mv.version, None)
                m, _, digest = train_version(db, mv.version, date.fromisoformat(end))
            else:  # restaurants share model files: another one has already rebuilt this version
                m, digest = load_models(mv.version), hashlib.sha256(mp.read_bytes()).hexdigest()
            metrics = dict(m.metrics)
            metrics["restaurant"] = restaurant_holdout(m, ref_of(restaurant.source_ref, restaurant.id))
            mv.wmape = metrics.get("wmape")
            mv.coverage = metrics.get("coverage")
            mv.artifact_sha256 = digest
            mv.metrics = metrics
            db.flush()
            _refresh_forecasts(db, restaurant, mv)
            _clear_outdated_scores(db, restaurant.id)
            db.flush()
        return mv
    manifest = model_dir() / "v1" / "manifest.json"
    m = None
    digest = ""
    if manifest.exists():
        try:
            loaded = load_models("v1")
            if _compatible(loaded):
                m = loaded
                digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        except Exception:
            m = None
    if m is None:
        with _lock:
            _cache.pop("v1", None)
        m, _, digest = train_version(db, "v1", get_settings().business_date)
    metrics = dict(m.metrics)
    metrics["restaurant"] = restaurant_holdout(m, ref_of(restaurant.source_ref, restaurant.id))
    mv = ModelVersion(restaurant_id=restaurant.id, version="v1", train_rows=m.train_rows,
                      wmape=metrics.get("wmape"), coverage=metrics.get("coverage"), is_active=True,
                      status="ACTIVE", artifact_sha256=digest, metrics=metrics)
    db.add(mv)
    db.flush()
    return mv


def retrain(db: Session, restaurant: Restaurant) -> dict:
    db.execute(select(Restaurant.id).where(Restaurant.id == restaurant.id).with_for_update()).one()
    active = ensure_model(db, restaurant)
    n = db.execute(text("SELECT seq_model_version.NEXTVAL FROM dual")).scalar_one()
    version = f"v{n}"
    last_sale = db.scalar(select(func.max(SalesRecord.sale_date)).join(Dish)
                          .where(Dish.restaurant_id == restaurant.id, SalesRecord.is_stockout == 0))
    end = max(get_settings().business_date, (last_sale + timedelta(days=1)) if last_sale else date.min)
    m, hold, digest = train_version(db, version, end)
    metrics = dict(m.metrics)
    metrics["restaurant"] = _restaurant_metrics(hold, ref_of(restaurant.source_ref, restaurant.id))
    # the database column keeps fewer decimals than the metrics, so compare like with like
    ok = fc.passes_gate(metrics, {"wmape": (active.metrics or {}).get("wmape", active.wmape)})
    mv = ModelVersion(restaurant_id=restaurant.id, version=version, train_rows=m.train_rows,
                      wmape=metrics.get("wmape"), coverage=metrics.get("coverage"), is_active=False,
                      status="CANDIDATE", artifact_sha256=digest, metrics=metrics)
    db.add(mv)
    db.flush()
    if ok:
        active.is_active, active.status = False, "RETIRED"
        db.flush()
        mv.is_active, mv.status = True, "ACTIVE"
    else:
        mv.status = "REJECTED"
    db.flush()
    return {"version": version, "activated": ok, "metrics": metrics,
            "active_wmape": active.wmape, "reason": None if ok else
            "Not activated: forecast error is worse than the active model or coverage is below 75%."}


def _default_slots(dish: Dish) -> tuple[str, ...]:
    low = dish.name.lower()
    if dish.category == "DRINK" or any(w in low for w in ("breakfast", "səhər", "toast", "omelet", "egg", "yumurta")):
        return ("BREAKFAST", "LUNCH", "DINNER")
    return ("LUNCH", "DINNER")


def forecastable_combos(db: Session, restaurant_id: str) -> list[tuple[Dish, str, bool]]:
    active_dishes = db.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id, Dish.is_active == 1, Dish.category != "PREP")
    ).all()
    if not active_dishes:
        return []
    observed = db.execute(
        select(SalesRecord.dish_id, SalesRecord.meal_slot)
        .join(Dish, Dish.id == SalesRecord.dish_id)
        .where(Dish.restaurant_id == restaurant_id, Dish.is_active == 1, Dish.category != "PREP")
        .group_by(SalesRecord.dish_id, SalesRecord.meal_slot)
    ).all()
    slots_by_dish: dict[str, set[str]] = defaultdict(set)
    for did, slot in observed:
        slots_by_dish[did].add(slot)
    combos: list[tuple[Dish, str, bool]] = []
    for d in active_dishes:
        hist = slots_by_dish.get(d.id)
        if hist:
            for slot in hist:
                combos.append((d, slot, False))
        else:
            for slot in _default_slots(d):
                combos.append((d, slot, True))
    return sorted(combos, key=lambda x: (fc.SLOTS.index(x[1]), x[0].name))


def inputs_for(db: Session, restaurant_id: str, start: date, days: int) -> dict[tuple[date, str], PlanningInput]:
    rows = db.scalars(select(PlanningInput).where(PlanningInput.restaurant_id == restaurant_id,
                                                  PlanningInput.target_date >= start,
                                                  PlanningInput.target_date < start + timedelta(days=days)))
    return {(r.target_date, r.meal_slot): r for r in rows}


def serialize_input(d: date, slot: str, inp: PlanningInput | None, zone: str) -> dict:
    ev = az_calendar.day_event(d)
    w_val = inp.weather if inp else "SUNNY"
    z_mult = zones.zone_multiplier(zone, d, slot, w_val, ev)
    return {
        "target_date": d.isoformat(),
        "meal_slot": slot,
        "weather": w_val,
        "special_event": bool(inp.special_event) if inp else az_calendar.is_auto_event(d, slot),
        "is_promotion": bool(inp.is_promotion) if inp else False,
        "confirmed_covers": int(inp.confirmed_covers) if inp else 0,
        "is_manual": bool(inp.is_manual) if inp else False,
        "temp_max_c": float(inp.temp_max_c) if inp and inp.temp_max_c is not None else None,
        "precip_mm": float(inp.precip_mm) if inp and inp.precip_mm is not None else None,
        "auto_reason": inp.auto_reason if inp and inp.auto_reason else (ev["code"] if ev else None),
        "event_label_en": ev["name_en"] if ev else None,
        "event_label_az": ev["name_az"] if ev else None,
        "event_kind": ev["kind"] if ev else None,
        "zone_mult": z_mult,
        "notes": inp.notes if inp else None,
    }


def sync_external_inputs(db: Session, restaurant: Restaurant, start: date | None = None,
                         days: int = HORIZON_DAYS, overwrite_manual: bool = False) -> dict:
    start = start or stock.business_date()
    lat, lon = weather_sync.resolve_coords(restaurant.city, restaurant.latitude, restaurant.longitude)
    if restaurant.latitude is None or restaurant.longitude is None:
        restaurant.latitude, restaurant.longitude = lat, lon
    wx_map, wx_source = weather_sync.fetch_daily_weather(lat, lon, start, days)
    existing = inputs_for(db, restaurant.id, start, days)
    for k in range(days):
        day = start + timedelta(days=k)
        ev = az_calendar.day_event(day)
        wx = wx_map[day]
        for slot in fc.SLOTS:
            row = existing.get((day, slot))
            if row is None:
                row = PlanningInput(restaurant_id=restaurant.id, target_date=day, meal_slot=slot, is_manual=False)
                db.add(row)
                existing[(day, slot)] = row
            row.temp_max_c = wx["temp_max_c"]
            row.precip_mm = wx["precip_mm"]
            row.auto_reason = ev["code"] if ev else None
            if overwrite_manual or not row.is_manual:
                row.weather = wx["weather"]
                row.special_event = az_calendar.is_auto_event(day, slot)
                if overwrite_manual:
                    row.is_manual = False
    db.flush()
    generate(db, restaurant, start, days)
    return {
        "synced_days": days,
        "weather_source": wx_source,
        "latitude": lat,
        "longitude": lon,
        "events": az_calendar.upcoming_events(start, days),
    }


def ensure_auto_inputs(db: Session, restaurant: Restaurant, start: date, days: int) -> None:
    existing = inputs_for(db, restaurant.id, start, days)
    if len(existing) < days * len(fc.SLOTS) or any(x.temp_max_c is None for x in existing.values()):
        sync_external_inputs(db, restaurant, start, days, overwrite_manual=False)


def generate(db: Session, restaurant: Restaurant, start: date, days: int = HORIZON_DAYS) -> int:
    mv = ensure_model(db, restaurant)
    m = load_models(mv.version)
    combos = forecastable_combos(db, restaurant.id)
    if not combos:
        return 0
    inputs = inputs_for(db, restaurant.id, start, days)
    rref = ref_of(restaurant.source_ref, restaurant.id)
    zone = restaurant.location_zone or "TOURIST"
    rows = []
    for k in range(days):
        day = start + timedelta(days=k)
        ev = az_calendar.day_event(day)
        for dish, slot, cold in combos:
            inp = inputs.get((day, slot))
            base_cov = m.cover_baseline(rref, restaurant.restaurant_type, slot)
            entered_cov = float(inp.confirmed_covers) if inp and inp.confirmed_covers > 0 else 0.0
            eff_cov = entered_cov if entered_cov > 0 else base_cov
            res_mult = 1.0
            if entered_cov > 0:
                res_mult = min(2.5, max(0.75, 1.0 + 0.45 * ((entered_cov - base_cov) / max(base_cov, 20.0))))
            w_val = inp.weather if inp else "SUNNY"
            z_mult = zones.zone_multiplier(zone, day, slot, w_val, ev)
            mult = min(2.8, max(0.50, res_mult * z_mult))
            sp_ev = int(inp.special_event) if inp else int(az_calendar.is_auto_event(day, slot))
            rows.append({"date": pd.Timestamp(day), "restaurant_type": restaurant.restaurant_type,
                         "restaurant_ref": rref, "dish": dish.name, "meal_slot": slot,
                         "weather": w_val,
                         "special_event": sp_ev,
                         "is_promotion": int(inp.is_promotion) if inp else 0,
                         "unit_price": float(dish.menu_price), "confirmed_covers": eff_cov,
                         "_dish_id": dish.id, "_cold": cold, "_mult": mult,
                         "_z_mult": z_mult, "_cal_code": ev["code"] if ev else None})
    frame = pd.DataFrame(rows)
    p10, p50, p90, ms = fc.predict(m, frame)
    per_row_ms = max(1, round(ms / max(days, 1)))
    existing = {(f.dish_id, f.forecast_date, f.meal_slot): f for f in db.scalars(
        select(DemandForecast).join(Dish).where(Dish.restaurant_id == restaurant.id,
                                                DemandForecast.forecast_date >= start,
                                                DemandForecast.forecast_date < start + timedelta(days=days)))}
    now = datetime.now(timezone.utc)
    for i, r in frame.iterrows():
        key = (r["_dish_id"], r["date"].date(), r["meal_slot"])
        mult = float(r["_mult"])
        cold = bool(r["_cold"])
        v10, v50, v90 = float(p10[i]) * mult, float(p50[i]) * mult, float(p90[i]) * mult
        if cold:
            v10 = math.floor(v10 * 0.85)
            v90 = math.ceil(v90 * 1.15)
        s10, s50, s90 = sorted((max(0, int(round(v10))), max(0, int(round(v50))), max(0, int(round(v90)))))
        feats = {k: (r[k] if not hasattr(r[k], "item") else r[k].item()) for k in
                 ("weather", "special_event", "is_promotion", "unit_price", "confirmed_covers")}
        feats["dow"] = int(r["date"].dayofweek)
        feats["cold_start"] = cold
        feats["location_zone"] = zone
        feats["zone_mult"] = float(r["_z_mult"])
        feats["calendar_event"] = r["_cal_code"]
        f = existing.get(key)
        if f is None:
            f = DemandForecast(dish_id=key[0], forecast_date=key[1], meal_slot=key[2])
            db.add(f)
        f.model_id, f.features, f.duration_ms, f.generated_at = mv.id, feats, per_row_ms, now
        f.p10_portions, f.p50_portions, f.p90_portions = s10, s50, s90
    db.flush()
    return len(frame)


def plan(db: Session, restaurant: Restaurant, day: date) -> dict:
    ensure_auto_inputs(db, restaurant, day, 1)
    mv = ensure_model(db, restaurant)
    combos = forecastable_combos(db, restaurant.id)
    stored = db.scalars(select(DemandForecast).join(Dish).where(
        Dish.restaurant_id == restaurant.id, DemandForecast.forecast_date == day)).all()
    expected_keys = {(d.id, slot) for d, slot, _ in combos}
    stored_keys = {(f.dish_id, f.meal_slot) for f in stored}
    is_stored = bool(expected_keys) and expected_keys <= stored_keys and all(
        f.model_id == mv.id for f in stored if (f.dish_id, f.meal_slot) in expected_keys)
    if not is_stored:
        generate(db, restaurant, day)
        stored = db.scalars(select(DemandForecast).join(Dish).where(
            Dish.restaurant_id == restaurant.id, DemandForecast.forecast_date == day)).all()
    dishes = {d.id: d for d, _, _ in combos}
    inputs = inputs_for(db, restaurant.id, day, 1)
    zone = restaurant.location_zone or "TOURIST"
    slots = []
    for slot in fc.SLOTS:
        items = []
        for f in sorted((f for f in stored if f.meal_slot == slot and f.dish_id in dishes),
                        key=lambda f: dishes[f.dish_id].name):
            d = dishes[f.dish_id]
            e10, e50, e90 = f.effective
            items.append({"forecast_id": f.id, "dish_id": d.id, "dish": d.name, "category": d.category,
                          "signature": d.is_signature, "min": e10, "target": e50, "max": e90,
                          "model": [f.p10_portions, f.p50_portions, f.p90_portions],
                          "overridden": f.override_p50 is not None, "actual": f.actual_qty,
                          "cold_start": bool((f.features or {}).get("cold_start"))})
        if items:
            inp = inputs.get((day, slot))
            slots.append({"slot": slot, "items": items, "inputs": serialize_input(day, slot, inp, zone)})
    return {"date": day.isoformat(), "stored": is_stored, "location_zone": zone,
            "model": {"version": mv.version, "wmape": mv.wmape, "coverage": mv.coverage},
            "slots": slots, "alerts": expiry_alerts(db, restaurant.id),
            "duration_ms": sum(f.duration_ms for f in stored)}


def expiry_alerts(db: Session, restaurant_id: str) -> list[dict]:
    rows = db.execute(text(
        "SELECT batch_id, ingredient_name, unit, qty_remaining, hours_left, alert_level FROM v_expiring_batches "
        "WHERE restaurant_id = :r AND alert_level IN ('EXPIRED', 'RED', 'AMBER') ORDER BY hours_left"),
        {"r": bytes.fromhex(restaurant_id)}).all()
    return [{"batch_id": r.batch_id.hex(), "ingredient": r.ingredient_name, "unit": r.unit,
             "quantity": float(r.qty_remaining), "hours_left": float(r.hours_left), "level": r.alert_level}
            for r in rows]


def set_override(db: Session, f: DemandForecast, p10: int | None, p50: int | None, p90: int | None, user_id: str) -> None:
    if p50 is None:
        f.override_p10 = f.override_p50 = f.override_p90 = None
        f.overridden_by = f.overridden_at = None
        return
    if not (0 <= p10 <= p50 <= p90):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The override must keep 0 <= min <= target <= max.")
    f.override_p10, f.override_p50, f.override_p90 = p10, p50, p90
    f.overridden_by, f.overridden_at = user_id, datetime.now(timezone.utc)


def channel_summary(db: Session, restaurant_id: str) -> list[dict]:
    rows = db.execute(
        select(SalesRecord.channel,
               func.sum(SalesRecord.quantity).label("portions"),
               func.sum(SalesRecord.quantity * func.coalesce(SalesRecord.unit_price, Dish.menu_price)).label("revenue"))
        .join(Dish, Dish.id == SalesRecord.dish_id)
        .where(Dish.restaurant_id == restaurant_id)
        .group_by(SalesRecord.channel)
        .order_by(func.sum(SalesRecord.quantity).desc())
    ).all()
    return [{"channel": r.channel, "portions": int(r.portions or 0), "revenue": round(float(r.revenue or 0), 2)}
            for r in rows]


def accuracy(db: Session, restaurant_id: str) -> dict:
    rows = db.execute(text(
        "SELECT forecast_date, rows_scored, actual_total, forecast_total, wmape, coverage FROM v_forecast_accuracy "
        "WHERE restaurant_id = :r ORDER BY forecast_date"), {"r": bytes.fromhex(restaurant_id)}).all()
    days = [{"date": r.forecast_date.date().isoformat() if hasattr(r.forecast_date, "date") else str(r.forecast_date),
             "rows": int(r.rows_scored), "actual": int(r.actual_total or 0), "forecast": int(r.forecast_total or 0),
             "wmape": float(r.wmape) if r.wmape is not None else None,
             "coverage": float(r.coverage) if r.coverage is not None else None} for r in rows]
    detail = db.execute(text(
        "SELECT SUM(ABS(f.actual_qty - NVL(f.override_p50, f.p50_portions))) err, SUM(f.actual_qty) act, "
        "AVG(CASE WHEN f.actual_qty BETWEEN NVL(f.override_p10, f.p10_portions) AND NVL(f.override_p90, f.p90_portions) "
        "THEN 1 ELSE 0 END) cov, COUNT(*) n FROM demand_forecasts f JOIN dishes d ON d.id = f.dish_id "
        "WHERE d.restaurant_id = :r AND f.actual_qty IS NOT NULL AND f.is_stockout = 0"),
        {"r": bytes.fromhex(restaurant_id)}).one()
    overall = None
    if detail.n:
        overall = {"rows": int(detail.n), "wmape": round(float(detail.err) / float(detail.act), 4) if detail.act else None,
                   "coverage": round(float(detail.cov), 4)}
    models = db.scalars(select(ModelVersion).where(ModelVersion.restaurant_id == restaurant_id)
                        .order_by(ModelVersion.trained_at)).all()
    return {"overall": overall, "days": days, "channels": channel_summary(db, restaurant_id), "models": [
        {"id": mv.id, "version": mv.version, "status": mv.status, "active": mv.is_active, "wmape": mv.wmape,
         "coverage": mv.coverage, "train_rows": mv.train_rows, "trained_at": mv.trained_at.isoformat(),
         "metrics": mv.metrics} for mv in models]}


def eod_close(db: Session, restaurant: Restaurant, day: date, user_id: str | None) -> dict:
    sales = db.scalars(select(SalesRecord).join(Dish).where(Dish.restaurant_id == restaurant.id,
                                                            SalesRecord.sale_date == day,
                                                            SalesRecord.usage_posted == 0)).all()
    if not sales:
        return {"date": day.isoformat(), "sales_rows": 0, "ingredients": 0, "shortfalls": []}
    gross = stock.gross_map(db, restaurant.id)
    usage: dict[str, float] = defaultdict(float)
    for s in sales:
        for (dish_id, ing_id), q in gross.items():
            if dish_id == s.dish_id:
                usage[ing_id] += s.quantity * q
        s.usage_posted = True
    shortfalls = []
    for ing_id in sorted(usage):
        qty = usage[ing_id]
        _, short = stock.consume(db, ing_id, round(qty, 3), "SALE_USAGE", user_id, on=day)
        if short > 0:
            ing = db.get(Ingredient, ing_id)
            shortfalls.append({"ingredient": ing.name, "unit": ing.unit, "shortfall": short})
    return {"date": day.isoformat(), "sales_rows": len(sales),
            "ingredients": len(usage), "shortfalls": shortfalls}


def store_backtest(db: Session, restaurant: Restaurant) -> int:
    mv = ensure_model(db, restaurant)
    m = load_models(mv.version)
    train_end = pd.Timestamp(m.metrics.get("train_end", get_settings().business_date))
    ref = ref_of(restaurant.source_ref, restaurant.id)
    df = kaggle_frame()
    df["restaurant_ref"] = df["restaurant_ref"].astype(str)
    mine = df[(df["restaurant_ref"] == ref) & (df["date"] >= train_end)].copy()
    dishes = {d.name: d.id for d in db.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant.id, Dish.category != "PREP")
    )}
    mine = mine[mine["dish"].isin(dishes)]
    if mine.empty:
        return 0
    p10, p50, p90, ms = fc.predict(m, mine)
    for i, (_, r) in enumerate(mine.iterrows()):
        db.add(DemandForecast(dish_id=dishes[r["dish"]], model_id=mv.id, forecast_date=r["date"].date(),
                              meal_slot=r["meal_slot"], p10_portions=int(p10[i]), p50_portions=int(p50[i]),
                              p90_portions=int(p90[i]), actual_qty=int(r["quantity"]), duration_ms=ms,
                              features={"backtest": True, "weather": r["weather"]}))
    db.flush()
    return len(mine)


def backfill_imported_accuracy(db: Session, restaurant: Restaurant) -> int:
    scored = db.scalar(
        select(func.count()).select_from(DemandForecast).join(Dish).where(
            Dish.restaurant_id == restaurant.id, DemandForecast.actual_qty.is_not(None)
        )
    ) or 0
    if scored > 0:
        return 0
    bday = stock.business_date()
    rows = db.execute(
        select(
            SalesRecord.dish_id, SalesRecord.sale_date, SalesRecord.meal_slot,
            func.sum(SalesRecord.quantity).label("qty"),
            func.max(SalesRecord.weather).label("weather"),
            func.max(SalesRecord.special_event).label("ev"),
            func.max(SalesRecord.is_promotion).label("pr"),
            func.max(SalesRecord.is_stockout).label("so"),
            Dish.name, Dish.menu_price,
        )
        .join(Dish, Dish.id == SalesRecord.dish_id)
        .where(Dish.restaurant_id == restaurant.id, Dish.category != "PREP", SalesRecord.sale_date < bday)
        .group_by(SalesRecord.dish_id, SalesRecord.sale_date, SalesRecord.meal_slot, Dish.name, Dish.menu_price)
        .order_by(SalesRecord.sale_date.desc())
    ).all()
    if not rows:
        return 0
    recent_dates = sorted({r.sale_date for r in rows})[-14:]
    date_set = set(recent_dates)
    mine = [r for r in rows if r.sale_date in date_set]
    mv = ensure_model(db, restaurant)
    m = load_models(mv.version)
    rref = ref_of(restaurant.source_ref, restaurant.id)
    zone = restaurant.location_zone or "TOURIST"
    frame_rows = []
    for r in mine:
        w_val = r.weather or "SUNNY"
        ev = az_calendar.day_event(r.sale_date)
        z_mult = zones.zone_multiplier(zone, r.sale_date, r.meal_slot, w_val, ev)
        frame_rows.append({
            "date": pd.Timestamp(r.sale_date), "restaurant_type": restaurant.restaurant_type,
            "restaurant_ref": rref, "dish": r.name, "meal_slot": r.meal_slot,
            "weather": w_val, "special_event": int(bool(r.ev)), "is_promotion": int(bool(r.pr)),
            "unit_price": float(r.menu_price),
            "_dish_id": r.dish_id, "_actual": int(r.qty or 0), "_so": bool(r.so), "_z": z_mult,
        })
    frame = pd.DataFrame(frame_rows)
    p10, p50, p90, ms = fc.predict(m, frame)
    existing = {
        (f.dish_id, f.forecast_date, f.meal_slot): f
        for f in db.scalars(select(DemandForecast).join(Dish).where(
            Dish.restaurant_id == restaurant.id, DemandForecast.forecast_date < bday
        ))
    }
    added = 0
    for i, r in frame.iterrows():
        key = (r["_dish_id"], r["date"].date(), r["meal_slot"])
        z = float(r["_z"])
        s10, s50, s90 = sorted((max(0, int(round(p10[i] * z))), max(0, int(round(p50[i] * z))), max(0, int(round(p90[i] * z)))))
        f = existing.get(key)
        if f is None:
            f = DemandForecast(
                dish_id=key[0], model_id=mv.id, forecast_date=key[1], meal_slot=key[2],
                p10_portions=s10, p50_portions=s50, p90_portions=s90,
                actual_qty=int(r["_actual"]), is_stockout=bool(r["_so"]),
                duration_ms=max(1, round(ms / max(len(recent_dates), 1))),
                features={"backtest": True, "weather": r["weather"], "location_zone": zone},
            )
            db.add(f)
            added += 1
        else:
            f.actual_qty = int(r["_actual"])
            f.is_stockout = bool(r["_so"])
    db.flush()
    return added


def mark_all_usage_posted(db: Session, restaurant_id: str) -> None:
    dish_ids = select(Dish.id).where(Dish.restaurant_id == restaurant_id)
    db.execute(update(SalesRecord).where(SalesRecord.dish_id.in_(dish_ids)).values(usage_posted=True))
