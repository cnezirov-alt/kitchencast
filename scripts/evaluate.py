"""Measure the forecast on the last 14 days without the leaked input.

In training data `confirmed_covers` is derived from the quantity sold in the same
meal slot, so a score measured with it is far too good. This script replaces it
with a constant and compares the model with simple baselines on the same days.

Usage: python scripts/evaluate.py [path/to/restaurant_sales_data.csv]
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engine import forecast as fc  # noqa: E402


def baseline(train: pd.DataFrame, test: pd.DataFrame, keys: list[str]) -> float:
    means = train.groupby(keys)["quantity"].mean().rename("mean").reset_index()
    guess = test.merge(means, on=keys, how="left")["mean"].fillna(train["quantity"].mean())
    return fc.wmape(test["quantity"], guess)


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "data" / "restaurant_sales_data.csv"
    df = fc.load_kaggle_csv(path)
    df["confirmed_covers"] = 30.0
    end = df["date"].max() + pd.Timedelta(days=1)
    model, hold = fc.fit(df, end, "evaluate")
    train = df[df["date"] < hold["date"].min()]
    print(f"held-out days: {hold['date'].min().date()} to {hold['date'].max().date()}, {len(hold)} rows")
    print(f"model wMAPE:                      {model.metrics['wmape']:.1%}")
    print(f"P10-P90 coverage:                 {model.metrics['coverage']:.1%}")
    print(f"baseline, dish average:           {baseline(train, hold, ['dish']):.1%}")
    print(f"baseline, dish and restaurant type: {baseline(train, hold, ['dish', 'restaurant_type']):.1%}")
    print(f"baseline, dish and meal slot:     {baseline(train, hold, ['dish', 'meal_slot']):.1%}")
    print(f"baseline, restaurant and slot:    {baseline(train, hold, ['restaurant_ref', 'meal_slot']):.1%}")


if __name__ == "__main__":
    main()
