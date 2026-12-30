CREATE OR REPLACE PACKAGE ctx_pkg AS
    PROCEDURE set_actor(p_user_id IN VARCHAR2, p_email IN VARCHAR2,
                        p_restaurant_id IN VARCHAR2, p_business_date IN VARCHAR2);
    PROCEDURE set_purge(p_on IN BOOLEAN);
    PROCEDURE clear;
END ctx_pkg;
/

CREATE OR REPLACE PACKAGE BODY ctx_pkg AS
    PROCEDURE set_actor(p_user_id IN VARCHAR2, p_email IN VARCHAR2,
                        p_restaurant_id IN VARCHAR2, p_business_date IN VARCHAR2) IS
    BEGIN
        DBMS_SESSION.SET_CONTEXT('KC_CTX', 'USER_ID', p_user_id);
        DBMS_SESSION.SET_CONTEXT('KC_CTX', 'EMAIL', p_email);
        DBMS_SESSION.SET_CONTEXT('KC_CTX', 'RESTAURANT_ID', p_restaurant_id);
        DBMS_SESSION.SET_CONTEXT('KC_CTX', 'BUSINESS_DATE', p_business_date);
    END;

    PROCEDURE set_purge(p_on IN BOOLEAN) IS
    BEGIN
        DBMS_SESSION.SET_CONTEXT('KC_CTX', 'PURGE', CASE WHEN p_on THEN 'Y' ELSE 'N' END);
    END;

    PROCEDURE clear IS
    BEGIN
        DBMS_SESSION.CLEAR_ALL_CONTEXT('KC_CTX');
    END;
END ctx_pkg;
/

CREATE OR REPLACE CONTEXT kc_ctx USING ctx_pkg;

CREATE OR REPLACE PROCEDURE write_audit(p_restaurant_id IN RAW, p_action IN VARCHAR2, p_entity IN VARCHAR2,
                                        p_entity_id IN RAW, p_details IN VARCHAR2 DEFAULT NULL) IS
BEGIN
    INSERT INTO audit_log (restaurant_id, actor_email, action, entity, entity_id, details)
    VALUES (NVL(p_restaurant_id, HEXTORAW(SYS_CONTEXT('KC_CTX', 'RESTAURANT_ID'))),
            NVL(SYS_CONTEXT('KC_CTX', 'EMAIL'), 'system'),
            p_action, p_entity, p_entity_id, p_details);
END;
/

CREATE OR REPLACE TRIGGER trg_waste_append_only
BEFORE UPDATE OR DELETE ON waste_logs
FOR EACH ROW
BEGIN
    IF NVL(SYS_CONTEXT('KC_CTX', 'PURGE'), 'N') <> 'Y' THEN
        RAISE_APPLICATION_ERROR(-20061, 'Waste entries cannot be changed or deleted; record a reversal instead.');
    END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_waste_audit
AFTER INSERT ON waste_logs
FOR EACH ROW
BEGIN
    write_audit(:NEW.restaurant_id, :NEW.entry_type, 'WASTE_LOG', :NEW.id,
                JSON_OBJECT('reason' VALUE :NEW.reason, 'quantity' VALUE :NEW.quantity,
                            'value' VALUE :NEW.cost_value));
END;
/

CREATE OR REPLACE TRIGGER trg_po_audit
AFTER INSERT OR UPDATE OF status ON purchase_orders
FOR EACH ROW
BEGIN
    write_audit(:NEW.restaurant_id,
                CASE WHEN INSERTING THEN 'PO_CREATE'
                     ELSE CASE :NEW.status WHEN 'APPROVED' THEN 'PO_APPROVE' WHEN 'SENT' THEN 'PO_SEND'
                                           WHEN 'RECEIVED' THEN 'PO_RECEIVE' WHEN 'CANCELLED' THEN 'PO_CANCEL'
                                           ELSE 'PO_UPDATE' END END,
                'PURCHASE_ORDER', :NEW.id,
                JSON_OBJECT('status' VALUE :NEW.status, 'total_cost' VALUE :NEW.total_cost));
END;
/

CREATE OR REPLACE TRIGGER trg_po_lines_frozen
BEFORE INSERT OR DELETE OR UPDATE OF po_id, ingredient_id, quantity, unit_cost ON po_lines
FOR EACH ROW
DECLARE
    v_status purchase_orders.status%TYPE;
BEGIN
    IF NVL(SYS_CONTEXT('KC_CTX', 'PURGE'), 'N') = 'Y' THEN
        RETURN;
    END IF;
    SELECT status INTO v_status FROM purchase_orders WHERE id = NVL(:NEW.po_id, :OLD.po_id);
    IF v_status <> 'DRAFT' THEN
        RAISE_APPLICATION_ERROR(-20054, 'Only DRAFT purchase orders can be edited.');
    END IF;
EXCEPTION
    WHEN NO_DATA_FOUND THEN NULL;
END;
/

CREATE OR REPLACE TRIGGER trg_forecast_override_audit
AFTER UPDATE OF override_p10, override_p50, override_p90 ON demand_forecasts
FOR EACH ROW
DECLARE
    v_restaurant RAW(16);
BEGIN
    SELECT restaurant_id INTO v_restaurant FROM dishes WHERE id = :NEW.dish_id;
    write_audit(v_restaurant, 'OVERRIDE', 'DEMAND_FORECAST', :NEW.id,
                JSON_OBJECT('date' VALUE TO_CHAR(:NEW.forecast_date, 'YYYY-MM-DD'), 'slot' VALUE :NEW.meal_slot,
                            'model' VALUE JSON_ARRAY(:NEW.p10_portions, :NEW.p50_portions, :NEW.p90_portions),
                            'override' VALUE JSON_ARRAY(:NEW.override_p10, :NEW.override_p50, :NEW.override_p90)));
END;
/

CREATE OR REPLACE TRIGGER trg_memberships_audit
AFTER INSERT OR UPDATE OF role OR DELETE ON memberships
FOR EACH ROW
BEGIN
    IF INSERTING THEN
        write_audit(:NEW.restaurant_id, 'ADD_MEMBER', 'MEMBERSHIP', :NEW.id, JSON_OBJECT('role' VALUE :NEW.role));
    ELSIF UPDATING THEN
        write_audit(:NEW.restaurant_id, 'ROLE_CHANGE', 'MEMBERSHIP', :NEW.id,
                    JSON_OBJECT('from' VALUE :OLD.role, 'to' VALUE :NEW.role));
    ELSE
        write_audit(:OLD.restaurant_id, 'REMOVE_MEMBER', 'MEMBERSHIP', :OLD.id, JSON_OBJECT('role' VALUE :OLD.role));
    END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_dishes_audit
AFTER INSERT OR UPDATE ON dishes
FOR EACH ROW
BEGIN
    write_audit(:NEW.restaurant_id, CASE WHEN INSERTING THEN 'CREATE' ELSE 'UPDATE' END, 'DISH', :NEW.id,
                JSON_OBJECT('name' VALUE :NEW.name, 'price' VALUE :NEW.menu_price, 'active' VALUE :NEW.is_active));
END;
/

CREATE OR REPLACE TRIGGER trg_stock_count_audit
AFTER INSERT ON stock_movements
FOR EACH ROW
WHEN (NEW.movement_type = 'COUNT_ADJUST')
DECLARE
    v_restaurant RAW(16);
BEGIN
    SELECT restaurant_id INTO v_restaurant FROM ingredients WHERE id = :NEW.ingredient_id;
    write_audit(v_restaurant, 'STOCK_COUNT', 'INGREDIENT', :NEW.ingredient_id,
                JSON_OBJECT('difference' VALUE :NEW.quantity));
END;
/

CREATE OR REPLACE TRIGGER trg_model_audit
AFTER INSERT OR UPDATE OF status ON model_registry
FOR EACH ROW
BEGIN
    write_audit(:NEW.restaurant_id, 'MODEL_' || :NEW.status, 'MODEL', :NEW.id,
                JSON_OBJECT('version' VALUE :NEW.version, 'wmape' VALUE :NEW.wmape, 'coverage' VALUE :NEW.coverage));
END;
/

CREATE OR REPLACE PROCEDURE purge_archived_data IS
    v_cutoff TIMESTAMP WITH TIME ZONE := ADD_MONTHS(SYSTIMESTAMP, -12);
BEGIN
    ctx_pkg.set_purge(TRUE);

    DELETE FROM dishes d
    WHERE d.is_active = 0 AND d.deactivated_at < v_cutoff
      AND NOT EXISTS (SELECT 1 FROM sales_records s WHERE s.dish_id = d.id)
      AND NOT EXISTS (SELECT 1 FROM demand_forecasts f WHERE f.dish_id = d.id)
      AND NOT EXISTS (SELECT 1 FROM waste_logs w WHERE w.dish_id = d.id);

    FOR r IN (SELECT id FROM restaurants WHERE deleted_at < v_cutoff) LOOP
        DELETE FROM stock_movements WHERE ingredient_id IN (SELECT id FROM ingredients WHERE restaurant_id = r.id);
        DELETE FROM waste_logs WHERE restaurant_id = r.id AND entry_type = 'REVERSAL';
        DELETE FROM waste_logs WHERE restaurant_id = r.id;
        DELETE FROM ingredient_batches WHERE ingredient_id IN (SELECT id FROM ingredients WHERE restaurant_id = r.id);
        DELETE FROM po_lines WHERE po_id IN (SELECT id FROM purchase_orders WHERE restaurant_id = r.id);
        DELETE FROM purchase_orders WHERE restaurant_id = r.id;
        DELETE FROM demand_forecasts WHERE dish_id IN (SELECT id FROM dishes WHERE restaurant_id = r.id);
        DELETE FROM sales_records WHERE dish_id IN (SELECT id FROM dishes WHERE restaurant_id = r.id);
        DELETE FROM recipe_items WHERE dish_id IN (SELECT id FROM dishes WHERE restaurant_id = r.id);
        DELETE FROM restaurants WHERE id = r.id;
    END LOOP;

    ctx_pkg.set_purge(FALSE);
    COMMIT;
EXCEPTION
    WHEN OTHERS THEN
        ctx_pkg.set_purge(FALSE);
        RAISE;
END;
/

BEGIN
    DBMS_SCHEDULER.CREATE_JOB(
        job_name        => 'PURGE_ARCHIVED_DATA_JOB',
        job_type        => 'STORED_PROCEDURE',
        job_action      => 'PURGE_ARCHIVED_DATA',
        repeat_interval => 'FREQ=DAILY;BYHOUR=3;BYMINUTE=0',
        enabled         => TRUE,
        comments        => 'Nightly archive purge');
END;
/
