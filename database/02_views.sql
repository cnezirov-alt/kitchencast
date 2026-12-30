CREATE OR REPLACE VIEW v_ingredient_stock AS
SELECT i.id               AS ingredient_id,
       i.restaurant_id,
       i.name,
       i.unit,
       i.cost_per_unit,
       i.shelf_life_days,
       i.supplier_id,
       NVL(SUM(b.qty_remaining), 0)                    AS on_hand,
       NVL(SUM(b.qty_remaining * b.unit_cost), 0)      AS stock_value,
       MIN(CASE WHEN b.qty_remaining > 0 THEN b.expires_at END) AS next_expiry
FROM ingredients i
LEFT JOIN ingredient_batches b ON b.ingredient_id = i.id AND b.qty_remaining > 0
GROUP BY i.id, i.restaurant_id, i.name, i.unit, i.cost_per_unit, i.shelf_life_days, i.supplier_id;

CREATE OR REPLACE VIEW v_expiring_batches AS
WITH today AS (
    SELECT NVL(TO_DATE(SYS_CONTEXT('KC_CTX', 'BUSINESS_DATE'), 'YYYY-MM-DD'), TRUNC(SYSDATE)) + (8 / 24) AS now_local FROM dual
)
SELECT b.id AS batch_id,
       i.restaurant_id,
       i.id AS ingredient_id,
       i.name AS ingredient_name,
       i.unit,
       b.qty_remaining,
       b.unit_cost,
       b.expires_at,
       ROUND((CAST(b.expires_at AT TIME ZONE r.timezone AS DATE) - t.now_local) * 24, 1) AS hours_left,
       CASE WHEN (CAST(b.expires_at AT TIME ZONE r.timezone AS DATE) - t.now_local) * 24 < 0  THEN 'EXPIRED'
            WHEN (CAST(b.expires_at AT TIME ZONE r.timezone AS DATE) - t.now_local) * 24 < 24 THEN 'RED'
            WHEN (CAST(b.expires_at AT TIME ZONE r.timezone AS DATE) - t.now_local) * 24 < 48 THEN 'AMBER'
            ELSE 'OK' END AS alert_level
FROM ingredient_batches b
JOIN ingredients i ON i.id = b.ingredient_id
JOIN restaurants r ON r.id = i.restaurant_id
CROSS JOIN today t
WHERE b.qty_remaining > 0;

CREATE OR REPLACE VIEW v_waste_summary AS
SELECT w.restaurant_id,
       TRUNC(CAST(w.occurred_at AT TIME ZONE r.timezone AS DATE), 'MM') AS month,
       w.reason,
       SUM(CASE WHEN w.entry_type = 'WASTE' THEN 1 ELSE -1 END)                   AS entries,
       SUM(CASE WHEN w.entry_type = 'WASTE' THEN w.cost_value ELSE -w.cost_value END) AS waste_value
FROM waste_logs w
JOIN restaurants r ON r.id = w.restaurant_id
GROUP BY w.restaurant_id, TRUNC(CAST(w.occurred_at AT TIME ZONE r.timezone AS DATE), 'MM'), w.reason;

CREATE OR REPLACE VIEW v_forecast_accuracy AS
SELECT d.restaurant_id,
       f.forecast_date,
       COUNT(*)                                                                    AS rows_scored,
       SUM(f.actual_qty)                                                           AS actual_total,
       SUM(NVL(f.override_p50, f.p50_portions))                                    AS forecast_total,
       ROUND(SUM(ABS(f.actual_qty - NVL(f.override_p50, f.p50_portions)))
             / NULLIF(SUM(f.actual_qty), 0), 4)                                    AS wmape,
       ROUND(AVG(CASE WHEN f.actual_qty BETWEEN NVL(f.override_p10, f.p10_portions)
                                             AND NVL(f.override_p90, f.p90_portions)
                      THEN 1 ELSE 0 END), 4)                                       AS coverage
FROM demand_forecasts f
JOIN dishes d ON d.id = f.dish_id
WHERE f.actual_qty IS NOT NULL
  AND f.is_stockout = 0
GROUP BY d.restaurant_id, f.forecast_date;
