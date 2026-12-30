from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np

Z_95 = 1.65


def bom_matrix(dish_ids: Sequence[str], ingredient_ids: Sequence[str],
               gross: Mapping[tuple[str, str], float]) -> np.ndarray:
    d_index = {d: i for i, d in enumerate(dish_ids)}
    i_index = {g: j for j, g in enumerate(ingredient_ids)}
    m = np.zeros((len(dish_ids), len(ingredient_ids)))
    for (dish, ing), q in gross.items():
        if dish in d_index and ing in i_index:
            m[d_index[dish], i_index[ing]] = q
    return m


def ingredient_need(portions: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    return np.asarray(portions, dtype=float) @ matrix


def safety_stock(d_avg: float, sd_d: float, l_avg: float, sd_l: float, z: float = Z_95) -> float:
    l_avg = max(l_avg, 0.0)
    return z * math.sqrt(l_avg * sd_d ** 2 + d_avg ** 2 * sd_l ** 2)


def order_quantity(need: float, ss: float, usable_stock: float, on_order: float,
                   d_avg: float, shelf_life_days: int, pack_size: float = 1.0,
                   min_order_qty: float = 0.0) -> float:
    qty = max(0.0, need + ss - usable_stock - on_order)
    if d_avg > 0:
        qty = min(qty, d_avg * shelf_life_days)
    if qty <= 0:
        return 0.0
    if min_order_qty > 0:
        qty = max(qty, min_order_qty)
    if pack_size > 0 and pack_size != 1.0:
        qty = math.ceil((qty - 1e-9) / pack_size) * pack_size
    return qty


def usage_stats(daily_usage: Sequence[float]) -> tuple[float, float]:
    arr = np.asarray(list(daily_usage), dtype=float)
    if arr.size == 0:
        return 0.0, 0.0
    return float(arr.mean()), float(arr.std(ddof=1)) if arr.size > 1 else 0.0
