from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import bcrypt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "database" / "04_seed.sql"
BUSINESS_DATE = date(2025, 1, 2)
R1 = "00000000000000000000000000000a01"
R2 = "00000000000000000000000000000a02"

DISH_MAP = {
    "Beef Rendang": "Dana Qovurma",
    "Nasi Lemak": "Shah Plov",
    "Chicken Chop": "Chicken Shashlik",
    "Mushroom Soup": "Mushroom Soup",
    "Spaghetti Carbonara": "Spaghetti Carbonara",
    "Kaya Toast Set": "Baku Breakfast Set",
    "Cendol": "Baku Pakhlava",
    "Teh Tarik": "Azeri Black Tea",
    "Iced Lemon Tea": "Homemade Lemonade",
}


def gid(prefix: str, n: int) -> str:
    return f"{'0' * (32 - len(prefix) - 3)}{prefix}{n:03d}"


USERS = [
    ("owner@kitchencast.test", "Owner123!", "Tural Hasanov", False),
    ("chef@kitchencast.test", "Chef123!", "Samir Aliyev", False),
    ("buyer@kitchencast.test", "Buyer123!", "Gunel Mammadova", False),
    ("cook@kitchencast.test", "Cook123!", "Farid Guliyev", False),
    ("admin@kitchencast.test", "Admin123!", "System Administrator", True),
]
ROLES = ["OWNER", "CHEF", "PURCHASER", "COOK"]
ADMIN_TOTP = "JBSWY3DPEHPK3PXP"

SUPPLIERS = [
    ("meat", "Baku Meat House", "orders@bakumeat.test", "+994502104411", 1, 0.5, 2),
    ("produce", "Absheron Produce", "sales@absheronproduce.test", "+994503112233", 1, 0.3, 1),
    ("dairy", "Caspian Dairy", "orders@caspiandairy.test", "+994554223344", 2, 0.5, 3),
    ("grocery", "Bazar Wholesale", "b2b@bazarwholesale.test", "+994705334455", 3, 1.0, 7),
    ("bakery", "Old City Bakery", "orders@oldcitybakery.test", "+994516445566", 1, 0.2, 1),
]

INGREDIENTS = {
    "beef": ("Beef", "KG", 26.0, 4, "meat", None, None, 5.0, 10.0),
    "chicken": ("Chicken thigh", "KG", 10.5, 3, "meat", None, None, 5.0, 5.0),
    "bacon": ("Smoked beef", "KG", 22.0, 10, "meat", None, None, 2.0, 2.0),
    "eggs": ("Eggs", "UNIT", 0.25, 21, "dairy", 60, None, 30.0, 60.0),
    "sour_cream": ("Sour cream", "L", 5.5, 5, "dairy", None, 1.0, 5.0, 5.0),
    "rice": ("Basmati rice", "KG", 3.2, 365, "grocery", None, None, 10.0, 10.0),
    "spaghetti": ("Spaghetti", "KG", 3.8, 365, "grocery", None, None, 5.0, 5.0),
    "parmesan": ("Parmesan cheese", "KG", 28.0, 30, "dairy", None, None, 2.0, 2.0),
    "cream": ("Heavy cream", "L", 8.0, 7, "dairy", None, 1.01, 6.0, 6.0),
    "mushrooms": ("Mushrooms", "KG", 8.5, 4, "produce", None, None, 3.0, 3.0),
    "onion": ("Onion", "KG", 1.1, 30, "produce", None, None, 10.0, 10.0),
    "garlic": ("Garlic", "KG", 6.0, 60, "produce", None, None, 2.0, 2.0),
    "pom_paste": ("Pomegranate herb paste", "KG", 16.0, 30, "grocery", None, None, 2.0, 2.0),
    "pepper_sauce": ("Black pepper marinade", "L", 12.0, 30, "grocery", None, 1.1, 2.0, 2.0),
    "potatoes": ("Potatoes", "KG", 1.4, 30, "produce", None, None, 10.0, 10.0),
    "cabbage": ("Cabbage", "KG", 1.3, 10, "produce", None, None, 5.0, 5.0),
    "salsa": ("Tomato pepper sauce", "KG", 9.0, 14, "grocery", None, None, 2.0, 2.0),
    "chestnuts": ("Roasted chestnuts", "KG", 18.0, 180, "grocery", None, None, 2.0, 2.0),
    "walnuts": ("Walnuts", "KG", 16.0, 180, "grocery", None, None, 5.0, 5.0),
    "bread": ("Tendir bread", "UNIT", 1.5, 4, "bakery", 500, None, 10.0, 10.0),
    "fig_jam": ("Fig jam", "KG", 12.0, 30, "grocery", None, None, 2.0, 2.0),
    "butter": ("Farm butter", "KG", 18.0, 60, "dairy", None, None, 5.0, 5.0),
    "tea": ("Lankaran black tea", "KG", 28.0, 365, "grocery", None, None, 2.0, 2.0),
    "milk": ("Whole milk", "L", 2.8, 10, "dairy", None, 1.03, 6.0, 6.0),
    "thyme": ("Mountain thyme", "KG", 24.0, 180, "grocery", None, None, 1.0, 1.0),
    "lemons": ("Lemons", "UNIT", 0.25, 21, "produce", 100, None, 20.0, 20.0),
    "syrup": ("Sugar syrup", "L", 3.0, 90, "grocery", None, 1.3, 5.0, 5.0),
    "pastry": ("Pastry dough", "KG", 6.5, 5, "bakery", None, None, 5.0, 5.0),
    "honey": ("Flower honey", "KG", 15.0, 180, "grocery", None, None, 3.0, 3.0),
    "saffron": ("Absheron saffron mix", "KG", 40.0, 365, "grocery", None, None, 0.5, 0.5),
    "broth": ("Vegetable broth", "L", 3.0, 5, "grocery", None, 1.0, 5.0, 5.0),
}

SUB_RECIPES = {
    "Qovurma Sauce": ("d010", [("pom_paste", 40, "G", 1.0), ("onion", 30, "G", 0.85), ("garlic", 5, "G", 0.85)]),
    "Saffron Infusion": ("d011", [("saffron", 5, "G", 1.0), ("butter", 20, "G", 1.0), ("broth", 40, "ML", 1.0)]),
}

DISHES = {
    "Dana Qovurma": ("MAIN", 26.00, 1, [("beef", 180, "G", 0.80), ("sour_cream", 60, "ML", 1), ("rice", 200, "G", 2.5)], [("Qovurma Sauce", 1.0, 1.0)]),
    "Baku Pakhlava": ("DESSERT", 8.50, 0, [("pastry", 80, "G", 1), ("walnuts", 50, "G", 1), ("honey", 40, "G", 1), ("butter", 25, "G", 1)], []),
    "Chicken Shashlik": ("MAIN", 18.00, 0, [("chicken", 250, "G", 0.85), ("pepper_sauce", 60, "ML", 1), ("potatoes", 200, "G", 0.75), ("cabbage", 80, "G", 0.9), ("butter", 15, "G", 1)], []),
    "Homemade Lemonade": ("DRINK", 5.50, 0, [("tea", 5, "G", 1), ("lemons", 0.5, "UNIT", 1), ("syrup", 30, "ML", 1)], []),
    "Baku Breakfast Set": ("MAIN", 14.00, 0, [("bread", 120, "G", 1), ("fig_jam", 30, "G", 1), ("butter", 20, "G", 1), ("eggs", 2, "UNIT", 1)], []),
    "Mushroom Soup": ("SOUP", 9.00, 0, [("mushrooms", 150, "G", 0.90), ("cream", 80, "ML", 1), ("onion", 40, "G", 0.85), ("garlic", 8, "G", 0.85), ("broth", 200, "ML", 1)], []),
    "Shah Plov": ("MAIN", 22.00, 1, [("rice", 200, "G", 2.5), ("chestnuts", 40, "G", 1), ("salsa", 30, "G", 1), ("eggs", 1, "UNIT", 1), ("walnuts", 20, "G", 1)], [("Saffron Infusion", 1.0, 1.0)]),
    "Spaghetti Carbonara": ("MAIN", 19.00, 0, [("spaghetti", 120, "G", 1), ("eggs", 2, "UNIT", 1), ("parmesan", 30, "G", 1), ("bacon", 60, "G", 0.90), ("cream", 50, "ML", 1)], []),
    "Azeri Black Tea": ("DRINK", 4.00, 0, [("tea", 6, "G", 1), ("thyme", 2, "G", 1), ("milk", 30, "ML", 1)], []),
}

STOCK_DAYS = {"beef": (0.8, 30), "mushrooms": (1.2, 20), "sour_cream": (1.0, 40), "cream": (2.0, 44),
              "bread": (0.6, 18), "chicken": (0.5, 60), "pastry": (1.0, 30)}


def gross_base(ing_key: str, qty: float, unit: str, yld: float) -> float:
    _, base, _, _, _, uw, dens, _, _ = INGREDIENTS[ing_key]
    g = {"G": qty, "KG": qty * 1000, "ML": qty * (dens or 1), "L": qty * 1000 * (dens or 1), "UNIT": qty * (uw or 0)}[unit]
    if base == unit:
        out = qty
    elif base == "KG":
        out = g / 1000
    elif base == "L":
        out = (qty / 1000) if unit == "ML" else g / (dens * 1000)
    else:
        out = g / uw
    return out / yld


def q(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    return repr(round(v, 4)) if isinstance(v, float) else str(v)


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "restaurant_sales_data.csv")
    df["menu_item_name"] = df["menu_item_name"].replace(DISH_MAP)
    r9 = df[df["restaurant_id"] == 9]
    daily_portions = (r9.groupby(["menu_item_name", "meal_type"])["quantity_sold"].mean()
                        .groupby(level=0).sum().to_dict())

    lines = []
    add = lines.append

    for i, (email, pwd, name, admin) in enumerate(USERS, 1):
        h = bcrypt.hashpw(pwd.encode(), bcrypt.gensalt(12)).decode()
        add(f"INSERT INTO users (id, email, password_hash, full_name, is_admin, totp_secret) VALUES "
            f"(HEXTORAW('{gid('e', i)}'), {q(email)}, {q(h)}, {q(name)}, {1 if admin else 0}, {q(ADMIN_TOTP) if admin else 'NULL'});")
    add(f"INSERT INTO restaurants (id, name, city, restaurant_type, timezone, currency, vat_rate, plan_tier, location_zone, latitude, longitude, source_ref) VALUES "
        f"(HEXTORAW('{R1}'), 'Caspian Bistro · Fountain Square', 'Baku', 'Casual Dining', 'Asia/Baku', 'AZN', 0.18, 'CHAIN', 'TOURIST', 40.37060, 49.83680, 9);")
    add(f"INSERT INTO restaurants (id, name, city, restaurant_type, timezone, currency, vat_rate, plan_tier, location_zone, latitude, longitude, source_ref) VALUES "
        f"(HEXTORAW('{R2}'), 'Caspian Bistro · Port Baku', 'Baku', 'Fine Dining', 'Asia/Baku', 'AZN', 0.18, 'CHAIN', 'BUSINESS', 40.37690, 49.86060, 6);")
    for i, role in enumerate(ROLES, 1):
        add(f"INSERT INTO memberships (restaurant_id, user_id, role) VALUES (HEXTORAW('{R1}'), HEXTORAW('{gid('e', i)}'), '{role}');")
    add(f"INSERT INTO memberships (restaurant_id, user_id, role) VALUES (HEXTORAW('{R2}'), HEXTORAW('{gid('e', 1)}'), 'OWNER');")
    add(f"INSERT INTO memberships (restaurant_id, user_id, role) VALUES (HEXTORAW('{R2}'), HEXTORAW('{gid('e', 2)}'), 'CHEF');")
    add("")

    sup_id = {}
    for i, (key, name, email, phone, lead, sd, review) in enumerate(SUPPLIERS, 1):
        sup_id[key] = gid("b", i)
        add(f"INSERT INTO suppliers (id, restaurant_id, name, email, phone, lead_time_days, lead_time_sd, review_period_days) VALUES "
            f"(HEXTORAW('{sup_id[key]}'), HEXTORAW('{R1}'), {q(name)}, {q(email)}, {q(phone)}, {lead}, {sd}, {review});")
    add("")

    ing_id = {}
    for i, (key, (name, unit, cost, shelf, sup, uw, dens, pack, moq)) in enumerate(INGREDIENTS.items(), 1):
        ing_id[key] = gid("c", i)
        add(f"INSERT INTO ingredients (id, restaurant_id, supplier_id, name, unit, unit_weight_g, density_g_per_ml, cost_per_unit, shelf_life_days, pack_size, min_order_qty) VALUES "
            f"(HEXTORAW('{ing_id[key]}'), HEXTORAW('{R1}'), HEXTORAW('{sup_id[sup]}'), {q(name)}, '{unit}', {q(uw)}, {q(dens)}, {cost}, {shelf}, {pack}, {moq});")
    add("")

    sub_ids = {}
    for sname, (suffix, sitems) in SUB_RECIPES.items():
        sid = gid("d", int(suffix[1:]))
        sub_ids[sname] = sid
        add(f"INSERT INTO dishes (id, restaurant_id, name, category, menu_price, is_signature) VALUES "
            f"(HEXTORAW('{sid}'), HEXTORAW('{R1}'), {q(sname)}, 'PREP', 0, 0);")
        for ing, qty, unit, yld in sitems:
            add(f"INSERT INTO recipe_items (dish_id, ingredient_id, qty_per_portion, recipe_unit, yield_pct) VALUES "
                f"(HEXTORAW('{sid}'), HEXTORAW('{ing_id[ing]}'), {qty}, '{unit}', {yld});")
    add("")

    need = {k: 0.0 for k in INGREDIENTS}
    for i, (name, (cat, price, sig, items, subs)) in enumerate(DISHES.items(), 1):
        did = gid("d", i)
        add(f"INSERT INTO dishes (id, restaurant_id, name, category, menu_price, is_signature) VALUES "
            f"(HEXTORAW('{did}'), HEXTORAW('{R1}'), {q(name)}, '{cat}', {price}, {sig});")
        for ing, qty, unit, yld in items:
            add(f"INSERT INTO recipe_items (dish_id, ingredient_id, qty_per_portion, recipe_unit, yield_pct) VALUES "
                f"(HEXTORAW('{did}'), HEXTORAW('{ing_id[ing]}'), {qty}, '{unit}', {yld});")
            need[ing] += daily_portions.get(name, 0) * gross_base(ing, qty, unit, yld)
        for sname, sqty, syld in subs:
            add(f"INSERT INTO recipe_items (dish_id, sub_dish_id, qty_per_portion, recipe_unit, yield_pct) VALUES "
                f"(HEXTORAW('{did}'), HEXTORAW('{sub_ids[sname]}'), {sqty}, 'UNIT', {syld});")
            for ing, qty, unit, yld in SUB_RECIPES[sname][1]:
                need[ing] += daily_portions.get(name, 0) * (sqty / syld) * gross_base(ing, qty, unit, yld)
    add("")

    for key, (name, unit, cost, shelf, *_rest) in INGREDIENTS.items():
        d_need = need[key]
        days_on_hand, hours_to_expiry = STOCK_DAYS.get(key, (2.5 if shelf > 20 else 1.5, min(shelf * 24, 24 * 20)))
        if unit == "UNIT":
            total = max(int(round(d_need * days_on_hand)), 1)
            old = int(round(total * 0.4))
            new = total - old
        else:
            total = max(round(d_need * days_on_hand, 3), 1.0)
            old, new = round(total * 0.4, 3), round(total * 0.6, 3)
        recv_old = f"TIMESTAMP '{BUSINESS_DATE - timedelta(days=min(shelf - 1, 3))} 08:00:00 +04:00'"
        exp_old = f"TIMESTAMP '{BUSINESS_DATE} 08:00:00 +04:00' + NUMTODSINTERVAL({hours_to_expiry}, 'HOUR')"
        add(f"INSERT INTO ingredient_batches (ingredient_id, qty_received, qty_remaining, unit_cost, received_at, expires_at) VALUES "
            f"(HEXTORAW('{ing_id[key]}'), {old}, {old}, {cost}, {recv_old}, {exp_old});")
        recv_new = f"TIMESTAMP '{BUSINESS_DATE - timedelta(days=1)} 08:00:00 +04:00'"
        exp_new = f"TIMESTAMP '{BUSINESS_DATE - timedelta(days=1)} 08:00:00 +04:00' + NUMTODSINTERVAL({shelf}, 'DAY')"
        add(f"INSERT INTO ingredient_batches (ingredient_id, qty_received, qty_remaining, unit_cost, received_at, expires_at) VALUES "
            f"(HEXTORAW('{ing_id[key]}'), {new}, {new}, {cost}, {recv_new}, {exp_new});")
        add(f"INSERT INTO stock_movements (ingredient_id, movement_type, quantity, unit_cost, business_date) VALUES "
            f"(HEXTORAW('{ing_id[key]}'), 'RECEIPT', {round(old + new, 3)}, {cost}, DATE '{BUSINESS_DATE - timedelta(days=1)}');")
    add("")

    weather = ["CLOUDY", "RAINY", "SUNNY", "SUNNY", "CLOUDY", "SUNNY", "RAINY"]
    for k in range(14):
        d = BUSINESS_DATE + timedelta(days=k)
        for slot in ("BREAKFAST", "LUNCH", "DINNER"):
            promo = 1 if (d == BUSINESS_DATE + timedelta(days=5) and slot == "LUNCH") else 0
            covers = {"BREAKFAST": 20, "LUNCH": 45, "DINNER": 60}[slot] + (25 if d.weekday() >= 5 and slot == "DINNER" else 0)
            add(f"INSERT INTO daily_planning_inputs (restaurant_id, target_date, meal_slot, weather, special_event, is_promotion, confirmed_covers, is_manual) VALUES "
                f"(HEXTORAW('{R1}'), DATE '{d}', '{slot}', '{weather[k % 7]}', 0, {promo}, {covers}, 0);")
            b2_cov = {"BREAKFAST": 15, "LUNCH": 55, "DINNER": 40}[slot]
            add(f"INSERT INTO daily_planning_inputs (restaurant_id, target_date, meal_slot, weather, special_event, is_promotion, confirmed_covers, is_manual) VALUES "
                f"(HEXTORAW('{R2}'), DATE '{d}', '{slot}', '{weather[k % 7]}', 0, 0, {b2_cov}, 0);")
    add("")

    b2_sup1, b2_sup2 = gid("b", 201), gid("b", 202)
    add(f"INSERT INTO suppliers (id, restaurant_id, name, email, phone, lead_time_days, lead_time_sd, review_period_days) VALUES "
        f"(HEXTORAW('{b2_sup1}'), HEXTORAW('{R2}'), 'Baku Meat House', 'orders@bakumeat.test', '+994502104411', 1, 0.5, 2);")
    add(f"INSERT INTO suppliers (id, restaurant_id, name, email, phone, lead_time_days, lead_time_sd, review_period_days) VALUES "
        f"(HEXTORAW('{b2_sup2}'), HEXTORAW('{R2}'), 'Absheron Produce', 'sales@absheronproduce.test', '+994503112233', 1, 0.3, 1);")
    b2_ings = [
        (gid("c", 201), b2_sup1, "Chicken thigh", "KG", None, None, 10.5, 3, 5.0, 5.0, 18.0, 16),
        (gid("c", 202), b2_sup2, "Mushrooms", "KG", None, None, 8.5, 4, 3.0, 3.0, 12.0, 22),
        (gid("c", 203), b2_sup1, "Spaghetti", "KG", None, None, 3.8, 365, 5.0, 5.0, 25.0, 240),
        (gid("c", 204), b2_sup2, "Heavy cream", "L", None, 1.01, 8.0, 7, 6.0, 6.0, 14.0, 38),
        (gid("c", 205), b2_sup2, "Lemons", "UNIT", 100, None, 0.25, 21, 20.0, 20.0, 120, 180),
    ]
    for iid, sid, nm, unit, uw, dens, cost, shelf, pack, moq, qty_st, exp_h in b2_ings:
        add(f"INSERT INTO ingredients (id, restaurant_id, supplier_id, name, unit, unit_weight_g, density_g_per_ml, cost_per_unit, shelf_life_days, pack_size, min_order_qty) VALUES "
            f"(HEXTORAW('{iid}'), HEXTORAW('{R2}'), HEXTORAW('{sid}'), {q(nm)}, '{unit}', {q(uw)}, {q(dens)}, {cost}, {shelf}, {pack}, {moq});")
        add(f"INSERT INTO ingredient_batches (ingredient_id, qty_received, qty_remaining, unit_cost, received_at, expires_at) VALUES "
            f"(HEXTORAW('{iid}'), {qty_st}, {qty_st}, {cost}, TIMESTAMP '{BUSINESS_DATE - timedelta(days=1)} 08:00:00 +04:00', TIMESTAMP '{BUSINESS_DATE} 08:00:00 +04:00' + NUMTODSINTERVAL({exp_h}, 'HOUR'));")
        add(f"INSERT INTO stock_movements (ingredient_id, movement_type, quantity, unit_cost, business_date) VALUES "
            f"(HEXTORAW('{iid}'), 'RECEIPT', {qty_st}, {cost}, DATE '{BUSINESS_DATE - timedelta(days=1)}');")
    b2_dishes = [
        (gid("d", 201), "Chicken Shashlik", "MAIN", 24.0, 1, [(gid("c", 201), 250, "G", 0.85)]),
        (gid("d", 202), "Mushroom Soup", "SOUP", 12.0, 0, [(gid("c", 202), 150, "G", 0.90), (gid("c", 204), 80, "ML", 1.0)]),
        (gid("d", 203), "Spaghetti Carbonara", "MAIN", 22.0, 0, [(gid("c", 203), 120, "G", 1.0), (gid("c", 204), 60, "ML", 1.0)]),
        (gid("d", 204), "Homemade Lemonade", "DRINK", 7.0, 0, [(gid("c", 205), 1, "UNIT", 1.0)]),
    ]
    for did, nm, cat, pr, sig, rlines in b2_dishes:
        add(f"INSERT INTO dishes (id, restaurant_id, name, category, menu_price, is_signature) VALUES "
            f"(HEXTORAW('{did}'), HEXTORAW('{R2}'), {q(nm)}, '{cat}', {pr}, {sig});")
        for iid, rq, ru, ry in rlines:
            add(f"INSERT INTO recipe_items (dish_id, ingredient_id, qty_per_portion, recipe_unit, yield_pct) VALUES "
                f"(HEXTORAW('{did}'), HEXTORAW('{iid}'), {rq}, '{ru}', {ry});")
    b2_po = gid("f", 201)
    add(f"INSERT INTO purchase_orders (id, restaurant_id, supplier_id, status, order_date, subtotal, vat_amount, total_cost, created_by) VALUES "
        f"(HEXTORAW('{b2_po}'), HEXTORAW('{R2}'), HEXTORAW('{b2_sup1}'), 'DRAFT', DATE '{BUSINESS_DATE}', 262.50, 47.25, 309.75, HEXTORAW('{gid('e', 1)}'));")
    add(f"INSERT INTO po_lines (po_id, ingredient_id, quantity, unit_cost) VALUES "
        f"(HEXTORAW('{b2_po}'), HEXTORAW('{gid('c', 201)}'), 25, 10.50);")
    add("")
    add("COMMIT;")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
