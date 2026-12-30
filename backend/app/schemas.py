from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field

Role = Literal["OWNER", "CHEF", "PURCHASER", "COOK"]
Slot = Literal["BREAKFAST", "LUNCH", "DINNER"]
Weather = Literal["SUNNY", "CLOUDY", "RAINY"]
Category = Literal["STARTER", "SOUP", "MAIN", "SIDE", "DESSERT", "DRINK", "PREP"]
BaseUnit = Literal["KG", "L", "UNIT"]
RecipeUnit = Literal["G", "KG", "ML", "L", "UNIT"]
Reason = Literal["EXPIRED", "OVER_PREPPED", "ERROR", "STAFF_MEAL", "SUPPLIER_REJECT", "CUSTOMER_RETURN"]
Channel = Literal["DINE_IN", "WOLT", "BOLT_FOOD", "DELIVERY", "TAKEAWAY"]
RestaurantType = Literal["Cafe", "Casual Dining", "Fine Dining", "Food Stall", "Tea House"]
LocationZone = Literal["TOURIST", "BUSINESS", "MALL", "RESIDENTIAL"]
Money = Field(ge=0, le=9_999_999_999)


def _strip_required(v: Any) -> Any:
    if isinstance(v, str):
        v = v.strip()
        if not v:
            raise ValueError("Value cannot be empty or whitespace only.")
    return v


def validate_bcrypt_password(v: str) -> str:
    if len(v.encode("utf-8")) > 72:
        raise ValueError("Password exceeds 72-byte maximum length.")
    return v


TrimmedName = Annotated[str, BeforeValidator(_strip_required), Field(min_length=1, max_length=120)]
