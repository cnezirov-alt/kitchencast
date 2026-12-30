from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
import pyotp
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_session, set_context
from .models import User

ALGORITHM = "HS256"
MAX_LOGIN_FAILURES = 5
LOGIN_WINDOW_S = 300.0
_fail_lock = threading.Lock()
_failed_attempts: dict[str, list[float]] = defaultdict(list)


def _prune_failures(key: str, now: float) -> list[float]:
    cutoff = now - LOGIN_WINDOW_S
    if len(_failed_attempts) > 1000:
        expired = [k for k, ts in _failed_attempts.items() if not any(t >= cutoff for t in ts)]
        for k in expired:
            _failed_attempts.pop(k, None)
        while len(_failed_attempts) > 2000:
            _failed_attempts.pop(next(iter(_failed_attempts)), None)
    recent = [ts for ts in _failed_attempts.get(key, ()) if ts >= cutoff]
    if recent:
        _failed_attempts[key] = recent
    else:
        _failed_attempts.pop(key, None)
    return recent


def check_login_rate_limit(email: str) -> None:
    key = email.strip().lower()
    now = time.monotonic()
    with _fail_lock:
        recent = _prune_failures(key, now)
        if len(recent) >= MAX_LOGIN_FAILURES:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many failed sign-in attempts. Please wait a few minutes and try again.",
            )


def record_login_failure(email: str) -> None:
    key = email.strip().lower()
    now = time.monotonic()
    with _fail_lock:
        recent = _prune_failures(key, now)
        recent.append(now)
        _failed_attempts[key] = recent


def clear_login_failures(email: str) -> None:
    key = email.strip().lower()
    with _fail_lock:
        _failed_attempts.pop(key, None)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except ValueError:
        return False


def verify_totp(secret: str | None, code: str | None) -> bool:
    return bool(secret and code) and pyotp.TOTP(secret).verify(code.strip(), valid_window=1)


def create_token(user: User, totp_ok: bool) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    claims = {"sub": user.id, "ver": user.token_version, "totp": totp_ok, "iat": now,
              "exp": now + timedelta(hours=s.jwt_hours)}
    return jwt.encode(claims, s.jwt_secret, algorithm=ALGORITHM)


def set_session_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        s.cookie_name,
        token,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        max_age=s.jwt_hours * 3600,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.cookie_name, path="/", samesite="lax", secure=s.cookie_secure)


def _claims(request: Request) -> dict:
    s = get_settings()
    token = request.cookies.get(s.cookie_name)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in.")
    try:
        return jwt.decode(token, s.jwt_secret, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your session has expired. Please sign in again.")


def current_user(request: Request, db: Session = Depends(get_session)) -> User:
    claims = _claims(request)
    user = db.get(User, claims["sub"])
    if (user is None or not user.is_active or user.deleted_at is not None
            or claims.get("ver") != user.token_version):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in.")
    set_context(db, user.id, user.email, None)
    request.state.totp_ok = bool(claims.get("totp"))
    return user


def require_admin(request: Request, user: User = Depends(current_user)) -> User:
    if not user.is_admin or not request.state.totp_ok:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access with two-factor sign-in is required.")
    return user
