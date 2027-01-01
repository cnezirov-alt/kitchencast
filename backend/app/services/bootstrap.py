from __future__ import annotations

import logging

from sqlalchemy import Engine, func, select

from ..config import get_settings
from ..db import SessionLocal
from ..models import Dish, Restaurant, SalesRecord
from . import importer, planning

log = logging.getLogger("kitchencast.bootstrap")


def _split_demo_channels(db, restaurant_id: str) -> None:
    rows = db.scalars(
        select(SalesRecord).join(Dish).where(
            Dish.restaurant_id == restaurant_id,
            SalesRecord.channel == "DINE_IN",
            SalesRecord.meal_slot.in_(("LUNCH", "DINNER")),
            SalesRecord.quantity >= 10,
        )
    ).all()
    for r in rows:
        total = int(r.quantity)
        wolt = int(round(total * 0.18))
        bolt = int(round(total * 0.09))
        take = int(round(total * 0.05))
        dine = total - wolt - bolt - take
        if dine <= 0:
            continue
        r.quantity = dine
        for ch, q in (("WOLT", wolt), ("BOLT_FOOD", bolt), ("TAKEAWAY", take)):
            if q > 0:
                db.add(SalesRecord(
                    dish_id=r.dish_id, sale_date=r.sale_date, meal_slot=r.meal_slot,
                    quantity=q, unit_price=r.unit_price, channel=ch, weather=r.weather,
                    special_event=r.special_event, is_promotion=r.is_promotion,
                    is_stockout=r.is_stockout, usage_posted=True,
                ))
    db.flush()


def ensure_demo(engine: Engine) -> None:
    path = get_settings().kaggle_path
    with SessionLocal() as db:
        for r in db.scalars(select(Restaurant).where(Restaurant.source_ref.is_not(None), Restaurant.deleted_at.is_(None))):
            has_sales = db.scalar(select(func.count()).select_from(SalesRecord)
                                  .join(Dish, Dish.id == SalesRecord.dish_id).where(Dish.restaurant_id == r.id)) or 0
            if has_sales == 0 and path.exists():
                rep = importer.import_csv(db, r, path.read_bytes())
                _split_demo_channels(db, r.id)
                planning.mark_all_usage_posted(db, r.id)
                log.info("Imported %s sales rows for %s (%s rejected)", rep["imported"], r.name, rep["rejected_count"])
            if planning.active_model(db, r.id) is None:
                mv = planning.ensure_model(db, r)
                n = planning.store_backtest(db, r)
                log.info("Day-0 model %s active for %s (wMAPE %s, coverage %s); %d back-test forecasts stored",
                         mv.version, r.name, mv.wmape, mv.coverage, n)
            planning.ensure_auto_inputs(db, r, get_settings().business_date, planning.HORIZON_DAYS)
            db.commit()
        # after an update, rebuild outdated models before anyone sees their old scores
        for r in db.scalars(select(Restaurant).where(Restaurant.deleted_at.is_(None))).all():
            if planning.active_model(db, r.id) is not None:
                planning.ensure_model(db, r)
                db.commit()
