from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..engine import fifo
from ..engine.units import IngredientUnit, gross_per_portion
from ..models import Batch, Dish, Ingredient, RecipeItem, StockMovement


def business_date() -> date:
    return get_settings().business_date


def business_start(tz: str = "Asia/Baku") -> datetime:
    return datetime.combine(business_date(), time(8, 0), tzinfo=ZoneInfo(tz))


def business_now(tz: str = "Asia/Baku") -> datetime:
    now_t = datetime.now(ZoneInfo(tz)).time()
    return datetime.combine(business_date(), now_t, tzinfo=ZoneInfo(tz))


def ingredient_unit(ing: Ingredient) -> IngredientUnit:
    return IngredientUnit(ing.unit, ing.unit_weight_g, ing.density_g_per_ml)


def gross_map(db: Session, restaurant_id: str) -> dict[tuple[str, str], float]:
    rows = db.scalars(
        select(RecipeItem).join(Dish, Dish.id == RecipeItem.dish_id).where(Dish.restaurant_id == restaurant_id)
    ).all()
    by_dish: dict[str, list[RecipeItem]] = defaultdict(list)
    for r in rows:
        by_dish[r.dish_id].append(r)

    memo: dict[str, dict[str, float]] = {}

    def resolve(did: str, trail: frozenset[str], depth: int = 0) -> dict[str, float]:
        if did in memo:
            return memo[did]
        if did in trail or depth > 4:
            return {}
        acc: dict[str, float] = defaultdict(float)
        next_trail = trail | {did}
        for item in by_dish.get(did, ()):
            if item.ingredient_id and item.ingredient is not None:
                acc[item.ingredient_id] += gross_per_portion(
                    item.qty_per_portion, item.recipe_unit, item.yield_pct, ingredient_unit(item.ingredient)
                )
            elif item.sub_dish_id:
                factor = float(item.qty_per_portion) / float(item.yield_pct)
                for ing_id, q in resolve(item.sub_dish_id, next_trail, depth + 1).items():
                    acc[ing_id] += factor * q
        res = dict(acc)
        memo[did] = res
        return res

    out: dict[tuple[str, str], float] = {}
    for did in by_dish:
        for ing_id, q in resolve(did, frozenset()).items():
            out[(did, ing_id)] = q
    return out


def on_hand(db: Session, ingredient_id: str) -> float:
    v = db.execute(text("SELECT on_hand FROM v_ingredient_stock WHERE ingredient_id = :i"),
                   {"i": bytes.fromhex(ingredient_id)}).scalar()
    return float(v or 0)


def open_lots(db: Session, ingredient_id: str) -> list[Batch]:
    return list(db.scalars(select(Batch).where(Batch.ingredient_id == ingredient_id, Batch.qty_remaining > 0)
                          .order_by(Batch.expires_at, Batch.id).with_for_update()))


def consume(db: Session, ingredient_id: str, quantity: float, movement_type: str, user_id: str | None,
            waste_id: str | None = None, on: date | None = None) -> tuple[list[fifo.Take], float]:
    lots = open_lots(db, ingredient_id)
    by_id = {b.id: b for b in lots}
    takes, shortfall = fifo.allocate(
        [fifo.Lot(b.id, b.qty_remaining, b.expires_at, b.unit_cost) for b in lots], quantity)
    day = on or business_date()
    for t in takes:
        b = by_id[t.batch_id]
        b.qty_remaining = round(b.qty_remaining - t.quantity, 3)
        db.add(StockMovement(ingredient_id=ingredient_id, batch_id=b.id, waste_id=waste_id, movement_type=movement_type,
                             quantity=-t.quantity, unit_cost=t.unit_cost, business_date=day, created_by=user_id))
    if shortfall > 0:
        ing = db.get(Ingredient, ingredient_id)
        db.add(StockMovement(ingredient_id=ingredient_id, waste_id=waste_id, movement_type="SHORTFALL",
                             quantity=-shortfall, unit_cost=ing.cost_per_unit if ing else 0, business_date=day,
                             created_by=user_id))
    db.flush()
    return takes, shortfall


def receive(db: Session, ing: Ingredient, quantity: float, unit_cost: float, user_id: str | None,
            po_line_id: str | None = None, expires_at: datetime | None = None,
            movement_type: str = "RECEIPT", tz: str = "Asia/Baku") -> Batch:
    received = business_start(tz)
    b = Batch(ingredient_id=ing.id, po_line_id=po_line_id, qty_received=round(quantity, 3),
              qty_remaining=round(quantity, 3), unit_cost=unit_cost, received_at=received,
              expires_at=expires_at or received + timedelta(days=ing.shelf_life_days))
    db.add(b)
    db.flush()
    db.add(StockMovement(ingredient_id=ing.id, batch_id=b.id, movement_type=movement_type, quantity=round(quantity, 3),
                         unit_cost=unit_cost, business_date=business_date(), created_by=user_id))
    return b


def count(db: Session, ing: Ingredient, counted: float, user_id: str | None, tz: str = "Asia/Baku") -> float:
    diff = round(counted - on_hand(db, ing.id), 3)
    if diff < 0:
        consume(db, ing.id, -diff, "COUNT_ADJUST", user_id)
    elif diff > 0:
        receive(db, ing, diff, ing.cost_per_unit, user_id, movement_type="COUNT_ADJUST", tz=tz)
    return diff
