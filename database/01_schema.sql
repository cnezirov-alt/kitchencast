CREATE TABLE users (
    id             RAW(16)        DEFAULT SYS_GUID() NOT NULL,
    email          VARCHAR2(255)  NOT NULL,
    password_hash  VARCHAR2(100)  NOT NULL,
    full_name      VARCHAR2(120 CHAR) NOT NULL,
    is_admin       NUMBER(1)      DEFAULT 0 NOT NULL,
    is_active      NUMBER(1)      DEFAULT 1 NOT NULL,
    totp_secret    VARCHAR2(64),
    token_version  NUMBER(6)      DEFAULT 0 NOT NULL,
    deleted_at     TIMESTAMP WITH TIME ZONE,
    created_at     TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT ck_users_email CHECK (REGEXP_LIKE(email, '^[^@ ]+@[^@ ]+\.[^@ ]+$')),
    CONSTRAINT ck_users_name CHECK (TRIM(full_name) IS NOT NULL),
    CONSTRAINT ck_users_is_admin CHECK (is_admin IN (0, 1)),
    CONSTRAINT ck_users_is_active CHECK (is_active IN (0, 1)),
    CONSTRAINT ck_users_admin_totp CHECK (is_admin = 0 OR totp_secret IS NOT NULL),
    CONSTRAINT ck_users_token_version CHECK (token_version >= 0)
);
CREATE UNIQUE INDEX uq_users_email_ci ON users (LOWER(email));

CREATE TABLE restaurants (
    id               RAW(16)            DEFAULT SYS_GUID() NOT NULL,
    name             VARCHAR2(120 CHAR) NOT NULL,
    city             VARCHAR2(60 CHAR),
    restaurant_type  VARCHAR2(20)       DEFAULT 'Casual Dining' NOT NULL,
    timezone         VARCHAR2(40)       DEFAULT 'Asia/Baku' NOT NULL,
    currency         CHAR(3)            DEFAULT 'AZN' NOT NULL,
    vat_rate         NUMBER(5,4)        DEFAULT 0.18 NOT NULL,
    plan_tier        VARCHAR2(10)       DEFAULT 'STARTER' NOT NULL,
    location_zone    VARCHAR2(20)       DEFAULT 'TOURIST' NOT NULL,
    latitude         NUMBER(8,5),
    longitude        NUMBER(8,5),
    source_ref       NUMBER(6),
    deleted_at       TIMESTAMP WITH TIME ZONE,
    created_at       TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_restaurants PRIMARY KEY (id),
    CONSTRAINT ck_restaurants_name CHECK (TRIM(name) IS NOT NULL),
    CONSTRAINT ck_restaurants_currency CHECK (REGEXP_LIKE(currency, '^[A-Z]{3}$')),
    CONSTRAINT ck_restaurants_vat CHECK (vat_rate BETWEEN 0 AND 0.50),
    CONSTRAINT ck_restaurants_tier CHECK (plan_tier IN ('STARTER', 'PRO', 'CHAIN')),
    CONSTRAINT ck_restaurants_zone CHECK (location_zone IN ('TOURIST', 'BUSINESS', 'MALL', 'RESIDENTIAL')),
    CONSTRAINT ck_restaurants_lat CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90),
    CONSTRAINT ck_restaurants_lon CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180),
    CONSTRAINT ck_restaurants_type CHECK (restaurant_type IN ('Cafe', 'Casual Dining', 'Fine Dining', 'Food Stall', 'Tea House'))
);

CREATE TABLE memberships (
    id             RAW(16)      DEFAULT SYS_GUID() NOT NULL,
    restaurant_id  RAW(16)      NOT NULL,
    user_id        RAW(16)      NOT NULL,
    role           VARCHAR2(10) NOT NULL,
    joined_at      TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_memberships PRIMARY KEY (id),
    CONSTRAINT fk_memberships_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT fk_memberships_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT uq_memberships UNIQUE (restaurant_id, user_id),
    CONSTRAINT ck_memberships_role CHECK (role IN ('OWNER', 'CHEF', 'PURCHASER', 'COOK'))
);
CREATE INDEX ix_memberships_user ON memberships (user_id);

CREATE TABLE suppliers (
    id                  RAW(16)            DEFAULT SYS_GUID() NOT NULL,
    restaurant_id       RAW(16)            NOT NULL,
    name                VARCHAR2(120 CHAR) NOT NULL,
    email               VARCHAR2(255),
    phone               VARCHAR2(32),
    lead_time_days      NUMBER(3)          DEFAULT 2 NOT NULL,
    lead_time_sd        NUMBER(5,2)        DEFAULT 0.5 NOT NULL,
    review_period_days  NUMBER(3)          DEFAULT 2 NOT NULL,
    CONSTRAINT pk_suppliers PRIMARY KEY (id),
    CONSTRAINT fk_suppliers_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT uq_suppliers_name UNIQUE (restaurant_id, name),
    CONSTRAINT ck_suppliers_name CHECK (TRIM(name) IS NOT NULL),
    CONSTRAINT ck_suppliers_lead CHECK (lead_time_days BETWEEN 0 AND 60),
    CONSTRAINT ck_suppliers_lead_sd CHECK (lead_time_sd BETWEEN 0 AND 30),
    CONSTRAINT ck_suppliers_review CHECK (review_period_days BETWEEN 1 AND 14)
);
CREATE INDEX ix_suppliers_restaurant ON suppliers (restaurant_id);

CREATE TABLE ingredients (
    id                RAW(16)            DEFAULT SYS_GUID() NOT NULL,
    restaurant_id     RAW(16)            NOT NULL,
    supplier_id       RAW(16),
    name              VARCHAR2(120 CHAR) NOT NULL,
    unit              VARCHAR2(16 CHAR)  NOT NULL,
    unit_weight_g     NUMBER(9,3),
    density_g_per_ml  NUMBER(6,3),
    cost_per_unit     NUMBER(12,2)       NOT NULL,
    shelf_life_days   NUMBER(4)          NOT NULL,
    pack_size         NUMBER(12,3)       DEFAULT 1 NOT NULL,
    min_order_qty     NUMBER(12,3)       DEFAULT 0 NOT NULL,
    is_active         NUMBER(1)          DEFAULT 1 NOT NULL,
    CONSTRAINT pk_ingredients PRIMARY KEY (id),
    CONSTRAINT fk_ingredients_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT fk_ingredients_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (id) ON DELETE SET NULL,
    CONSTRAINT uq_ingredients_name UNIQUE (restaurant_id, name),
    CONSTRAINT ck_ingredients_unit CHECK (unit IN ('KG', 'L', 'UNIT')),
    CONSTRAINT ck_ingredients_unit_weight CHECK (unit <> 'UNIT' OR unit_weight_g > 0),
    CONSTRAINT ck_ingredients_weight_pos CHECK (unit_weight_g IS NULL OR unit_weight_g > 0),
    CONSTRAINT ck_ingredients_density CHECK (density_g_per_ml IS NULL OR density_g_per_ml > 0),
    CONSTRAINT ck_ingredients_cost CHECK (cost_per_unit >= 0),
    CONSTRAINT ck_ingredients_shelf CHECK (shelf_life_days BETWEEN 1 AND 3650),
    CONSTRAINT ck_ingredients_pack CHECK (pack_size > 0),
    CONSTRAINT ck_ingredients_moq CHECK (min_order_qty >= 0),
    CONSTRAINT ck_ingredients_active CHECK (is_active IN (0, 1))
);
CREATE INDEX ix_ingredients_supplier ON ingredients (supplier_id);

CREATE TABLE dishes (
    id              RAW(16)            DEFAULT SYS_GUID() NOT NULL,
    restaurant_id   RAW(16)            NOT NULL,
    name            VARCHAR2(120 CHAR) NOT NULL,
    category        VARCHAR2(10)       NOT NULL,
    menu_price      NUMBER(12,2)       NOT NULL,
    is_signature    NUMBER(1)          DEFAULT 0 NOT NULL,
    is_active       NUMBER(1)          DEFAULT 1 NOT NULL,
    deactivated_at  TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_dishes PRIMARY KEY (id),
    CONSTRAINT fk_dishes_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT uq_dishes_name UNIQUE (restaurant_id, name),
    CONSTRAINT ck_dishes_category CHECK (category IN ('STARTER', 'SOUP', 'MAIN', 'SIDE', 'DESSERT', 'DRINK', 'PREP')),
    CONSTRAINT ck_dishes_price CHECK (menu_price >= 0),
    CONSTRAINT ck_dishes_signature CHECK (is_signature IN (0, 1)),
    CONSTRAINT ck_dishes_active CHECK (is_active IN (0, 1)),
    CONSTRAINT ck_dishes_deactivated CHECK (is_active = 1 OR deactivated_at IS NOT NULL)
);

CREATE TABLE recipe_items (
    id               RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    dish_id          RAW(16)       NOT NULL,
    ingredient_id    RAW(16),
    sub_dish_id      RAW(16),
    qty_per_portion  NUMBER(10,3)  NOT NULL,
    recipe_unit      VARCHAR2(4)   NOT NULL,
    yield_pct        NUMBER(5,4)   DEFAULT 1 NOT NULL,
    CONSTRAINT pk_recipe_items PRIMARY KEY (id),
    CONSTRAINT fk_recipe_dish FOREIGN KEY (dish_id) REFERENCES dishes (id) ON DELETE CASCADE,
    CONSTRAINT fk_recipe_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients (id),
    CONSTRAINT fk_recipe_sub_dish FOREIGN KEY (sub_dish_id) REFERENCES dishes (id),
    CONSTRAINT ck_recipe_target CHECK ((ingredient_id IS NOT NULL AND sub_dish_id IS NULL)
                                   OR (ingredient_id IS NULL AND sub_dish_id IS NOT NULL)),
    CONSTRAINT ck_recipe_no_self CHECK (sub_dish_id IS NULL OR sub_dish_id <> dish_id),
    CONSTRAINT ck_recipe_qty CHECK (qty_per_portion > 0),
    CONSTRAINT ck_recipe_unit CHECK (recipe_unit IN ('G', 'KG', 'ML', 'L', 'UNIT')),
    CONSTRAINT ck_recipe_yield CHECK (yield_pct BETWEEN 0.10 AND 3.00)
);
CREATE UNIQUE INDEX uq_recipe_ing ON recipe_items (CASE WHEN ingredient_id IS NOT NULL THEN dish_id END, ingredient_id);
CREATE UNIQUE INDEX uq_recipe_sub ON recipe_items (CASE WHEN sub_dish_id IS NOT NULL THEN dish_id END, sub_dish_id);
CREATE INDEX ix_recipe_ingredient ON recipe_items (ingredient_id);
CREATE INDEX ix_recipe_sub ON recipe_items (sub_dish_id);

CREATE TABLE model_registry (
    id               RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    restaurant_id    RAW(16)       NOT NULL,
    version          VARCHAR2(20)  NOT NULL,
    trained_at       TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    train_rows       NUMBER(9)     NOT NULL,
    wmape            NUMBER(6,4),
    coverage         NUMBER(5,4),
    is_active        NUMBER(1)     DEFAULT 0 NOT NULL,
    status           VARCHAR2(10)  DEFAULT 'CANDIDATE' NOT NULL,
    artifact_sha256  CHAR(64)      NOT NULL,
    metrics          JSON,
    CONSTRAINT pk_model_registry PRIMARY KEY (id),
    CONSTRAINT fk_models_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT uq_models_version UNIQUE (restaurant_id, version),
    CONSTRAINT ck_models_active CHECK (is_active IN (0, 1)),
    CONSTRAINT ck_models_status CHECK (status IN ('CANDIDATE', 'ACTIVE', 'REJECTED', 'RETIRED')),
    CONSTRAINT ck_models_wmape CHECK (wmape IS NULL OR wmape >= 0),
    CONSTRAINT ck_models_coverage CHECK (coverage IS NULL OR coverage BETWEEN 0 AND 1)
);
CREATE UNIQUE INDEX uq_models_one_active ON model_registry (CASE WHEN is_active = 1 THEN restaurant_id END);
CREATE SEQUENCE seq_model_version START WITH 2 INCREMENT BY 1 NOCACHE;

CREATE TABLE daily_planning_inputs (
    id                RAW(16)      DEFAULT SYS_GUID() NOT NULL,
    restaurant_id     RAW(16)      NOT NULL,
    target_date       DATE         NOT NULL,
    meal_slot         VARCHAR2(10) NOT NULL,
    weather           VARCHAR2(8)  DEFAULT 'SUNNY' NOT NULL,
    special_event     NUMBER(1)    DEFAULT 0 NOT NULL,
    is_promotion      NUMBER(1)    DEFAULT 0 NOT NULL,
    confirmed_covers  NUMBER(5)          DEFAULT 0 NOT NULL,
    is_manual         NUMBER(1)          DEFAULT 0 NOT NULL,
    temp_max_c        NUMBER(4,1),
    precip_mm         NUMBER(6,2),
    auto_reason       VARCHAR2(120 CHAR),
    notes             VARCHAR2(400 CHAR),
    CONSTRAINT pk_planning_inputs PRIMARY KEY (id),
    CONSTRAINT fk_planning_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT uq_planning_inputs UNIQUE (restaurant_id, target_date, meal_slot),
    CONSTRAINT ck_planning_slot CHECK (meal_slot IN ('BREAKFAST', 'LUNCH', 'DINNER')),
    CONSTRAINT ck_planning_weather CHECK (weather IN ('SUNNY', 'CLOUDY', 'RAINY')),
    CONSTRAINT ck_planning_event CHECK (special_event IN (0, 1)),
    CONSTRAINT ck_planning_promo CHECK (is_promotion IN (0, 1)),
    CONSTRAINT ck_planning_covers CHECK (confirmed_covers >= 0),
    CONSTRAINT ck_planning_manual CHECK (is_manual IN (0, 1))
);

CREATE TABLE sales_records (
    id             RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    dish_id        RAW(16)       NOT NULL,
    sale_date      DATE          NOT NULL,
    meal_slot      VARCHAR2(10)  NOT NULL,
    quantity       NUMBER(6)     NOT NULL,
    unit_price     NUMBER(12,2),
    channel        VARCHAR2(16)  DEFAULT 'DINE_IN' NOT NULL,
    weather        VARCHAR2(8),
    special_event  NUMBER(1)     DEFAULT 0 NOT NULL,
    is_promotion   NUMBER(1)     DEFAULT 0 NOT NULL,
    is_stockout    NUMBER(1)     DEFAULT 0 NOT NULL,
    usage_posted   NUMBER(1)     DEFAULT 0 NOT NULL,
    CONSTRAINT pk_sales_records PRIMARY KEY (id),
    CONSTRAINT fk_sales_dish FOREIGN KEY (dish_id) REFERENCES dishes (id),
    CONSTRAINT uq_sales UNIQUE (dish_id, sale_date, meal_slot, channel),
    CONSTRAINT ck_sales_slot CHECK (meal_slot IN ('BREAKFAST', 'LUNCH', 'DINNER')),
    CONSTRAINT ck_sales_qty CHECK (quantity >= 0),
    CONSTRAINT ck_sales_price CHECK (unit_price IS NULL OR unit_price >= 0),
    CONSTRAINT ck_sales_channel CHECK (channel IN ('DINE_IN', 'WOLT', 'BOLT_FOOD', 'DELIVERY', 'TAKEAWAY')),
    CONSTRAINT ck_sales_weather CHECK (weather IS NULL OR weather IN ('SUNNY', 'CLOUDY', 'RAINY')),
    CONSTRAINT ck_sales_flags CHECK (special_event IN (0, 1) AND is_promotion IN (0, 1)
                                     AND is_stockout IN (0, 1) AND usage_posted IN (0, 1))
);
CREATE INDEX ix_sales_date ON sales_records (sale_date);

CREATE TABLE demand_forecasts (
    id             RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    dish_id        RAW(16)       NOT NULL,
    model_id       RAW(16)       NOT NULL,
    forecast_date  DATE          NOT NULL,
    meal_slot      VARCHAR2(10)  NOT NULL,
    p10_portions   NUMBER(6)     NOT NULL,
    p50_portions   NUMBER(6)     NOT NULL,
    p90_portions   NUMBER(6)     NOT NULL,
    override_p10   NUMBER(6),
    override_p50   NUMBER(6),
    override_p90   NUMBER(6),
    overridden_by  RAW(16),
    overridden_at  TIMESTAMP WITH TIME ZONE,
    actual_qty     NUMBER(6),
    is_stockout    NUMBER(1)     DEFAULT 0 NOT NULL,
    features       JSON,
    duration_ms    NUMBER(8)     DEFAULT 0 NOT NULL,
    generated_at   TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_demand_forecasts PRIMARY KEY (id),
    CONSTRAINT fk_forecasts_dish FOREIGN KEY (dish_id) REFERENCES dishes (id),
    CONSTRAINT fk_forecasts_model FOREIGN KEY (model_id) REFERENCES model_registry (id),
    CONSTRAINT fk_forecasts_user FOREIGN KEY (overridden_by) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT uq_forecasts UNIQUE (dish_id, forecast_date, meal_slot),
    CONSTRAINT ck_forecasts_slot CHECK (meal_slot IN ('BREAKFAST', 'LUNCH', 'DINNER')),
    CONSTRAINT ck_forecasts_order CHECK (0 <= p10_portions AND p10_portions <= p50_portions AND p50_portions <= p90_portions),
    CONSTRAINT ck_forecasts_override CHECK (
        (override_p10 IS NULL AND override_p50 IS NULL AND override_p90 IS NULL)
        OR (0 <= override_p10 AND override_p10 <= override_p50 AND override_p50 <= override_p90)),
    CONSTRAINT ck_forecasts_actual CHECK (actual_qty IS NULL OR actual_qty >= 0),
    CONSTRAINT ck_forecasts_stockout CHECK (is_stockout IN (0, 1)),
    CONSTRAINT ck_forecasts_duration CHECK (duration_ms >= 0)
);
CREATE INDEX ix_forecasts_date ON demand_forecasts (forecast_date);
CREATE INDEX ix_forecasts_model ON demand_forecasts (model_id);

CREATE TABLE purchase_orders (
    id             RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    restaurant_id  RAW(16)       NOT NULL,
    supplier_id    RAW(16)       NOT NULL,
    status         VARCHAR2(10)  DEFAULT 'DRAFT' NOT NULL,
    order_date     DATE          NOT NULL,
    subtotal       NUMBER(12,2)  DEFAULT 0 NOT NULL,
    vat_amount     NUMBER(12,2)  DEFAULT 0 NOT NULL,
    total_cost     NUMBER(12,2)  DEFAULT 0 NOT NULL,
    invoice_ref    VARCHAR2(64),
    created_by     RAW(16),
    approved_by    RAW(16),
    created_at     TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    approved_at    TIMESTAMP WITH TIME ZONE,
    sent_at        TIMESTAMP WITH TIME ZONE,
    received_at    TIMESTAMP WITH TIME ZONE,
    cancelled_at   TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_purchase_orders PRIMARY KEY (id),
    CONSTRAINT fk_po_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (id),
    CONSTRAINT fk_po_created_by FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT fk_po_approved_by FOREIGN KEY (approved_by) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT ck_po_status CHECK (status IN ('DRAFT', 'APPROVED', 'SENT', 'RECEIVED', 'CANCELLED')),
    CONSTRAINT ck_po_subtotal CHECK (subtotal >= 0),
    CONSTRAINT ck_po_vat CHECK (vat_amount >= 0),
    CONSTRAINT ck_po_total CHECK (total_cost >= 0),
    CONSTRAINT ck_po_approved CHECK (status IN ('DRAFT', 'CANCELLED') OR approved_at IS NOT NULL)
);
CREATE INDEX ix_po_restaurant ON purchase_orders (restaurant_id, status);

CREATE TABLE po_lines (
    id             RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    po_id          RAW(16)       NOT NULL,
    ingredient_id  RAW(16)       NOT NULL,
    quantity       NUMBER(12,3)  NOT NULL,
    unit_cost      NUMBER(12,2)  NOT NULL,
    qty_received   NUMBER(12,3)  DEFAULT 0 NOT NULL,
    CONSTRAINT pk_po_lines PRIMARY KEY (id),
    CONSTRAINT fk_po_lines_po FOREIGN KEY (po_id) REFERENCES purchase_orders (id) ON DELETE CASCADE,
    CONSTRAINT fk_po_lines_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients (id),
    CONSTRAINT uq_po_lines UNIQUE (po_id, ingredient_id),
    CONSTRAINT ck_po_lines_qty CHECK (quantity > 0),
    CONSTRAINT ck_po_lines_cost CHECK (unit_cost >= 0),
    CONSTRAINT ck_po_lines_received CHECK (qty_received >= 0)
);
CREATE INDEX ix_po_lines_ingredient ON po_lines (ingredient_id);

CREATE TABLE ingredient_batches (
    id             RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    ingredient_id  RAW(16)       NOT NULL,
    po_line_id     RAW(16),
    qty_received   NUMBER(12,3)  NOT NULL,
    qty_remaining  NUMBER(12,3)  NOT NULL,
    unit_cost      NUMBER(12,2)  NOT NULL,
    received_at    TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at     TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT pk_ingredient_batches PRIMARY KEY (id),
    CONSTRAINT fk_batches_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients (id),
    CONSTRAINT fk_batches_po_line FOREIGN KEY (po_line_id) REFERENCES po_lines (id) ON DELETE SET NULL,
    CONSTRAINT ck_batches_received CHECK (qty_received > 0),
    CONSTRAINT ck_batches_remaining CHECK (qty_remaining >= 0 AND qty_remaining <= qty_received),
    CONSTRAINT ck_batches_cost CHECK (unit_cost >= 0),
    CONSTRAINT ck_batches_dates CHECK (received_at <= expires_at)
);
CREATE INDEX ix_batches_fifo ON ingredient_batches (ingredient_id, expires_at);
CREATE INDEX ix_batches_po_line ON ingredient_batches (po_line_id);

CREATE TABLE waste_logs (
    id                 RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    restaurant_id      RAW(16)       NOT NULL,
    dish_id            RAW(16),
    ingredient_id      RAW(16),
    entry_type         VARCHAR2(8)   DEFAULT 'WASTE' NOT NULL,
    reverses_waste_id  RAW(16),
    quantity           NUMBER(12,3)  NOT NULL,
    reason             VARCHAR2(20)  NOT NULL,
    cost_value         NUMBER(12,2)  DEFAULT 0 NOT NULL,
    client_event_id    VARCHAR2(64)  NOT NULL,
    logged_by          RAW(16),
    occurred_at        TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_waste_logs PRIMARY KEY (id),
    CONSTRAINT fk_waste_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id) ON DELETE CASCADE,
    CONSTRAINT fk_waste_dish FOREIGN KEY (dish_id) REFERENCES dishes (id),
    CONSTRAINT fk_waste_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients (id),
    CONSTRAINT fk_waste_reverses FOREIGN KEY (reverses_waste_id) REFERENCES waste_logs (id),
    CONSTRAINT fk_waste_user FOREIGN KEY (logged_by) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT uq_waste_event UNIQUE (restaurant_id, client_event_id),
    CONSTRAINT uq_waste_one_reversal UNIQUE (reverses_waste_id),
    CONSTRAINT ck_waste_target CHECK ((dish_id IS NULL AND ingredient_id IS NOT NULL)
                                  OR (dish_id IS NOT NULL AND ingredient_id IS NULL)),
    CONSTRAINT ck_waste_type CHECK (entry_type IN ('WASTE', 'REVERSAL')),
    CONSTRAINT ck_waste_reversal CHECK ((entry_type = 'REVERSAL' AND reverses_waste_id IS NOT NULL)
                                    OR (entry_type = 'WASTE' AND reverses_waste_id IS NULL)),
    CONSTRAINT ck_waste_qty CHECK (quantity > 0),
    CONSTRAINT ck_waste_reason CHECK (reason IN ('EXPIRED', 'OVER_PREPPED', 'ERROR', 'STAFF_MEAL', 'SUPPLIER_REJECT', 'CUSTOMER_RETURN')),
    CONSTRAINT ck_waste_value CHECK (cost_value >= 0)
);
CREATE INDEX ix_waste_restaurant ON waste_logs (restaurant_id, occurred_at);
CREATE INDEX ix_waste_dish ON waste_logs (dish_id);

CREATE TABLE stock_movements (
    id             RAW(16)       DEFAULT SYS_GUID() NOT NULL,
    ingredient_id  RAW(16)       NOT NULL,
    batch_id       RAW(16),
    waste_id       RAW(16),
    movement_type  VARCHAR2(12)  NOT NULL,
    quantity       NUMBER(12,3)  NOT NULL,
    unit_cost      NUMBER(12,2)  DEFAULT 0 NOT NULL,
    business_date  DATE          NOT NULL,
    created_by     RAW(16),
    created_at     TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_stock_movements PRIMARY KEY (id),
    CONSTRAINT fk_moves_ingredient FOREIGN KEY (ingredient_id) REFERENCES ingredients (id),
    CONSTRAINT fk_moves_batch FOREIGN KEY (batch_id) REFERENCES ingredient_batches (id) ON DELETE SET NULL,
    CONSTRAINT fk_moves_waste FOREIGN KEY (waste_id) REFERENCES waste_logs (id) ON DELETE SET NULL,
    CONSTRAINT fk_moves_user FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT ck_moves_type CHECK (movement_type IN ('RECEIPT', 'SALE_USAGE', 'WASTE', 'COUNT_ADJUST', 'SHORTFALL', 'REVERSAL')),
    CONSTRAINT ck_moves_qty CHECK (quantity <> 0),
    CONSTRAINT ck_moves_sign CHECK (
        (movement_type IN ('RECEIPT', 'REVERSAL') AND quantity > 0)
        OR (movement_type IN ('SALE_USAGE', 'WASTE', 'SHORTFALL') AND quantity < 0)
        OR movement_type = 'COUNT_ADJUST'),
    CONSTRAINT ck_moves_shortfall CHECK (movement_type <> 'SHORTFALL' OR batch_id IS NULL),
    CONSTRAINT ck_moves_cost CHECK (unit_cost >= 0)
);
CREATE INDEX ix_moves_ingredient ON stock_movements (ingredient_id, business_date);
CREATE INDEX ix_moves_batch ON stock_movements (batch_id);
CREATE INDEX ix_moves_waste ON stock_movements (waste_id);

CREATE TABLE audit_log (
    id             NUMBER GENERATED ALWAYS AS IDENTITY,
    restaurant_id  RAW(16),
    actor_email    VARCHAR2(255),
    action         VARCHAR2(30)  NOT NULL,
    entity         VARCHAR2(40)  NOT NULL,
    entity_id      RAW(16),
    details        JSON,
    created_at     TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_audit_log PRIMARY KEY (id)
);
CREATE INDEX ix_audit_created ON audit_log (created_at);
CREATE INDEX ix_audit_restaurant ON audit_log (restaurant_id, created_at);
