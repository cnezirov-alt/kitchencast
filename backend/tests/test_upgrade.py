"""What happens to stored data when the active model has to be rebuilt."""
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models import DemandForecast, Dish, Restaurant
from app.services import planning
from conftest import DISH, R, R2


def _rows(db, rid, past: bool):
    today = planning.stock.business_date()
    found = db.scalars(select(DemandForecast).join(Dish).where(Dish.restaurant_id == rid)).all()
    return [f for f in found if (f.forecast_date < today) == past]


def _make_outdated(db, rid) -> None:
    """The stored hash no longer matches the model files, and the stored numbers are clearly wrong."""
    planning.active_model(db, rid).artifact_sha256 = "0" * 64
    for f in _rows(db, rid, True) + _rows(db, rid, False):
        f.p10_portions = f.p50_portions = f.p90_portions = 1
    db.commit()


def test_rebuild_updates_forecasts_and_keeps_what_people_entered():
    with SessionLocal() as db:
        r = db.get(Restaurant, R)
        planning.plan(db, r, date(2025, 2, 10))  # a day beyond the two-week horizon
        past = _rows(db, R, True)
        opened_day = past[0].forecast_date
        planning.plan(db, r, opened_day)  # opening a past day rewrites its back-test rows
        kept = next(f for f in past if f.forecast_date != opened_day)
        kept.actual_qty, kept.is_stockout = 999, True
        kept.override_p10, kept.override_p50, kept.override_p90 = 4, 5, 6
        db.commit()
        key, count = kept.id, len(_rows(db, R, True))
        _make_outdated(db, R)

        planning.plan(db, r, date(2025, 1, 4))
        db.commit()
        db.expire_all()
        kept = db.get(DemandForecast, key)
        assert (kept.actual_qty, kept.is_stockout) == (999, True)
        assert (kept.override_p10, kept.override_p50, kept.override_p90) == (4, 5, 6)
        assert kept.p50_portions > 1
        assert len(_rows(db, R, True)) == count
        assert all(f.p50_portions > 1 for f in _rows(db, R, False))


def test_rebuild_keeps_the_history_of_a_restaurant_without_source_data():
    with SessionLocal() as db:
        r = db.get(Restaurant, R2)
        past = len(_rows(db, R2, True))
        r.source_ref = None
        planning.generate(db, r, planning.stock.business_date(), 1)
        today = next(f for f in _rows(db, R2, False) if f.dish_id not in DISH.values())
        today.actual_qty = 50  # a normal daily import scores an ordinary forecast
        db.commit()
        _make_outdated(db, R2)
        planning.ensure_model(db, r)
        db.commit()
        assert past > 0 and len(_rows(db, R2, True)) == past
        assert all(f.p50_portions > 1 for f in _rows(db, R2, True))


def test_retraining_on_the_same_data_is_accepted():
    with SessionLocal() as db:
        result = planning.retrain(db, db.get(Restaurant, R))
        db.commit()
        assert result["activated"], result
