from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Dish, Membership, Restaurant

TIER_SPECS = {
    "STARTER": {"price_azn": 99, "max_dishes": 40, "max_members": 5, "sub_recipes": False, "hq": False},
    "PRO": {"price_azn": 149, "max_dishes": 150, "max_members": 20, "sub_recipes": True, "hq": False},
    "CHAIN": {"price_azn": 119, "max_dishes": 9999, "max_members": 9999, "sub_recipes": True, "hq": True},
}


def spec_for(tier: str) -> dict:
    return TIER_SPECS.get(tier, TIER_SPECS["STARTER"])


def tier_summary(db: Session, r: Restaurant) -> dict:
    sp = spec_for(r.plan_tier)
    active_dishes = db.scalar(
        select(func.count()).select_from(Dish).where(
            Dish.restaurant_id == r.id, Dish.is_active == 1, Dish.category != "PREP"
        )
    ) or 0
    member_count = db.scalar(
        select(func.count()).select_from(Membership).where(Membership.restaurant_id == r.id)
    ) or 0
    return {
        "tier": r.plan_tier,
        "price_azn": sp["price_azn"],
        "max_dishes": sp["max_dishes"],
        "max_members": sp["max_members"],
        "active_dishes": int(active_dishes),
        "member_count": int(member_count),
        "sub_recipes": sp["sub_recipes"],
        "hq": sp["hq"],
    }


def check_dish_allowed(db: Session, r: Restaurant, category: str, activating: bool) -> None:
    sp = spec_for(r.plan_tier)
    if category == "PREP":
        if not sp["sub_recipes"]:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Sub-recipes require the Pro or Chain plan.",
            )
        return
    if activating:
        active_dishes = db.scalar(
            select(func.count()).select_from(Dish).where(
                Dish.restaurant_id == r.id, Dish.is_active == 1, Dish.category != "PREP"
            )
        ) or 0
        if active_dishes >= sp["max_dishes"]:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                f"Your {r.plan_tier} plan allows up to {sp['max_dishes']} active dishes. Upgrade to add more.",
            )


def check_member_allowed(db: Session, r: Restaurant) -> None:
    sp = spec_for(r.plan_tier)
    count = db.scalar(
        select(func.count()).select_from(Membership).where(Membership.restaurant_id == r.id)
    ) or 0
    if count >= sp["max_members"]:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Your {r.plan_tier} plan allows up to {sp['max_members']} team members. Upgrade to invite more.",
        )
