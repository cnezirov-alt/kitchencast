from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

CSV_DISH_MAP = {
    "Beef Rendang": "Dana Qovurma",
    "Nasi Lemak": "Shah Plov",
    "Chicken Chop": "Chicken Shashlik",
    "Mushroom Soup": "Mushroom Soup",
    "Spaghetti Carbonara": "Spaghetti Carbonara",
    "Kaya Toast Set": "Baku Breakfast Set",
    "Cendol": "Baku Pakhlava",
    "Teh Tarik": "Azeri Black Tea",
    "Iced Lemon Tea": "Homemade Lemonade",
    "Laksa": "Dushbara Soup",
    "Roti Canai": "Herb Qutab",
    "Char Kway Teow": "Saj Qovurma",
    "Tandoori Chicken": "Tabaka Chicken",
    "Chicken Rice": "Sabzi Plov",
}
CSV_DISH_ALIASES = {k.lower(): v for k, v in CSV_DISH_MAP.items()}
CSV_TYPE_MAP = {"Kopitiam": "Tea House"}

ALPHAS = {"p10": 0.1, "p50": 0.5, "p90": 0.9}
CATEGORICAL = ["restaurant_type", "restaurant_ref", "dish", "meal_slot", "weather"]
NUMERIC = ["dow", "month", "special_event", "is_promotion"]
FEATURES = CATEGORICAL + NUMERIC
# Left out on purpose: bookings (the training value was calculated from the sales themselves) and price
# (training prices are from another market, and the price of a future day is not known).
PARAMS = {
    "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 15, "feature_fraction": 0.9,
    "bagging_fraction": 0.9, "bagging_freq": 1, "lambda_l2": 1.0, "verbose": -1,
    "seed": 42, "deterministic": True, "force_row_wise": True, "num_threads": 1,
}
ROUNDS = 400
# The sales data has no bookings. Planning assumes that a usual slot has 35 bookings per 100 portions.
# This is used only to judge a number the chef enters, never as a model input.
COVERS_PER_PORTION = 0.35
CAL_DAYS, HOLDOUT_DAYS, TARGET_COVERAGE = 45, 14, 0.80
SLOTS = ("BREAKFAST", "LUNCH", "DINNER")
WEATHER = ("SUNNY", "CLOUDY", "RAINY")


def load_kaggle_csv(path: str | Path) -> pd.DataFrame:
    raw = pd.read_csv(path)
    df = pd.DataFrame({
        "date": pd.to_datetime(raw["date"], format="%m/%d/%Y"),
        "restaurant_ref": raw["restaurant_id"].astype(int),
        "restaurant_type": raw["restaurant_type"].astype(str).replace(CSV_TYPE_MAP),
        "dish": raw["menu_item_name"].astype(str).replace(CSV_DISH_MAP),
        "meal_slot": raw["meal_type"].astype(str).str.upper(),
        "quantity": raw["quantity_sold"].astype(float),
        "unit_price": raw["actual_selling_price"].astype(float),
        "special_event": raw["special_event"].astype(str).str.upper().eq("TRUE").astype(int),
        "is_promotion": raw["has_promotion"].astype(str).str.upper().eq("TRUE").astype(int),
        "weather": raw["weather_condition"].astype(str).str.upper(),
    })
    df = df[df["meal_slot"].isin(SLOTS) & df["weather"].isin(WEATHER) & (df["quantity"] >= 0)]
    keys = ["date", "restaurant_ref", "restaurant_type", "dish", "meal_slot"]
    return (df.groupby(keys, as_index=False)
              .agg(quantity=("quantity", "sum"), unit_price=("unit_price", "mean"),
                   special_event=("special_event", "max"), is_promotion=("is_promotion", "max"),
                   weather=("weather", "first")))


def add_calendar(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["dow"] = out["date"].dt.dayofweek
    out["month"] = out["date"].dt.month
    return out


@dataclass
class Models:
    boosters: dict[str, lgb.Booster]
    categories: dict[str, list]
    version: str
    train_rows: int
    margin: float = 0.0
    metrics: dict = field(default_factory=dict)
    baseline_covers: dict[str, float] = field(default_factory=dict)

    def frame(self, df: pd.DataFrame) -> pd.DataFrame:
        X = add_calendar(df) if "dow" not in df else df.copy()
        for c in CATEGORICAL:
            X[c] = pd.Categorical(X[c].astype(str), categories=self.categories[c])
        for c in NUMERIC:
            X[c] = X[c].astype(float)
        return X[FEATURES]

    def cover_baseline(self, ref: str, rtype: str, slot: str) -> float:
        return float(
            self.baseline_covers.get(f"ref:{ref}:{slot}")
            or self.baseline_covers.get(f"type:{rtype}:{slot}")
            or self.baseline_covers.get(f"slot:{slot}")
            or {"BREAKFAST": 20.0, "LUNCH": 45.0, "DINNER": 60.0}.get(slot, 40.0)
        )


def _categories(df: pd.DataFrame) -> dict[str, list]:
    return {c: sorted(df[c].astype(str).unique().tolist()) for c in CATEGORICAL}


def _baselines(df: pd.DataFrame) -> dict[str, float]:
    """Usual number of bookings per restaurant, restaurant type and meal slot, from past sales."""
    out: dict[str, float] = {}
    if df.empty:
        return out
    totals = (df.assign(restaurant_ref=df["restaurant_ref"].astype(str))
                .groupby(["date", "restaurant_ref", "restaurant_type", "meal_slot"], as_index=False)["quantity"].sum())
    totals["covers"] = totals["quantity"] * COVERS_PER_PORTION
    for (ref, slot), val in totals.groupby(["restaurant_ref", "meal_slot"])["covers"].median().items():
        out[f"ref:{ref}:{slot}"] = round(float(val), 1)
    for (rt, slot), val in totals.groupby(["restaurant_type", "meal_slot"])["covers"].median().items():
        out[f"type:{rt}:{slot}"] = round(float(val), 1)
    for slot, val in totals.groupby("meal_slot")["covers"].median().items():
        out[f"slot:{slot}"] = round(float(val), 1)
    return out


def train(df: pd.DataFrame, version: str) -> Models:
    data = add_calendar(df)
    cats = _categories(data)
    m = Models(boosters={}, categories=cats, version=version, train_rows=len(data), baseline_covers=_baselines(data))
    X = m.frame(data)
    y = data["quantity"].astype(float).to_numpy()
    for name, alpha in ALPHAS.items():
        ds = lgb.Dataset(X, label=y, categorical_feature=CATEGORICAL, free_raw_data=False)
        m.boosters[name] = lgb.train({**PARAMS, "objective": "quantile", "alpha": alpha}, ds, num_boost_round=ROUNDS)
    return m


def sort_quantiles(p10: np.ndarray, p50: np.ndarray, p90: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    stacked = np.sort(np.vstack([p10, p50, p90]).T, axis=1)
    stacked = np.ceil(np.clip(stacked, 0, None))
    return stacked[:, 0].astype(int), stacked[:, 1].astype(int), stacked[:, 2].astype(int)


def _raw(m: Models, df: pd.DataFrame) -> dict[str, np.ndarray]:
    X = m.frame(df)
    return {k: b.predict(X) for k, b in m.boosters.items()}


def predict(m: Models, df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    t0 = time.perf_counter()
    raw = _raw(m, df)
    p50 = raw["p50"]
    lo = raw["p10"] - m.margin * np.maximum(p50, 1)
    hi = raw["p90"] + m.margin * np.maximum(p50, 1)
    p10, p50, p90 = sort_quantiles(lo, p50, hi)
    return p10, p50, p90, int(round((time.perf_counter() - t0) * 1000))


def conformal_margin(m: Models, cal: pd.DataFrame, target: float = TARGET_COVERAGE) -> float:
    if cal.empty:
        return 0.0
    raw = _raw(m, cal)
    y, base = cal["quantity"].to_numpy(float), np.maximum(raw["p50"], 1)
    scores = np.maximum((raw["p10"] - y) / base, (y - raw["p90"]) / base)
    n = len(scores)
    return float(max(0.0, np.quantile(scores, min(1.0, math.ceil((n + 1) * target) / n))))


def wmape(actual: np.ndarray, p50: np.ndarray) -> float:
    actual = np.asarray(actual, dtype=float)
    total = actual.sum()
    return float(np.abs(actual - np.asarray(p50, dtype=float)).sum() / total) if total > 0 else math.nan


def coverage(actual: np.ndarray, p10: np.ndarray, p90: np.ndarray) -> float:
    a = np.asarray(actual, dtype=float)
    return float(((a >= p10) & (a <= p90)).mean()) if a.size else math.nan


def fit(df: pd.DataFrame, end: pd.Timestamp, version: str) -> tuple[Models, pd.DataFrame]:
    end = pd.Timestamp(end)
    cal_start, hold_start = end - pd.Timedelta(days=CAL_DAYS), end - pd.Timedelta(days=HOLDOUT_DAYS)
    data = df[df["date"] < end]
    train_df = data[data["date"] < cal_start]
    if train_df.empty:
        train_df = data
    m = train(train_df, version)
    m.margin = conformal_margin(m, data[(data["date"] >= cal_start) & (data["date"] < hold_start)])
    hold = data[data["date"] >= hold_start].copy()
    if hold.empty:
        m.metrics = {"wmape": None, "coverage": None, "holdout_rows": 0, "margin": round(m.margin, 4),
                     "train_end": str(cal_start.date()), "holdout_start": str(hold_start.date()), "end": str(end.date())}
        return m, hold
    p10, p50, p90, _ = predict(m, hold)
    hold["p10"], hold["p50"], hold["p90"] = p10, p50, p90
    w_val = wmape(hold["quantity"], hold["p50"])
    c_val = coverage(hold["quantity"], hold["p10"], hold["p90"])
    m.metrics = {"wmape": round(w_val, 4) if math.isfinite(w_val) else None,
                 "coverage": round(c_val, 4) if math.isfinite(c_val) else None,
                 "holdout_rows": int(len(hold)), "margin": round(m.margin, 4),
                 "train_end": str(cal_start.date()), "holdout_start": str(hold_start.date()), "end": str(end.date())}
    return m, hold


def backtest(df: pd.DataFrame, cutoff: pd.Timestamp, version: str) -> tuple[Models, pd.DataFrame]:
    m, _ = fit(df, cutoff, version)
    test_df = df[df["date"] >= cutoff].copy()
    p10, p50, p90, _ = predict(m, test_df)
    test_df["p10"], test_df["p50"], test_df["p90"] = p10, p50, p90
    return m, test_df


def passes_gate(candidate: dict, active: dict | None, min_coverage: float = 0.75) -> bool:
    cand_cov = candidate.get("coverage")
    cand_wmape = candidate.get("wmape")
    if cand_cov is None or cand_wmape is None or not math.isfinite(cand_cov) or not math.isfinite(cand_wmape):
        return False
    if cand_cov < min_coverage:
        return False
    if active is None or active.get("wmape") is None:
        return True
    return cand_wmape <= active["wmape"]


def save(m: Models, directory: str | Path) -> tuple[Path, str]:
    d = Path(directory) / m.version
    d.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, b in m.boosters.items():
        p = d / f"{name}.txt"
        p.write_text(b.model_to_string(), encoding="utf-8")
        files[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    manifest = {"version": m.version, "train_rows": m.train_rows, "categories": m.categories,
                "margin": m.margin, "files": files, "metrics": m.metrics,
                "baseline_covers": m.baseline_covers}
    mp = d / "manifest.json"
    mp.write_text(json.dumps(manifest, indent=1, allow_nan=False), encoding="utf-8")
    return mp, hashlib.sha256(mp.read_bytes()).hexdigest()


def load(directory: str | Path, version: str) -> Models:
    d = Path(directory) / version
    manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    boosters = {}
    for name, digest in manifest["files"].items():
        p = d / f"{name}.txt"
        if hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            raise ValueError(f"model file {p.name} does not match its manifest hash")
        boosters[name] = lgb.Booster(model_str=p.read_text(encoding="utf-8"))
    return Models(boosters=boosters, categories=manifest["categories"], version=manifest["version"],
                  train_rows=manifest["train_rows"], margin=manifest.get("margin", 0.0),
                  metrics=manifest.get("metrics", {}),
                  baseline_covers=manifest.get("baseline_covers", {}))
