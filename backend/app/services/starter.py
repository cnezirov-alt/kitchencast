from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Batch, Dish, Ingredient, RecipeItem, Restaurant, StockMovement, Supplier
from . import tiers

SUPPLIERS = [
    ("meat", "Baku Meat House", "orders@bakumeat.test", "+994502104411", 1, 0.5, 2),
    ("produce", "Absheron Produce", "sales@absheronproduce.test", "+994503112233", 1, 0.3, 1),
    ("dairy", "Caspian Dairy", "orders@caspiandairy.test", "+994554223344", 2, 0.5, 3),
    ("grocery", "Bazar Wholesale", "b2b@bazarwholesale.test", "+994705334455", 3, 1.0, 7),
    ("bakery", "Old City Bakery", "orders@oldcitybakery.test", "+994516445566", 1, 0.2, 1),
]

INGREDIENTS = {
    "beef": ("Beef", "KG", 26.0, 4, "meat", None, None, 5.0, 10.0, 14.0, 30),
    "chicken": ("Chicken thigh", "KG", 10.5, 3, "meat", None, None, 5.0, 5.0, 16.0, 48),
    "bacon": ("Smoked beef", "KG", 22.0, 10, "meat", None, None, 2.0, 2.0, 8.0, 180),
    "eggs": ("Eggs", "UNIT", 0.25, 21, "dairy", 60, None, 30.0, 60.0, 240.0, 360),
    "sour_cream": ("Sour cream", "L", 5.5, 5, "dairy", None, 1.0, 5.0, 5.0, 10.0, 40),
    "rice": ("Basmati rice", "KG", 3.2, 365, "grocery", None, None, 10.0, 10.0, 35.0, 720),
    "spaghetti": ("Spaghetti", "KG", 3.8, 365, "grocery", None, None, 5.0, 5.0, 20.0, 720),
    "parmesan": ("Parmesan cheese", "KG", 28.0, 30, "dairy", None, None, 2.0, 2.0, 6.0, 480),
    "cream": ("Heavy cream", "L", 8.0, 7, "dairy", None, 1.01, 6.0, 6.0, 12.0, 44),
    "mushrooms": ("Mushrooms", "KG", 8.5, 4, "produce", None, None, 3.0, 3.0, 12.0, 20),
    "onion": ("Onion", "KG", 1.1, 30, "produce", None, None, 10.0, 10.0, 25.0, 480),
    "garlic": ("Garlic", "KG", 6.0, 60, "produce", None, None, 2.0, 2.0, 5.0, 480),
    "pom_paste": ("Pomegranate herb paste", "KG", 16.0, 30, "grocery", None, None, 2.0, 2.0, 6.0, 480),
    "pepper_sauce": ("Black pepper marinade", "L", 12.0, 30, "grocery", None, 1.1, 2.0, 2.0, 8.0, 480),
    "potatoes": ("Potatoes", "KG", 1.4, 30, "produce", None, None, 10.0, 10.0, 30.0, 480),
    "cabbage": ("Cabbage", "KG", 1.3, 10, "produce", None, None, 5.0, 5.0, 15.0, 200),
    "salsa": ("Tomato pepper sauce", "KG", 9.0, 14, "grocery", None, None, 2.0, 2.0, 8.0, 240),
    "chestnuts": ("Roasted chestnuts", "KG", 18.0, 180, "grocery", None, None, 2.0, 2.0, 6.0, 720),
    "walnuts": ("Walnuts", "KG", 16.0, 180, "grocery", None, None, 5.0, 5.0, 10.0, 720),
    "bread": ("Tendir bread", "UNIT", 1.5, 4, "bakery", 500, None, 10.0, 10.0, 20.0, 18),
    "fig_jam": ("Fig jam", "KG", 12.0, 30, "grocery", None, None, 2.0, 2.0, 5.0, 480),
    "butter": ("Farm butter", "KG", 18.0, 60, "dairy", None, None, 5.0, 5.0, 12.0, 480),
    "tea": ("Lankaran black tea", "KG", 28.0, 365, "grocery", None, None, 2.0, 2.0, 4.0, 720),
    "milk": ("Whole milk", "L", 2.8, 10, "dairy", None, 1.03, 6.0, 6.0, 18.0, 180),
    "thyme": ("Mountain thyme", "KG", 24.0, 180, "grocery", None, None, 1.0, 1.0, 2.0, 720),
    "lemons": ("Lemons", "UNIT", 0.25, 21, "produce", 100, None, 20.0, 20.0, 100.0, 360),
    "syrup": ("Sugar syrup", "L", 3.0, 90, "grocery", None, 1.3, 5.0, 5.0, 12.0, 720),
    "pastry": ("Pastry dough", "KG", 6.5, 5, "bakery", None, None, 5.0, 5.0, 10.0, 30),
    "honey": ("Flower honey", "KG", 15.0, 180, "grocery", None, None, 3.0, 3.0, 8.0, 720),
    "saffron": ("Absheron saffron mix", "KG", 40.0, 365, "grocery", None, None, 0.5, 0.5, 1.5, 720),
    "broth": ("Vegetable broth", "L", 3.0, 5, "grocery", None, 1.0, 5.0, 5.0, 20.0, 96),
}

SUB_RECIPES = {
    "Qovurma Sauce": [("pom_paste", 40, "G", 1.0), ("onion", 30, "G", 0.85), ("garlic", 5, "G", 0.85)],
    "Saffron Infusion": [("saffron", 5, "G", 1.0), ("butter", 20, "G", 1.0), ("broth", 40, "ML", 1.0)],
}

DISHES = {
    "Dana Qovurma": ("MAIN", 26.00, True, [("beef", 180, "G", 0.80), ("sour_cream", 60, "ML", 1.0), ("rice", 200, "G", 2.5)], [("Qovurma Sauce", 1.0, 1.0)]),
    "Baku Pakhlava": ("DESSERT", 8.50, False, [("pastry", 80, "G", 1.0), ("walnuts", 50, "G", 1.0), ("honey", 40, "G", 1.0), ("butter", 25, "G", 1.0)], []),
    "Chicken Shashlik": ("MAIN", 18.00, False, [("chicken", 250, "G", 0.85), ("pepper_sauce", 60, "ML", 1.0), ("potatoes", 200, "G", 0.75), ("cabbage", 80, "G", 0.9), ("butter", 15, "G", 1.0)], []),
    "Homemade Lemonade": ("DRINK", 5.50, False, [("tea", 5, "G", 1.0), ("lemons", 0.5, "UNIT", 1.0), ("syrup", 30, "ML", 1.0)], []),
    "Baku Breakfast Set": ("MAIN", 14.00, False, [("bread", 120, "G", 1.0), ("fig_jam", 30, "G", 1.0), ("butter", 20, "G", 1.0), ("eggs", 2, "UNIT", 1.0)], []),
    "Mushroom Soup": ("SOUP", 9.00, False, [("mushrooms", 150, "G", 0.90), ("cream", 80, "ML", 1.0), ("onion", 40, "G", 0.85), ("garlic", 8, "G", 0.85), ("broth", 200, "ML", 1.0)], []),
    "Shah Plov": ("MAIN", 22.00, True, [("rice", 200, "G", 2.5), ("chestnuts", 40, "G", 1.0), ("salsa", 30, "G", 1.0), ("eggs", 1, "UNIT", 1.0), ("walnuts", 20, "G", 1.0)], [("Saffron Infusion", 1.0, 1.0)]),
    "Spaghetti Carbonara": ("MAIN", 19.00, False, [("spaghetti", 120, "G", 1.0), ("eggs", 2, "UNIT", 1.0), ("parmesan", 30, "G", 1.0), ("bacon", 60, "G", 0.90), ("cream", 50, "ML", 1.0)], []),
    "Azeri Black Tea": ("DRINK", 4.00, False, [("tea", 6, "G", 1.0), ("thyme", 2, "G", 1.0), ("milk", 30, "ML", 1.0)], []),
}


def ensure_starter_catalog(db: Session, restaurant: Restaurant, csv_dishes: dict[str, float | None]) -> None:
    existing_sups = {s.name.lower(): s for s in db.scalars(select(Supplier).where(Supplier.restaurant_id == restaurant.id))}
    sup_by_key: dict[str, Supplier] = {}
    for key, name, email, phone, lead, sd, rev in SUPPLIERS:
        s = existing_sups.get(name.lower())
        if s is None:
            s = Supplier(restaurant_id=restaurant.id, name=name, email=email, phone=phone,
                         lead_time_days=lead, lead_time_sd=sd, review_period_days=rev)
            db.add(s)
            existing_sups[name.lower()] = s
        sup_by_key[key] = s
    db.flush()

    bday = get_settings().business_date
    tz_baku = timezone(timedelta(hours=4))
    base_dt = datetime(bday.year, bday.month, bday.day, 8, 0, tzinfo=tz_baku)
    existing_ings = {i.name.lower(): i for i in db.scalars(select(Ingredient).where(Ingredient.restaurant_id == restaurant.id))}
    ing_by_key: dict[str, Ingredient] = {}
    for key, (name, unit, cost, shelf, skey, uw, dens, pack, moq, st_qty, exp_h) in INGREDIENTS.items():
        ing = existing_ings.get(name.lower())
        if ing is None:
            ing = Ingredient(restaurant_id=restaurant.id, supplier_id=sup_by_key[skey].id, name=name, unit=unit,
                             unit_weight_g=uw, density_g_per_ml=dens, cost_per_unit=cost, shelf_life_days=shelf,
                             pack_size=pack, min_order_qty=moq)
            db.add(ing)
            db.flush()
            existing_ings[name.lower()] = ing
            if unit == "UNIT":
                old_q = max(1, int(round(st_qty * 0.4)))
                new_q = max(1, int(round(st_qty)) - old_q)
            else:
                old_q = round(st_qty * 0.4, 3)
                new_q = round(st_qty * 0.6, 3)
            recv_old = base_dt - timedelta(days=min(shelf - 1, 3))
            exp_old = base_dt + timedelta(hours=exp_h)
            recv_new = base_dt - timedelta(days=1)
            exp_new = recv_new + timedelta(days=shelf)
            db.add(Batch(ingredient_id=ing.id, qty_received=old_q, qty_remaining=old_q,
                         unit_cost=cost, received_at=recv_old, expires_at=exp_old))
            db.add(Batch(ingredient_id=ing.id, qty_received=new_q, qty_remaining=new_q,
                         unit_cost=cost, received_at=recv_new, expires_at=exp_new))
            db.add(StockMovement(ingredient_id=ing.id, movement_type="RECEIPT",
                                 quantity=round(old_q + new_q, 3), unit_cost=cost,
                                 business_date=bday - timedelta(days=1)))
        ing_by_key[key] = ing
    db.flush()

    sp = tiers.spec_for(restaurant.plan_tier)
    allow_sub = bool(sp["sub_recipes"])
    max_dishes = int(sp["max_dishes"])
    sub_by_name: dict[str, Dish] = {}
    if allow_sub:
        for sname, sitems in SUB_RECIPES.items():
            sd = Dish(restaurant_id=restaurant.id, name=sname, category="PREP", menu_price=0.0, is_signature=False)
            db.add(sd)
            db.flush()
            for ikey, rq, ru, ry in sitems:
                db.add(RecipeItem(dish_id=sd.id, ingredient_id=ing_by_key[ikey].id,
                                  qty_per_portion=rq, recipe_unit=ru, yield_pct=ry))
            sub_by_name[sname] = sd
        db.flush()

    created_names: set[str] = set()
    for name, (cat, price, sig, rlines, slines) in DISHES.items():
        if len(created_names) >= max_dishes:
            break
        d = Dish(restaurant_id=restaurant.id, name=name, category=cat, menu_price=price, is_signature=sig)
        db.add(d)
        db.flush()
        used_ings: set[str] = set()
        for ikey, rq, ru, ry in rlines:
            iid = ing_by_key[ikey].id
            used_ings.add(iid)
            db.add(RecipeItem(dish_id=d.id, ingredient_id=iid, qty_per_portion=rq, recipe_unit=ru, yield_pct=ry))
        for sname, sq, sy in slines:
            if allow_sub:
                db.add(RecipeItem(dish_id=d.id, sub_dish_id=sub_by_name[sname].id,
                                  qty_per_portion=sq, recipe_unit="UNIT", yield_pct=sy))
            else:
                for ikey, rq, ru, ry in SUB_RECIPES[sname]:
                    iid = ing_by_key[ikey].id
                    if iid not in used_ings:
                        used_ings.add(iid)
                        db.add(RecipeItem(dish_id=d.id, ingredient_id=iid,
                                          qty_per_portion=rq, recipe_unit=ru, yield_pct=ry))
        created_names.add(name.lower())

    fallback_ing = ing_by_key["beef"]
    for raw_name, raw_price in csv_dishes.items():
        clean = raw_name.strip()
        if not clean or clean.lower() in created_names:
            continue
        if len(created_names) >= max_dishes:
            break
        d = Dish(restaurant_id=restaurant.id, name=clean[:120], category="MAIN",
                 menu_price=raw_price if raw_price is not None and raw_price >= 0 else 12.0,
                 is_signature=False)
        db.add(d)
        db.flush()
        db.add(RecipeItem(dish_id=d.id, ingredient_id=fallback_ing.id,
                          qty_per_portion=150, recipe_unit="G", yield_pct=0.9))
        created_names.add(clean.lower())
    db.flush()
