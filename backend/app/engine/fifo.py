from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Lot:
    batch_id: str
    remaining: float
    expires_at: datetime
    unit_cost: float


@dataclass(frozen=True)
class Take:
    batch_id: str
    quantity: float
    unit_cost: float


def allocate(lots: list[Lot], quantity: float) -> tuple[list[Take], float]:
    if quantity <= 0:
        return [], 0.0
    takes: list[Take] = []
    left = quantity
    for lot in sorted(lots, key=lambda x: (x.expires_at, x.batch_id)):
        if left <= 1e-9:
            break
        if lot.remaining <= 0:
            continue
        q = min(lot.remaining, left)
        takes.append(Take(lot.batch_id, round(q, 3), lot.unit_cost))
        left -= q
    shortfall = round(max(left, 0.0), 3)
    return takes, shortfall


def value(takes: list[Take]) -> float:
    return round(sum(t.quantity * t.unit_cost for t in takes), 2)
