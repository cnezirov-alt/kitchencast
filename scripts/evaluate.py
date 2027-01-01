"""Measure the forecast on six separate 14-day periods and compare it with simple averages.

For each period the model is trained only on earlier days.

Usage: python scripts/evaluate.py [path/to/restaurant_sales_data.csv]
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.engine import forecast as fc  # noqa: E402

PERIODS = 6
# The last one uses most of what the model knows, so it is the fair comparison.
BASELINES = {"dish": ["dish"], "dish+slot": ["dish", "meal_slot"],
             "dish+promo": ["dish", "is_promotion"],
             "dish+slot+day+promo": ["dish", "meal_slot", "dow", "is_promotion"]}


def average(train: pd.DataFrame, test: pd.DataFrame, keys: list[str]) -> pd.Series:
    values = train.groupby(keys)["quantity"].median().rename("value").reset_index()
    return test.merge(values, on=keys, how="left")["value"].fillna(train["quantity"].median())


def score(path: str, back: int) -> dict:
    df = fc.load_kaggle_csv(path)
    end = df["date"].max() + pd.Timedelta(days=1 - fc.HOLDOUT_DAYS * back)
    model, hold = fc.fit(df[df["date"] < end], end, "evaluate")
    hold = fc.add_calendar(hold)
    train = fc.add_calendar(df[df["date"] < hold["date"].min()])
    row = {"from": hold["date"].min().date(), "to": hold["date"].max().date(), "rows": len(hold),
           "model": model.metrics["wmape"], "coverage": model.metrics["coverage"]}
    for name, keys in BASELINES.items():
        row[name] = fc.wmape(hold["quantity"], average(train, hold, keys))
    return row


def main() -> None:
    path = str(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data" / "restaurant_sales_data.csv")
    with ProcessPoolExecutor(max_workers=3) as pool:
        table = pd.DataFrame(pool.map(score, [path] * PERIODS, range(PERIODS)))
    numbers = list(table.columns[3:])
    table.loc[len(table)] = ["mean", "", int(table["rows"].sum()), *table[numbers].mean()]
    table[numbers] = table[numbers].map("{:.1%}".format)
    print("wMAPE (lower is better); coverage target 80%; the last four columns are group medians")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
