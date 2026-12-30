import uuid

from fastapi.testclient import TestClient

from app.main import app
from conftest import DISH, ING, R, R2

B = f"/api/restaurants/{R}"


def test_sign_out_revokes_the_token(owner):
    cookie = owner.cookies.get("kc_session")
    assert owner.post("/api/auth/logout").status_code == 204
    stolen = TestClient(app)
    stolen.cookies.set("kc_session", cookie)
    assert stolen.get("/api/auth/me").status_code == 401


def test_admin_needs_totp():
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": "admin@kitchencast.test", "password": "Admin123!"})
    assert r.status_code == 401 and r.json()["detail"] == "totp_required"


def test_roles(cook, buyer, chef):
    assert cook.get(f"{B}/plan").status_code == 200
    assert cook.post(f"{B}/orders/drafts").status_code == 403
    assert cook.get(f"{B}/accuracy").status_code == 403
    assert buyer.put(f"{B}/dishes/{DISH['Shah Plov']}/recipe", json=[]).status_code == 403
    assert chef.post(f"{B}/stock/count", json={"ingredient_id": ING["Beef"], "counted": 1}).status_code == 403
    other = "f" * 32
    assert chef.get(f"/api/restaurants/{other}/plan").status_code == 404


def test_last_owner_is_protected(owner):
    members = owner.get(f"{B}/members").json()
    me = next(m for m in members if m["role"] == "OWNER")
    r = owner.put(f"{B}/members/{me['id']}", json={"role": "CHEF"})
    assert r.status_code == 409
    assert owner.delete(f"{B}/members/{me['id']}").status_code == 409


def test_recipe_unit_conversion_subrecipes_and_cycle_guard(chef):
    dishes = {d["name"]: d for d in chef.get(f"{B}/dishes").json()}
    beef_line = next(x for x in dishes["Dana Qovurma"]["recipe"] if x["ingredient"] == "Beef")
    assert beef_line["gross_per_portion"] == 0.225
    sub_line = next(x for x in dishes["Dana Qovurma"]["recipe"] if x["kind"] == "sub_dish")
    assert sub_line["ingredient"] == "Qovurma Sauce"
    bad = [{"ingredient_id": ING["Eggs"], "qty_per_portion": 100, "recipe_unit": "ML", "yield_pct": 1}]
    r = chef.put(f"{B}/dishes/{DISH['Shah Plov']}/recipe", json=bad)
    assert r.status_code == 422 and "density" in r.json()["detail"]
    assert chef.put(f"{B}/dishes/{DISH['Shah Plov']}/recipe",
                    json=[{"ingredient_id": ING["Eggs"], "qty_per_portion": 1, "recipe_unit": "UNIT", "yield_pct": 4}]
                    ).status_code == 422
    cyc = chef.put(f"{B}/dishes/{DISH['Qovurma Sauce']}/recipe",
                   json=[{"sub_dish_id": DISH["Qovurma Sauce"], "qty_per_portion": 1, "recipe_unit": "UNIT", "yield_pct": 1}])
    assert cyc.status_code == 422


def test_plan_is_ordered_and_stored_and_override(chef):
    first = chef.get(f"{B}/plan").json()
    assert first["slots"]
    items = [i for s in first["slots"] for i in s["items"]]
    assert all(0 <= i["min"] <= i["target"] <= i["max"] for i in items)
    second = chef.get(f"{B}/plan").json()
    assert second["stored"]
    it = items[0]
    bad = chef.put(f"{B}/forecasts/{it['forecast_id']}/override", json={"min": 50, "target": 10, "max": 60})
    assert bad.status_code == 422
    ok = chef.put(f"{B}/forecasts/{it['forecast_id']}/override", json={"min": 5, "target": 10, "max": 20})
    assert ok.json()["effective"] == [5, 10, 20]


def test_confirmed_covers_elasticity(chef):
    day = "2025-01-05"
    chef.put(f"{B}/inputs", json={
        "target_date": day, "meal_slot": "DINNER", "weather": "SUNNY",
        "special_event": False, "is_promotion": False, "confirmed_covers": 20,
    })
    low_plan = chef.get(f"{B}/plan", params={"day": day}).json()
    low_dinner = next(s for s in low_plan["slots"] if s["slot"] == "DINNER")
    low_target = next(i["target"] for i in low_dinner["items"] if i["dish"] == "Dana Qovurma")

    chef.put(f"{B}/inputs", json={
        "target_date": day, "meal_slot": "DINNER", "weather": "SUNNY",
        "special_event": False, "is_promotion": False, "confirmed_covers": 180,
    })
    high_plan = chef.get(f"{B}/plan", params={"day": day}).json()
    high_dinner = next(s for s in high_plan["slots"] if s["slot"] == "DINNER")
    high_target = next(i["target"] for i in high_dinner["items"] if i["dish"] == "Dana Qovurma")
    assert high_target > low_target


def test_auto_calendar_open_meteo_sync_and_manual_preservation(chef):
    rows = chef.get(f"{B}/inputs").json()
    assert len(rows) == 42
    jan2_dinner = next(r for r in rows if r["target_date"] == "2025-01-02" and r["meal_slot"] == "DINNER")
    assert jan2_dinner["auto_reason"] == "NEW_YEAR" and jan2_dinner["special_event"] is True
    assert jan2_dinner["temp_max_c"] is not None and jan2_dinner["event_label_az"]
    jan15_lunch = next(r for r in rows if r["target_date"] == "2025-01-15" and r["meal_slot"] == "LUNCH")
    assert jan15_lunch["auto_reason"] == "PAYDAY" and jan15_lunch["special_event"] is True

    chef.put(f"{B}/inputs", json={
        "target_date": "2025-01-08", "meal_slot": "LUNCH", "weather": "RAINY",
        "special_event": True, "is_promotion": False, "confirmed_covers": 55,
    })
    sync_keep = chef.post(f"{B}/inputs/sync").json()
    assert sync_keep["synced_days"] == 14 and sync_keep["weather_source"] in ("open-meteo", "seasonal-fallback")
    rows2 = chef.get(f"{B}/inputs").json()
    jan8 = next(r for r in rows2 if r["target_date"] == "2025-01-08" and r["meal_slot"] == "LUNCH")
    assert jan8["is_manual"] is True and jan8["weather"] == "RAINY" and jan8["special_event"] is True

    chef.post(f"{B}/inputs/sync", params={"overwrite_manual": True})
    rows3 = chef.get(f"{B}/inputs").json()
    jan8_reset = next(r for r in rows3 if r["target_date"] == "2025-01-08" and r["meal_slot"] == "LUNCH")
    assert jan8_reset["is_manual"] is False and jan8_reset["special_event"] is False


def test_location_zone_shifts_weekend_vs_weekday_demand(owner):
    rest = owner.get(B).json()
    assert rest["location_zone"] == "TOURIST" and rest["latitude"] is not None

    sat_tour = next(s for s in owner.get(f"{B}/plan", params={"day": "2025-01-04"}).json()["slots"] if s["slot"] == "LUNCH")
    sat_tour_t = next(i["target"] for i in sat_tour["items"] if i["dish"] == "Dana Qovurma")
    tue_tour = next(s for s in owner.get(f"{B}/plan", params={"day": "2025-01-07"}).json()["slots"] if s["slot"] == "LUNCH")
    tue_tour_t = next(i["target"] for i in tue_tour["items"] if i["dish"] == "Dana Qovurma")

    upd = owner.put(B, json={
        "name": rest["name"], "city": rest["city"], "restaurant_type": rest["restaurant_type"],
        "currency": rest["currency"], "vat_rate": rest["vat_rate"], "plan_tier": rest["plan_tier"],
        "location_zone": "BUSINESS", "latitude": rest["latitude"], "longitude": rest["longitude"],
    })
    assert upd.status_code == 200 and upd.json()["location_zone"] == "BUSINESS"

    sat_bus = next(s for s in owner.get(f"{B}/plan", params={"day": "2025-01-04"}).json()["slots"] if s["slot"] == "LUNCH")
    sat_bus_t = next(i["target"] for i in sat_bus["items"] if i["dish"] == "Dana Qovurma")
    tue_bus = next(s for s in owner.get(f"{B}/plan", params={"day": "2025-01-07"}).json()["slots"] if s["slot"] == "LUNCH")
    tue_bus_t = next(i["target"] for i in tue_bus["items"] if i["dish"] == "Dana Qovurma")

    assert sat_bus_t < sat_tour_t
    assert tue_bus_t > tue_tour_t

    owner.put(B, json={
        "name": rest["name"], "city": rest["city"], "restaurant_type": rest["restaurant_type"],
        "currency": rest["currency"], "vat_rate": rest["vat_rate"], "plan_tier": rest["plan_tier"],
        "location_zone": "TOURIST", "latitude": rest["latitude"], "longitude": rest["longitude"],
    })


def test_accuracy_and_retrain_gate(chef):
    acc = chef.get(f"{B}/accuracy").json()
    assert acc["overall"]["rows"] > 0 and acc["models"][0]["status"] == "ACTIVE"
    assert acc["channels"]
    out = chef.post(f"{B}/models/retrain").json()
    assert out["version"].startswith("v") and isinstance(out["activated"], bool)
    acc = chef.get(f"{B}/accuracy").json()
    assert sum(1 for m in acc["models"] if m["active"]) == 1


def test_import_reports_bad_rows_and_iiko_channels(chef):
    csv = ("date,menu_item_name,meal_type,quantity_sold,weather_condition\n"
           "1/2/2025,Shah Plov,Breakfast,120,Sunny\n"
           "1/2/2025,Pizza,Lunch,10,Sunny\n"
           "13/45/2025,Baku Pakhlava,Lunch,10,Sunny\n"
           "1/2/2025,Baku Pakhlava,Lunch,-3,Sunny\n")
    r = chef.post(f"{B}/sales/import", files={"file": ("s.csv", csv, "text/csv")}).json()
    assert r["imported"] == 1 and r["rejected_count"] == 3
    reasons = " ".join(x["reason"] for x in r["rejected"])
    assert "unknown dish" in reasons and "negative" in reasons
    r = chef.post(f"{B}/sales/import", files={"file": ("s.csv", "a,b\n1,2\n", "text/csv")})
    assert r.status_code == 422

    iiko = ("OpenDate,DishName,Session,DishAmountInt,OrderType\n"
            "2025-01-02,Mushroom Soup,Lunch,14,Wolt\n"
            "2025-01-02,Mushroom Soup,Dinner,9,Bolt Food\n")
    rep = chef.post(f"{B}/sales/import", files={"file": ("iiko.csv", iiko, "text/csv")}).json()
    assert rep["imported"] >= 2 and rep["rejected_count"] == 0
    chans = {c["channel"] for c in chef.get(f"{B}/accuracy").json()["channels"]}
    assert {"WOLT", "BOLT_FOOD"} <= chans


def test_end_of_day_deducts_usage_subrecipes_and_shortfall(chef, buyer):
    before = {s["name"]: s["on_hand"] for s in buyer.get(f"{B}/stock").json()}
    csv = "date,menu_item_name,meal_type,quantity_sold\n1/2/2025,Dana Qovurma,Dinner,1000\n"
    chef.post(f"{B}/sales/import", files={"file": ("e.csv", csv, "text/csv")})
    out = chef.post(f"{B}/eod", json={"day": "2025-01-02"}).json()
    after = {s["name"]: s["on_hand"] for s in buyer.get(f"{B}/stock").json()}
    assert after["Beef"] == 0
    assert any(x["ingredient"] == "Beef" for x in out["shortfalls"])
    assert after["Basmati rice"] < before["Basmati rice"]
    assert after["Pomegranate herb paste"] < before["Pomegranate herb paste"]


def test_order_lifecycle_packs_vat_partial_receive_and_eqaime(owner, buyer, cook):
    sug = {s["ingredient"]: s for s in buyer.get(f"{B}/orders/suggestions").json()}
    beef = sug["Beef"]
    assert beef["order_qty"] >= beef["min_order_qty"] and beef["safety_stock"] > 0
    assert round(beef["order_qty"] % beef["pack_size"], 3) == 0
    drafts = buyer.post(f"{B}/orders/drafts").json()
    po = next(p for p in drafts if any(line["ingredient"] == "Beef" for line in p["lines"]))
    assert po["vat_amount"] == round(po["subtotal"] * 0.18, 2)
    assert po["total_cost"] == round(po["subtotal"] + po["vat_amount"], 2)
    assert po["supplier_phone"]
    assert buyer.post(f"{B}/orders/{po['id']}/approve").status_code == 403
    assert owner.post(f"{B}/orders/{po['id']}/approve").json()["status"] == "APPROVED"
    line = po["lines"][0]
    assert buyer.put(f"{B}/orders/{po['id']}/lines/{line['id']}", json={"quantity": 1}).status_code == 409
    on_order = {s["ingredient"]: s["on_order"] for s in buyer.get(f"{B}/orders/suggestions").json()}
    assert on_order["Beef"] > 0
    assert buyer.post(f"{B}/orders/{po['id']}/send").json()["status"] == "SENT"

    beef_line = next(l for l in po["lines"] if l["ingredient"] == "Beef")
    half = round(beef_line["quantity"] / 2, 3)
    partial = buyer.post(f"{B}/orders/{po['id']}/receive", json={
        "quantities": {beef_line["id"]: half},
        "invoice_ref": "EQ-2025-PART1",
    }).json()
    assert partial["status"] == "SENT" and partial["partially_received"] is True
    assert partial["invoice_ref"] == "EQ-2025-PART1"

    rem_qtys = {l["id"]: round(l["quantity"] - l["qty_received"], 3) for l in partial["lines"]}
    got = buyer.post(f"{B}/orders/{po['id']}/receive", json={
        "quantities": rem_qtys,
        "unit_costs": {beef_line["id"]: 27.5},
        "invoice_ref": "EQ-2025-0099",
    }).json()
    assert got["status"] == "RECEIVED" and got["invoice_ref"] == "EQ-2025-0099"
    after = {s["ingredient"]: s for s in buyer.get(f"{B}/orders/suggestions").json()}
    assert after["Beef"]["on_order"] == 0
    assert after["Beef"]["on_hand"] > 0
    ings = {i["name"]: i for i in buyer.get(f"{B}/ingredients").json()}
    assert ings["Beef"]["cost_per_unit"] == 27.5
    pdf = buyer.get(f"{B}/orders/{po['id']}/export.pdf")
    xlsx = buyer.get(f"{B}/orders/{po['id']}/export.xlsx")
    assert pdf.content[:4] == b"%PDF" and xlsx.content[:2] == b"PK"


def test_physical_count(buyer):
    r = buyer.post(f"{B}/stock/count", json={"ingredient_id": ING["Mushrooms"], "counted": 2.5}).json()
    assert r["on_hand"] == 2.5
    moves = buyer.get(f"{B}/stock/movements", params={"ingredient_id": ING["Mushrooms"]}).json()
    assert any(m["type"] == "COUNT_ADJUST" for m in moves)


def test_waste_six_reasons_idempotent_fifo_and_reversible(cook, chef, buyer):
    event = uuid.uuid4().hex
    body = {"client_event_id": event, "ingredient_id": ING["Bread"], "quantity": 1, "reason": "EXPIRED"}
    first = cook.post(f"{B}/waste", json=body)
    again = cook.post(f"{B}/waste", json=body)
    assert first.status_code == 201 and again.status_code == 200 and again.json()["duplicate"]
    assert first.json()["id"] == again.json()["id"] and first.json()["value"] == 1.5
    dish = cook.post(f"{B}/waste", json={"client_event_id": uuid.uuid4().hex, "dish_id": DISH["Mushroom Soup"],
                                         "quantity": 2, "reason": "OVER_PREPPED"})
    assert dish.status_code == 201 and dish.json()["value"] > 0
    staff = cook.post(f"{B}/waste", json={"client_event_id": uuid.uuid4().hex, "dish_id": DISH["Mushroom Soup"],
                                          "quantity": 1, "reason": "STAFF_MEAL"})
    assert staff.status_code == 201
    ret = cook.post(f"{B}/waste", json={"client_event_id": uuid.uuid4().hex, "dish_id": DISH["Mushroom Soup"],
                                        "quantity": 1, "reason": "CUSTOMER_RETURN"})
    assert ret.status_code == 201
    both = cook.post(f"{B}/waste", json={"client_event_id": uuid.uuid4().hex, "dish_id": DISH["Mushroom Soup"],
                                         "ingredient_id": ING["Bread"], "quantity": 1, "reason": "ERROR"})
    assert both.status_code == 422
    assert cook.post(f"{B}/waste/{first.json()['id']}/reverse").status_code == 403
    stock_before = {s["name"]: s["on_hand"] for s in buyer.get(f"{B}/stock").json()}["Tendir bread"]
    rev = chef.post(f"{B}/waste/{first.json()['id']}/reverse")
    assert rev.status_code == 201 and rev.json()["type"] == "REVERSAL"
    assert chef.post(f"{B}/waste/{first.json()['id']}/reverse").status_code == 409
    stock_after = {s["name"]: s["on_hand"] for s in buyer.get(f"{B}/stock").json()}["Tendir bread"]
    assert stock_after == stock_before + 1
    rep = chef.get(f"{B}/waste/report").json()
    assert rep["by_reason"].get("EXPIRED", 0) == 0
    assert rep["by_reason"].get("STAFF_MEAL", 0) > 0
    assert chef.get(f"{B}/waste/export.csv").status_code == 200


def test_cold_start_and_starter_tier_enforcement(owner):
    new_r = owner.post("/api/restaurants", json={
        "name": "Icherisheher Tea House", "city": "Baku", "restaurant_type": "Tea House",
        "currency": "AZN", "plan_tier": "STARTER",
    })
    assert new_r.status_code == 201
    nr = new_r.json()
    assert nr["tier_info"]["price_azn"] == 99 and nr["tier_info"]["max_dishes"] == 40
    rid = nr["id"]
    prep_block = owner.post(f"/api/restaurants/{rid}/dishes", json={
        "name": "Base Syrup", "category": "PREP", "menu_price": 0,
    })
    assert prep_block.status_code == 403
    ing = owner.post(f"/api/restaurants/{rid}/ingredients", json={
        "name": "Green Tea", "unit": "KG", "cost_per_unit": 20.0, "shelf_life_days": 90,
    }).json()
    dish = owner.post(f"/api/restaurants/{rid}/dishes", json={
        "name": "Signature Plov", "category": "MAIN", "menu_price": 18.0,
    }).json()
    owner.put(f"/api/restaurants/{rid}/dishes/{dish['id']}/recipe", json=[{
        "ingredient_id": ing["id"], "qty_per_portion": 100, "recipe_unit": "G", "yield_pct": 1.0,
    }])
    p = owner.get(f"/api/restaurants/{rid}/plan").json()
    items = [i for s in p["slots"] for i in s["items"]]
    assert items and all(i["cold_start"] is True for i in items)


def test_empty_restaurant_csv_import_bootstraps_menu_and_forecasts(owner):
    nr = owner.post("/api/restaurants", json={
        "name": "Fresh Pilot Bistro", "city": "Baku", "restaurant_type": "Casual Dining",
        "currency": "AZN", "plan_tier": "PRO", "location_zone": "MALL",
    }).json()
    rid = nr["id"]
    csv_lines = ["date,menu_item_name,meal_type,quantity_sold,channel,actual_selling_price,weather_condition"]
    for day in range(18, 32):
        csv_lines.append(f"2024-12-{day:02d},Dana Qovurma,Dinner,22,Zal,26.00,Sunny")
        csv_lines.append(f"2024-12-{day:02d},Dana Qovurma,Dinner,6,Wolt,26.00,Sunny")
        csv_lines.append(f"2024-12-{day:02d},Mushroom Soup,Lunch,15,Bolt Food,9.00,Cloudy")
    rep = owner.post(
        f"/api/restaurants/{rid}/sales/import",
        files={"file": ("sample.csv", "\n".join(csv_lines), "text/csv")},
    ).json()
    assert rep["imported"] == 42 and rep["rejected_count"] == 0
    dishes = owner.get(f"/api/restaurants/{rid}/dishes").json()
    assert any(d["name"] == "Dana Qovurma" for d in dishes)
    assert any(d["category"] == "PREP" for d in dishes)
    plan = owner.get(f"/api/restaurants/{rid}/plan").json()
    assert plan["slots"] and plan["alerts"]
    acc = owner.get(f"/api/restaurants/{rid}/accuracy").json()
    assert acc["overall"]["rows"] > 0
    assert {"DINE_IN", "WOLT", "BOLT_FOOD"} <= {c["channel"] for c in acc["channels"]}
    sug = owner.get(f"/api/restaurants/{rid}/orders/suggestions").json()
    assert sug


def test_chain_hq_dashboard_and_cross_branch_approval(owner):
    hq = owner.get("/api/restaurants/hq").json()
    assert hq["branch_count"] >= 2
    pb_po = next(p for p in hq["pending_orders"] if p["restaurant_id"] == R2)
    assert pb_po["can_approve"] is True
    app_res = owner.post(f"/api/restaurants/{R2}/orders/{pb_po['id']}/approve")
    assert app_res.status_code == 200 and app_res.json()["status"] == "APPROVED"
    hq2 = owner.get("/api/restaurants/hq").json()
    assert all(p["id"] != pb_po["id"] for p in hq2["pending_orders"])


def test_admin_health_and_audit(admin, chef):
    h = admin.get("/api/admin/health").json()
    assert h["tables"]["DISHES"] >= 15 and h["active_models"] and h["purge_job"]["state"] == "SCHEDULED"
    audit = admin.get("/api/admin/audit", params={"limit": 500}).json()
    actions = {a["action"] for a in audit}
    assert {"LOGIN", "MODEL_ACTIVE"} <= actions
    chef_rows = [a for a in audit if a["user"] == "chef@kitchencast.test"]
    assert chef_rows, "trigger audit rows carry the actor from KC_CTX"
    assert chef.get("/api/admin/health").status_code == 403


def test_soft_delete_keeps_history(admin, owner):
    users = {u["email"]: u for u in admin.get("/api/admin/users").json()}
    cook = users["cook@kitchencast.test"]
    assert admin.delete(f"/api/admin/users/{cook['id']}").status_code == 204
    owner_row = users["owner@kitchencast.test"]
    assert admin.delete(f"/api/admin/users/{owner_row['id']}").status_code == 409


def test_regression_fixes(admin, owner, chef, buyer):
    alerts = chef.get(f"{B}/alerts").json()
    levels = {a["level"] for a in alerts}
    assert "RED" in levels and "AMBER" in levels

    ings = {x["name"]: x for x in chef.get(f"{B}/ingredients").json()}
    eggs = ings["Eggs"]
    assert float(eggs["on_hand"]).is_integer()

    bad = buyer.put(f"{B}/ingredients/{eggs['id']}", json={
        "name": eggs["name"], "unit": "KG", "unit_weight_g": None,
        "density_g_per_ml": None, "cost_per_unit": eggs["cost_per_unit"],
        "shelf_life_days": eggs["shelf_life_days"], "supplier_id": eggs["supplier_id"], "is_active": True,
    })
    assert bad.status_code == 422

    assert admin.post("/api/auth/change-password", json={
        "current_password": "Admin123!", "new_password": "Admin123!New"
    }).status_code == 204
    assert admin.get("/api/admin/health").status_code == 200
    assert admin.post("/api/auth/change-password", json={
        "current_password": "Admin123!New", "new_password": "Admin123!"
    }).status_code == 204

    sup = owner.post(f"{B}/suppliers", json={
        "name": "Bakı Tərəvəz & Ət MMC", "email": "orders@example.com", "phone": "+994507778899",
        "lead_time_days": 2, "lead_time_sd": 0.5, "review_period_days": 2
    }).json()
    ing = owner.post(f"{B}/ingredients", json={
        "name": "Şərq ədviyyatı", "unit": "KG", "cost_per_unit": 10.0,
        "shelf_life_days": 5, "pack_size": 2.0, "min_order_qty": 4.0, "supplier_id": sup["id"]
    }).json()
    dish = owner.post(f"{B}/dishes", json={
        "name": "Şah Plov Test", "category": "MAIN", "menu_price": 25.0
    }).json()
    owner.put(f"{B}/dishes/{dish['id']}/recipe", json=[{
        "ingredient_id": ing["id"], "qty_per_portion": 500, "recipe_unit": "G", "yield_pct": 1.0
    }])
    from app.db import engine
    from sqlalchemy import text
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO sales_records (dish_id, sale_date, meal_slot, quantity, usage_posted) "
            "VALUES (:d, DATE '2025-01-01', 'DINNER', 10, 1)"
        ), {"d": bytes.fromhex(dish["id"])})
    drafts = buyer.post(f"{B}/orders/drafts").json()
    az_po = next(p for p in drafts if p["supplier"] == "Bakı Tərəvəz & Ət MMC")
    pdf = buyer.get(f"{B}/orders/{az_po['id']}/export.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and b"NotoSans" in pdf.content
    with engine.begin() as conn:
        conn.exec_driver_sql("BEGIN purge_archived_data; END;")
