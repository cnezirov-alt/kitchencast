from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_session
from ..engine.units import IngredientUnit, UnitConversionError, gross_per_portion
from ..models import Dish, Ingredient, RecipeItem, Restaurant, Supplier, User
from ..schemas import BaseUnit, Category, RecipeUnit, TrimmedName
from ..security import current_user
from ..services import stock, tiers
from ..services.access import ALL, KITCHEN, MANAGERS, PURCHASING, require_guid, require_member

router = APIRouter(prefix="/api/restaurants/{rid}", tags=["menu"])
COST_WARNING = 0.40


class DishIn(BaseModel):
    name: TrimmedName
    category: Category
    menu_price: float = Field(default=0.0, ge=0, le=100000, allow_inf_nan=False)
    is_signature: bool = False
    is_active: bool = True


class RecipeLine(BaseModel):
    ingredient_id: str | None = None
    sub_dish_id: str | None = None
    qty_per_portion: float = Field(ge=0.001, le=100000, allow_inf_nan=False)
    recipe_unit: RecipeUnit = "UNIT"
    yield_pct: float = Field(default=1.0, ge=0.10, le=3.00, allow_inf_nan=False)

    @model_validator(mode="after")
    def exactly_one_target(self):
        if (self.ingredient_id is None) == (self.sub_dish_id is None):
            raise ValueError("Specify either ingredient_id or sub_dish_id.")
        return self


class IngredientIn(BaseModel):
    name: TrimmedName
    unit: BaseUnit
    unit_weight_g: float | None = Field(default=None, gt=0, le=100000, allow_inf_nan=False)
    density_g_per_ml: float | None = Field(default=None, gt=0, le=100, allow_inf_nan=False)
    cost_per_unit: float = Field(ge=0, le=100000, allow_inf_nan=False)
    shelf_life_days: int = Field(ge=1, le=3650)
    pack_size: float = Field(default=1.0, ge=0.001, le=100000, allow_inf_nan=False)
    min_order_qty: float = Field(default=0.0, ge=0.0, le=100000, allow_inf_nan=False)
    supplier_id: str | None = None
    is_active: bool = True


class SupplierIn(BaseModel):
    name: TrimmedName
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    lead_time_days: int = Field(ge=0, le=60)
    lead_time_sd: float = Field(ge=0, le=30, allow_inf_nan=False)
    review_period_days: int = Field(ge=1, le=14)


def _commit(db: Session, what: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"A {what} with this name already exists.")


def _sub_cost(d: Dish, trail: frozenset[str] = frozenset(), depth: int = 0) -> float:
    if d.id in trail or depth > 4:
        return 0.0
    next_trail = trail | {d.id}
    total = 0.0
    for r in d.recipe:
        if r.ingredient_id and r.ingredient is not None:
            try:
                g = gross_per_portion(r.qty_per_portion, r.recipe_unit, r.yield_pct, stock.ingredient_unit(r.ingredient))
                total += g * r.ingredient.cost_per_unit
            except UnitConversionError:
                pass
        elif r.sub_dish_id and r.sub_dish is not None:
            total += (r.qty_per_portion / r.yield_pct) * _sub_cost(r.sub_dish, next_trail, depth + 1)
    return total


def dish_out(db: Session, d: Dish) -> dict:
    cost, problems = 0.0, []
    lines = []
    for r in d.recipe:
        if r.ingredient_id and r.ingredient is not None:
            try:
                g = gross_per_portion(r.qty_per_portion, r.recipe_unit, r.yield_pct, stock.ingredient_unit(r.ingredient))
            except UnitConversionError as exc:
                g, problems = None, problems + [f"{r.ingredient.name}: {exc}"]
            line_cost = round(g * r.ingredient.cost_per_unit, 3) if g is not None else None
            cost += line_cost or 0
            lines.append({"id": r.id, "kind": "ingredient", "ingredient_id": r.ingredient_id, "sub_dish_id": None,
                          "ingredient": r.ingredient.name, "base_unit": r.ingredient.unit,
                          "qty_per_portion": r.qty_per_portion, "recipe_unit": r.recipe_unit,
                          "yield_pct": r.yield_pct, "gross_per_portion": round(g, 4) if g is not None else None,
                          "line_cost": line_cost})
        elif r.sub_dish_id and r.sub_dish is not None:
            g = r.qty_per_portion / r.yield_pct
            sc = _sub_cost(r.sub_dish, frozenset({d.id}))
            line_cost = round(g * sc, 3)
            cost += line_cost
            lines.append({"id": r.id, "kind": "sub_dish", "ingredient_id": None, "sub_dish_id": r.sub_dish_id,
                          "ingredient": r.sub_dish.name, "base_unit": "UNIT",
                          "qty_per_portion": r.qty_per_portion, "recipe_unit": "UNIT",
                          "yield_pct": r.yield_pct, "gross_per_portion": round(g, 4),
                          "line_cost": line_cost})
    return {"id": d.id, "name": d.name, "category": d.category, "menu_price": d.menu_price, "is_signature": d.is_signature,
            "is_active": d.is_active, "recipe": lines, "cost_per_portion": round(cost, 2),
            "cost_ratio": round(cost / d.menu_price, 3) if d.menu_price else None,
            "cost_warning": bool(d.menu_price and cost / d.menu_price > COST_WARNING), "problems": problems}


@router.get("/dishes")
def dishes(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, ALL)
    rows = db.scalars(select(Dish).where(Dish.restaurant_id == m.restaurant_id).order_by(Dish.is_active.desc(), Dish.name))
    return [dish_out(db, d) for d in rows]


@router.post("/dishes", status_code=status.HTTP_201_CREATED)
def create_dish(rid: str, body: DishIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, KITCHEN)
    rest = db.get(Restaurant, m.restaurant_id)
    tiers.check_dish_allowed(db, rest, body.category, activating=True)
    data = body.model_dump(exclude={"is_active"})
    if body.category == "PREP":
        data["menu_price"] = 0.0
        data["is_signature"] = False
    d = Dish(restaurant_id=m.restaurant_id, **data)
    db.add(d)
    _commit(db, "dish")
    return dish_out(db, d)


def _dish(db: Session, rid: str, did: str) -> Dish:
    d = db.get(Dish, require_guid(did))
    if d is None or d.restaurant_id != rid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dish not found.")
    return d


@router.put("/dishes/{did}")
def update_dish(rid: str, did: str, body: DishIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, KITCHEN)
    rest = db.get(Restaurant, m.restaurant_id)
    d = _dish(db, m.restaurant_id, did)
    if (not d.is_active and body.is_active) or (d.category != body.category):
        tiers.check_dish_allowed(db, rest, body.category, activating=body.is_active and not d.is_active)
    if d.is_active and not body.is_active:
        d.deactivated_at = datetime.now(timezone.utc)
    elif body.is_active:
        d.deactivated_at = None
    for k, v in body.model_dump().items():
        setattr(d, k, v)
    if d.category == "PREP":
        d.menu_price = 0.0
        d.is_signature = False
    _commit(db, "dish")
    return dish_out(db, d)


def _creates_cycle(db: Session, root_id: str, candidate_sub_id: str) -> bool:
    if candidate_sub_id == root_id:
        return True
    stack = [candidate_sub_id]
    seen: set[str] = set()
    while stack:
        cur = stack.pop()
        if cur == root_id:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        for child_sub in db.scalars(select(RecipeItem.sub_dish_id).where(
            RecipeItem.dish_id == cur, RecipeItem.sub_dish_id.is_not(None)
        )):
            if child_sub:
                stack.append(child_sub)
    return False


@router.put("/dishes/{did}/recipe")
def set_recipe(rid: str, did: str, body: list[RecipeLine], user: User = Depends(current_user),
               db: Session = Depends(get_session)):
    m = require_member(db, user, rid, KITCHEN)
    d = _dish(db, m.restaurant_id, did)
    seen_targets: set[tuple[str, str]] = set()
    if d.is_active and not body:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "An active dish needs at least one ingredient.")
    new = []
    for x in body:
        if x.ingredient_id:
            iid = require_guid(x.ingredient_id)
            if ("ing", iid) in seen_targets:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "An ingredient can appear only once in a recipe.")
            seen_targets.add(("ing", iid))
            ing = db.get(Ingredient, iid)
            if ing is None or ing.restaurant_id != m.restaurant_id:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingredient not found.")
            try:
                gross_per_portion(x.qty_per_portion, x.recipe_unit, x.yield_pct, stock.ingredient_unit(ing))
            except UnitConversionError as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"{ing.name}: {exc}")
            new.append(RecipeItem(ingredient_id=ing.id, sub_dish_id=None, qty_per_portion=x.qty_per_portion,
                                  recipe_unit=x.recipe_unit, yield_pct=x.yield_pct))
        else:
            sid = require_guid(x.sub_dish_id or "")
            if ("sub", sid) in seen_targets:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A sub-recipe can appear only once in a recipe.")
            seen_targets.add(("sub", sid))
            sub = db.get(Dish, sid)
            if sub is None or sub.restaurant_id != m.restaurant_id or sub.category != "PREP":
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Sub-recipe not found or not a PREP item.")
            if _creates_cycle(db, d.id, sub.id):
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Sub-recipe cycle is not allowed.")
            new.append(RecipeItem(ingredient_id=None, sub_dish_id=sub.id, qty_per_portion=x.qty_per_portion,
                                  recipe_unit="UNIT", yield_pct=x.yield_pct))
    d.recipe.clear()
    db.flush()
    d.recipe.extend(new)
    db.commit()
    db.refresh(d)
    return dish_out(db, d)


def ing_out(db: Session, i: Ingredient) -> dict:
    return {"id": i.id, "name": i.name, "unit": i.unit, "unit_weight_g": i.unit_weight_g,
            "density_g_per_ml": i.density_g_per_ml, "cost_per_unit": i.cost_per_unit, "shelf_life_days": i.shelf_life_days,
            "pack_size": float(i.pack_size or 1.0), "min_order_qty": float(i.min_order_qty or 0.0),
            "supplier_id": i.supplier_id, "supplier": i.supplier.name if i.supplier else None, "is_active": i.is_active,
            "on_hand": round(stock.on_hand(db, i.id), 3)}


@router.get("/ingredients")
def ingredients(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, ALL)
    return [ing_out(db, i) for i in db.scalars(select(Ingredient).where(Ingredient.restaurant_id == m.restaurant_id)
                                                 .order_by(Ingredient.name))]


def _check_supplier(db: Session, rid: str, sid: str | None) -> str | None:
    if sid is None:
        return None
    s = db.get(Supplier, require_guid(sid))
    if s is None or s.restaurant_id != rid:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found.")
    return s.id


def _check_units(body: IngredientIn) -> None:
    if body.unit == "UNIT" and not body.unit_weight_g:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ingredients counted in pieces need a unit weight (g).")


@router.post("/ingredients", status_code=status.HTTP_201_CREATED)
def create_ingredient(rid: str, body: IngredientIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, PURCHASING)
    _check_units(body)
    i = Ingredient(restaurant_id=m.restaurant_id, **body.model_dump(exclude={"supplier_id"}),
                   supplier_id=_check_supplier(db, m.restaurant_id, body.supplier_id))
    db.add(i)
    _commit(db, "ingredient")
    return ing_out(db, i)


@router.put("/ingredients/{iid}")
def update_ingredient(rid: str, iid: str, body: IngredientIn, user: User = Depends(current_user),
                      db: Session = Depends(get_session)):
    m = require_member(db, user, rid, PURCHASING)
    _check_units(body)
    i = db.get(Ingredient, require_guid(iid))
    if i is None or i.restaurant_id != m.restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingredient not found.")
    proposed = IngredientUnit(body.unit, body.unit_weight_g, body.density_g_per_ml)
    refs = db.scalars(select(RecipeItem).where(RecipeItem.ingredient_id == i.id)).all()
    for r in refs:
        try:
            gross_per_portion(r.qty_per_portion, r.recipe_unit, r.yield_pct, proposed)
        except UnitConversionError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"Used by dish '{r.dish.name}': {exc}")
    for k, v in body.model_dump(exclude={"supplier_id"}).items():
        setattr(i, k, v)
    i.supplier_id = _check_supplier(db, m.restaurant_id, body.supplier_id)
    _commit(db, "ingredient")
    return ing_out(db, i)


def sup_out(s: Supplier) -> dict:
    return {"id": s.id, "name": s.name, "email": s.email, "phone": s.phone,
            "lead_time_days": s.lead_time_days, "lead_time_sd": s.lead_time_sd,
            "review_period_days": s.review_period_days}


@router.get("/suppliers")
def suppliers(rid: str, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, MANAGERS)
    return [sup_out(s) for s in db.scalars(select(Supplier).where(Supplier.restaurant_id == m.restaurant_id)
                                            .order_by(Supplier.name))]


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(rid: str, body: SupplierIn, user: User = Depends(current_user), db: Session = Depends(get_session)):
    m = require_member(db, user, rid, PURCHASING)
    s = Supplier(restaurant_id=m.restaurant_id, **body.model_dump())
    db.add(s)
    _commit(db, "supplier")
    return sup_out(s)


@router.put("/suppliers/{sid}")
def update_supplier(rid: str, sid: str, body: SupplierIn, user: User = Depends(current_user),
                    db: Session = Depends(get_session)):
    m = require_member(db, user, rid, PURCHASING)
    s = db.get(Supplier, require_guid(sid))
    if s is None or s.restaurant_id != m.restaurant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found.")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    _commit(db, "supplier")
    return sup_out(s)
