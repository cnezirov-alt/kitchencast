from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Identity, Integer, Numeric, String, Text, TypeDecorator, func
from sqlalchemy.dialects.oracle import RAW
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TIMESTAMP


class GuidHex(TypeDecorator):
    impl = RAW(16)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else bytes.fromhex(value)

    def process_result_value(self, value, dialect):
        return None if value is None else value.hex()


def _plain(v):
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() and abs(v) < 2**53 else float(v)
    return v


class JSON(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else json.dumps(value, allow_nan=False)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return _plain(value)
        if hasattr(value, "read"):
            value = value.read()
        return json.loads(value)


class Flag(TypeDecorator):
    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else int(bool(value))

    def process_result_value(self, value, dialect):
        return None if value is None else bool(value)


class Num(TypeDecorator):
    impl = Numeric(12, 3)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return None if value is None else float(value)


class Coord(TypeDecorator):
    impl = Numeric(8, 5)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return None if value is None else float(value)


TS = TIMESTAMP(timezone=True)


def new_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


def guid_pk() -> Mapped[str]:
    return mapped_column(GuidHex, primary_key=True, default=new_id)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = guid_pk()
    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(120))
    is_admin: Mapped[bool] = mapped_column(Flag, default=False)
    is_active: Mapped[bool] = mapped_column(Flag, default=True)
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    deleted_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = guid_pk()
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str | None] = mapped_column(String(60))
    restaurant_type: Mapped[str] = mapped_column(String(20), default="Casual Dining")
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Baku")
    currency: Mapped[str] = mapped_column(String(3), default="AZN")
    vat_rate: Mapped[float] = mapped_column(Num, default=0.18)
    plan_tier: Mapped[str] = mapped_column(String(10), default="STARTER")
    location_zone: Mapped[str] = mapped_column(String(20), default="TOURIST")
    latitude: Mapped[float | None] = mapped_column(Coord)
    longitude: Mapped[float | None] = mapped_column(Coord)
    source_ref: Mapped[int | None] = mapped_column(Integer)
    deleted_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())


class Membership(Base):
    __tablename__ = "memberships"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    user_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String(10))
    joined_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())
    user: Mapped[User] = relationship(lazy="joined")


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    lead_time_days: Mapped[int] = mapped_column(Integer, default=2)
    lead_time_sd: Mapped[float] = mapped_column(Num, default=0.5)
    review_period_days: Mapped[int] = mapped_column(Integer, default=2)


class Ingredient(Base):
    __tablename__ = "ingredients"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    supplier_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("suppliers.id"))
    name: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(16))
    unit_weight_g: Mapped[float | None] = mapped_column(Num)
    density_g_per_ml: Mapped[float | None] = mapped_column(Num)
    cost_per_unit: Mapped[float] = mapped_column(Num)
    shelf_life_days: Mapped[int] = mapped_column(Integer)
    pack_size: Mapped[float] = mapped_column(Num, default=1.0)
    min_order_qty: Mapped[float] = mapped_column(Num, default=0.0)
    is_active: Mapped[bool] = mapped_column(Flag, default=True)
    supplier: Mapped[Supplier | None] = relationship(lazy="joined")


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(10))
    menu_price: Mapped[float] = mapped_column(Num)
    is_signature: Mapped[bool] = mapped_column(Flag, default=False)
    is_active: Mapped[bool] = mapped_column(Flag, default=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(TS)
    recipe: Mapped[list[RecipeItem]] = relationship(back_populates="dish", foreign_keys="[RecipeItem.dish_id]",
                                                    cascade="all, delete-orphan", lazy="selectin")


class RecipeItem(Base):
    __tablename__ = "recipe_items"
    id: Mapped[str] = guid_pk()
    dish_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("dishes.id"))
    ingredient_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("ingredients.id"))
    sub_dish_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("dishes.id"))
    qty_per_portion: Mapped[float] = mapped_column(Num)
    recipe_unit: Mapped[str] = mapped_column(String(4))
    yield_pct: Mapped[float] = mapped_column(Num, default=1.0)
    dish: Mapped[Dish] = relationship(back_populates="recipe", foreign_keys=[dish_id])
    ingredient: Mapped[Ingredient | None] = relationship(lazy="joined")
    sub_dish: Mapped[Dish | None] = relationship(foreign_keys=[sub_dish_id], lazy="joined")


class ModelVersion(Base):
    __tablename__ = "model_registry"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    version: Mapped[str] = mapped_column(String(20))
    trained_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())
    train_rows: Mapped[int] = mapped_column(Integer)
    wmape: Mapped[float | None] = mapped_column(Num)
    coverage: Mapped[float | None] = mapped_column(Num)
    is_active: Mapped[bool] = mapped_column(Flag, default=False)
    status: Mapped[str] = mapped_column(String(10), default="CANDIDATE")
    artifact_sha256: Mapped[str] = mapped_column(String(64))
    metrics: Mapped[dict | None] = mapped_column(JSON)


class PlanningInput(Base):
    __tablename__ = "daily_planning_inputs"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    target_date: Mapped[date] = mapped_column(Date)
    meal_slot: Mapped[str] = mapped_column(String(10))
    weather: Mapped[str] = mapped_column(String(8), default="SUNNY")
    special_event: Mapped[bool] = mapped_column(Flag, default=False)
    is_promotion: Mapped[bool] = mapped_column(Flag, default=False)
    confirmed_covers: Mapped[int] = mapped_column(Integer, default=0)
    is_manual: Mapped[bool] = mapped_column(Flag, default=False)
    temp_max_c: Mapped[float | None] = mapped_column(Num)
    precip_mm: Mapped[float | None] = mapped_column(Num)
    auto_reason: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(String(400))


class SalesRecord(Base):
    __tablename__ = "sales_records"
    id: Mapped[str] = guid_pk()
    dish_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("dishes.id"))
    sale_date: Mapped[date] = mapped_column(Date)
    meal_slot: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float | None] = mapped_column(Num)
    channel: Mapped[str] = mapped_column(String(16), default="DINE_IN")
    weather: Mapped[str | None] = mapped_column(String(8))
    special_event: Mapped[bool] = mapped_column(Flag, default=False)
    is_promotion: Mapped[bool] = mapped_column(Flag, default=False)
    is_stockout: Mapped[bool] = mapped_column(Flag, default=False)
    usage_posted: Mapped[bool] = mapped_column(Flag, default=False)


class DemandForecast(Base):
    __tablename__ = "demand_forecasts"
    id: Mapped[str] = guid_pk()
    dish_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("dishes.id"))
    model_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("model_registry.id"))
    forecast_date: Mapped[date] = mapped_column(Date)
    meal_slot: Mapped[str] = mapped_column(String(10))
    p10_portions: Mapped[int] = mapped_column(Integer)
    p50_portions: Mapped[int] = mapped_column(Integer)
    p90_portions: Mapped[int] = mapped_column(Integer)
    override_p10: Mapped[int | None] = mapped_column(Integer)
    override_p50: Mapped[int | None] = mapped_column(Integer)
    override_p90: Mapped[int | None] = mapped_column(Integer)
    overridden_by: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("users.id"))
    overridden_at: Mapped[datetime | None] = mapped_column(TS)
    actual_qty: Mapped[int | None] = mapped_column(Integer)
    is_stockout: Mapped[bool] = mapped_column(Flag, default=False)
    features: Mapped[dict | None] = mapped_column(JSON)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    generated_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())

    @property
    def effective(self) -> tuple[int, int, int]:
        if self.override_p50 is not None:
            return self.override_p10, self.override_p50, self.override_p90
        return self.p10_portions, self.p50_portions, self.p90_portions


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    supplier_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("suppliers.id"))
    status: Mapped[str] = mapped_column(String(10), default="DRAFT")
    order_date: Mapped[date] = mapped_column(Date)
    subtotal: Mapped[float] = mapped_column(Num, default=0)
    vat_amount: Mapped[float] = mapped_column(Num, default=0)
    total_cost: Mapped[float] = mapped_column(Num, default=0)
    invoice_ref: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("users.id"))
    approved_by: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    received_at: Mapped[datetime | None] = mapped_column(TS)
    cancelled_at: Mapped[datetime | None] = mapped_column(TS)
    supplier: Mapped[Supplier] = relationship(lazy="joined")
    lines: Mapped[list[POLine]] = relationship(back_populates="po", cascade="all, delete-orphan", lazy="selectin")


class POLine(Base):
    __tablename__ = "po_lines"
    id: Mapped[str] = guid_pk()
    po_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("purchase_orders.id"))
    ingredient_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("ingredients.id"))
    quantity: Mapped[float] = mapped_column(Num)
    unit_cost: Mapped[float] = mapped_column(Num)
    qty_received: Mapped[float] = mapped_column(Num, default=0)
    po: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    ingredient: Mapped[Ingredient] = relationship(lazy="joined")


class Batch(Base):
    __tablename__ = "ingredient_batches"
    id: Mapped[str] = guid_pk()
    ingredient_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("ingredients.id"))
    po_line_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("po_lines.id"))
    qty_received: Mapped[float] = mapped_column(Num)
    qty_remaining: Mapped[float] = mapped_column(Num)
    unit_cost: Mapped[float] = mapped_column(Num)
    received_at: Mapped[datetime] = mapped_column(TS)
    expires_at: Mapped[datetime] = mapped_column(TS)


class WasteLog(Base):
    __tablename__ = "waste_logs"
    id: Mapped[str] = guid_pk()
    restaurant_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("restaurants.id"))
    dish_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("dishes.id"))
    ingredient_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("ingredients.id"))
    entry_type: Mapped[str] = mapped_column(String(8), default="WASTE")
    reverses_waste_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("waste_logs.id"))
    quantity: Mapped[float] = mapped_column(Num)
    reason: Mapped[str] = mapped_column(String(20))
    cost_value: Mapped[float] = mapped_column(Num, default=0)
    client_event_id: Mapped[str] = mapped_column(String(64))
    logged_by: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("users.id"))
    occurred_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())


class StockMovement(Base):
    __tablename__ = "stock_movements"
    id: Mapped[str] = guid_pk()
    ingredient_id: Mapped[str] = mapped_column(GuidHex, ForeignKey("ingredients.id"))
    batch_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("ingredient_batches.id"))
    waste_id: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("waste_logs.id"))
    movement_type: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[float] = mapped_column(Num)
    unit_cost: Mapped[float] = mapped_column(Num, default=0)
    business_date: Mapped[date] = mapped_column(Date)
    created_by: Mapped[str | None] = mapped_column(GuidHex, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    restaurant_id: Mapped[str | None] = mapped_column(GuidHex)
    actor_email: Mapped[str | None] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(30))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(GuidHex)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.systimestamp())
