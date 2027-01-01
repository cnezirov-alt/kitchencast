from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.engine import bom, fifo, forecast, units
from app.engine.units import IngredientUnit, UnitConversionError
from app.services import az_calendar, zones

KG, L_MILK = IngredientUnit("KG"), IngredientUnit("L", density_g_per_ml=1.03)
EGGS = IngredientUnit("UNIT", unit_weight_g=60)
DATA = Path(__file__).resolve().parents[2] / "data" / "restaurant_sales_data.csv"


def test_beef_180g_yield_080_is_0225_kg():
    assert units.gross_per_portion(180, "G", 0.80, KG) == pytest.approx(0.225)


@pytest.mark.parametrize("qty,unit,ing,expected", [
    (180, "G", KG, 0.18), (2, "KG", KG, 2.0), (250, "ML", IngredientUnit("L"), 0.25),
    (103, "G", L_MILK, 0.1), (2, "UNIT", EGGS, 2.0), (120, "G", EGGS, 2.0),
    (3, "UNIT", IngredientUnit("KG", unit_weight_g=500), 1.5),
])
def test_conversions(qty, unit, ing, expected):
    assert units.to_base(qty, unit, ing) == pytest.approx(expected)


def test_conversion_without_needed_data_is_rejected():
    with pytest.raises(UnitConversionError):
        units.to_base(100, "G", IngredientUnit("UNIT"))
    with pytest.raises(UnitConversionError):
        units.to_base(100, "ML", IngredientUnit("KG"))


def test_rice_yield_above_one_reduces_purchased_quantity():

    assert units.gross_per_portion(250, "G", 2.5, KG) == pytest.approx(0.1)
    with pytest.raises(UnitConversionError):
        units.gross_per_portion(250, "G", 3.5, KG)


def test_bom_need_is_portions_times_matrix():
    m = bom.bom_matrix(["d1", "d2"], ["beef", "rice"],
                       {("d1", "beef"): 0.225, ("d1", "rice"): 0.1, ("d2", "rice"): 0.08})
    need = bom.ingredient_need(np.array([100, 50]), m)
    assert need == pytest.approx([22.5, 14.0])


def test_safety_stock_formula_and_positive_with_punctual_supplier():
    ss = bom.safety_stock(d_avg=10, sd_d=3, l_avg=2, sd_l=0.5)
    assert ss == pytest.approx(1.65 * np.sqrt(2 * 9 + 100 * 0.25))
    assert bom.safety_stock(d_avg=10, sd_d=3, l_avg=2, sd_l=0) > 0


def test_order_quantity_subtracts_stock_and_open_orders_and_respects_shelf_life():
    assert bom.order_quantity(need=40, ss=5, usable_stock=10, on_order=15, d_avg=10, shelf_life_days=30) == pytest.approx(20)
    assert bom.order_quantity(need=10, ss=2, usable_stock=30, on_order=0, d_avg=5, shelf_life_days=30) == 0
    assert bom.order_quantity(need=100, ss=10, usable_stock=0, on_order=0, d_avg=10, shelf_life_days=3) == pytest.approx(30)
    assert bom.order_quantity(need=12, ss=1, usable_stock=0, on_order=0, d_avg=5, shelf_life_days=30, pack_size=5, min_order_qty=10) == pytest.approx(15)
    assert bom.order_quantity(need=3, ss=1, usable_stock=0, on_order=0, d_avg=5, shelf_life_days=30, pack_size=5, min_order_qty=10) == pytest.approx(10)


def test_fifo_takes_earliest_expiry_first_and_splits():
    t = datetime(2025, 1, 2)
    lots = [fifo.Lot("late", 10, t + timedelta(days=5), 2.0), fifo.Lot("early", 4, t + timedelta(days=1), 3.0)]
    takes, short = fifo.allocate(lots, 7)
    assert [(x.batch_id, x.quantity) for x in takes] == [("early", 4), ("late", 3)]
    assert short == 0
    assert fifo.value(takes) == pytest.approx(4 * 3.0 + 3 * 2.0)


def test_fifo_shortfall_never_makes_stock_negative():
    takes, short = fifo.allocate([fifo.Lot("a", 2, datetime(2025, 1, 3), 1.0)], 5)
    assert sum(x.quantity for x in takes) == 2 and short == 3


def test_quantile_sorting_removes_crossing():
    p10, p50, p90 = forecast.sort_quantiles(np.array([12.2, -1.0]), np.array([10.1, 3.0]), np.array([9.0, 2.5]))
    assert list(p10) == [9, 0] and list(p50) == [11, 3] and list(p90) == [13, 3]
    assert all(a <= b <= c for a, b, c in zip(p10, p50, p90))


def test_gate():
    assert forecast.passes_gate({"wmape": 0.3, "coverage": 0.8}, None)
    assert not forecast.passes_gate({"wmape": 0.3, "coverage": 0.6}, None)
    assert not forecast.passes_gate({"wmape": 0.4, "coverage": 0.8}, {"wmape": 0.35})


def _small_sales() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = [{"date": pd.Timestamp("2024-09-01") + pd.Timedelta(days=d), "restaurant_ref": ref,
             "restaurant_type": "Cafe", "dish": dish, "meal_slot": slot, "weather": "SUNNY",
             "special_event": 0, "is_promotion": 0, "unit_price": 10.0, "quantity": float(rng.integers(20, 80))}
            for d in range(90) for ref in ("1", "2") for dish in ("A", "B") for slot in ("LUNCH", "DINNER")]
    return pd.DataFrame(rows)


def _as_csv(df: pd.DataFrame, path: Path) -> Path:
    pd.DataFrame({
        "date": df["date"].dt.strftime("%m/%d/%Y"), "restaurant_id": df["restaurant_ref"],
        "restaurant_type": df["restaurant_type"], "menu_item_name": df["dish"],
        "meal_type": df["meal_slot"].str.title(), "quantity_sold": df["quantity"],
        "actual_selling_price": df["unit_price"], "special_event": "FALSE", "has_promotion": "FALSE",
        "weather_condition": "Sunny",
    }).to_csv(path, index=False)
    return path


def test_forecast_does_not_see_the_sales_it_is_scored_on(tmp_path):
    df = _small_sales()
    end = df["date"].max() + pd.Timedelta(days=1)
    changed = df.copy()
    last_days = changed["date"] >= end - pd.Timedelta(days=forecast.HOLDOUT_DAYS)
    changed.loc[last_days, "quantity"] *= 10
    _, hold = forecast.fit(forecast.load_kaggle_csv(_as_csv(df, tmp_path / "a.csv")), end, "a")
    _, hold_changed = forecast.fit(forecast.load_kaggle_csv(_as_csv(changed, tmp_path / "b.csv")), end, "b")
    assert hold_changed["quantity"].sum() == pytest.approx(hold["quantity"].sum() * 10)
    for col in ("p10", "p50", "p90"):
        assert (hold[col].to_numpy() == hold_changed[col].to_numpy()).all()


def test_bookings_are_not_a_model_input_but_keep_a_usual_level():
    df = _small_sales()
    assert not {"confirmed_covers", "unit_price"} & set(forecast.FEATURES)
    m = forecast.train(df, "t")
    lunch = df[(df["restaurant_ref"] == "1") & (df["meal_slot"] == "LUNCH")].groupby("date")["quantity"].sum()
    assert m.cover_baseline("1", "Cafe", "LUNCH") == pytest.approx(lunch.median() * forecast.COVERS_PER_PORTION, abs=0.1)


@pytest.mark.skipif(not DATA.exists(), reason="Kaggle file not present")
def test_model_on_kaggle_data_beats_naive_mean_and_round_trips(tmp_path):
    df = forecast.load_kaggle_csv(DATA)
    assert len(df) > 9000 and set(df["meal_slot"]) == {"BREAKFAST", "LUNCH", "DINNER"}
    m, test = forecast.backtest(df, pd.Timestamp("2024-11-01"), "t1")
    assert (test["p10"] <= test["p50"]).all() and (test["p50"] <= test["p90"]).all()
    model_wmape = forecast.wmape(test["quantity"], test["p50"])
    naive = df[df["date"] < "2024-11-01"].groupby("dish")["quantity"].mean()
    naive_wmape = forecast.wmape(test["quantity"], test["dish"].map(naive).fillna(naive.mean()))
    assert model_wmape < naive_wmape
    assert forecast.coverage(test["quantity"], test["p10"], test["p90"]) >= 0.75
    m2, hold = forecast.fit(df, pd.Timestamp("2025-01-02"), "t2")
    assert m2.metrics["coverage"] >= 0.70 and m2.metrics["holdout_rows"] > 100
    path, digest = forecast.save(m, tmp_path)
    again = forecast.load(tmp_path, "t1")
    a, b = forecast.predict(m, test.head(20))[:3], forecast.predict(again, test.head(20))[:3]
    assert all((x == y).all() for x, y in zip(a, b))
    assert len(digest) == 64


def test_az_calendar_holidays_mourning_bridge_and_paydays():
    assert az_calendar.day_event(date(2025, 1, 2))["code"] == "NEW_YEAR"
    assert az_calendar.is_auto_event(date(2025, 1, 2), "DINNER") is True
    assert az_calendar.day_event(date(2025, 1, 3))["kind"] == "PAYDAY"
    assert az_calendar.is_auto_event(date(2025, 1, 3), "LUNCH") is True
    assert az_calendar.is_auto_event(date(2025, 1, 3), "BREAKFAST") is False
    assert az_calendar.day_event(date(2025, 1, 15))["kind"] == "PAYDAY"
    mourn = az_calendar.day_event(date(2025, 1, 20))
    assert mourn["code"] == "JAN_20" and mourn["kind"] == "MOURNING"
    assert az_calendar.is_auto_event(date(2025, 1, 20), "DINNER") is False
    assert az_calendar.day_event(date(2025, 3, 8))["code"] == "WOMENS_DAY"
    assert az_calendar.day_event(date(2025, 3, 10))["code"] == "HOLIDAY_BRIDGE"
    assert az_calendar.day_event(date(2025, 3, 18))["code"] == "ILAXIR_CERSENBE"
    assert az_calendar.day_event(date(2025, 3, 21))["code"] == "NOVRUZ"
    assert az_calendar.day_event(date(2025, 3, 30))["code"] == "RAMAZAN"
    assert az_calendar.day_event(date(2025, 6, 6))["code"] == "QURBAN"


def test_location_zone_multipliers():
    sat = date(2025, 1, 4)
    tue = date(2025, 1, 7)
    jan20 = date(2025, 1, 20)
    m_mall = zones.zone_multiplier("MALL", sat, "LUNCH", "SUNNY", None)
    m_tour = zones.zone_multiplier("TOURIST", sat, "LUNCH", "SUNNY", None)
    m_res = zones.zone_multiplier("RESIDENTIAL", sat, "LUNCH", "SUNNY", None)
    m_bus = zones.zone_multiplier("BUSINESS", sat, "LUNCH", "SUNNY", None)
    assert m_mall > m_tour > m_res > 1.0 > m_bus
    assert zones.zone_multiplier("BUSINESS", tue, "LUNCH", "SUNNY", None) > 1.15
    assert zones.zone_multiplier("MALL", sat, "LUNCH", "RAINY", None) > m_mall
    assert zones.zone_multiplier("TOURIST", sat, "LUNCH", "RAINY", None) < m_tour
    assert zones.zone_multiplier("TOURIST", jan20, "DINNER", "SUNNY", az_calendar.day_event(jan20)) == 0.85
