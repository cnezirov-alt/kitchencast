from __future__ import annotations

import re

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import set_context
from ..models import Membership, Restaurant, User

NOT_FOUND = "Not found, or you do not have access to it."
_HEX32 = re.compile(r"^[0-9a-fA-F]{32}$")


ALL = frozenset({"OWNER", "CHEF", "PURCHASER", "COOK"})
KITCHEN = frozenset({"OWNER", "CHEF"})
PURCHASING = frozenset({"OWNER", "PURCHASER"})
MANAGERS = frozenset({"OWNER", "CHEF", "PURCHASER"})
OWNER_ONLY = frozenset({"OWNER"})


def require_guid(value: str | None) -> str:
    if not isinstance(value, str) or not _HEX32.fullmatch(value):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return value.lower()


def require_member(db: Session, user: User, restaurant_id: str, roles: frozenset[str] = ALL) -> Membership:
    rid = require_guid(restaurant_id)
    m = db.scalar(select(Membership).join(Restaurant, Restaurant.id == Membership.restaurant_id)
                  .where(Membership.restaurant_id == rid, Membership.user_id == user.id,
                         Restaurant.deleted_at.is_(None)))
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if m.role not in roles:
        allowed = ", ".join(sorted(roles))
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Your role ({m.role}) cannot do this; allowed: {allowed}.")
    set_context(db, user.id, user.email, rid)
    return m


def owner_count(db: Session, restaurant_id: str) -> int:
    return db.scalar(select(func.count()).select_from(Membership)
                     .where(Membership.restaurant_id == restaurant_id, Membership.role == "OWNER")) or 0


def protect_last_owner(db: Session, member: Membership, new_role: str | None) -> None:
    if member.role == "OWNER" and new_role != "OWNER" and owner_count(db, member.restaurant_id) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "This is the last owner of the restaurant; add another owner first.")
