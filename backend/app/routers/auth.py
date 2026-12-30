from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import AuditLog, User
from ..schemas import TrimmedName, validate_bcrypt_password
from ..security import (check_login_rate_limit, clear_login_failures, clear_session_cookie, create_token,
                        current_user, hash_password, record_login_failure, set_session_cookie, verify_password,
                        verify_totp)

router = APIRouter(prefix="/api/auth", tags=["auth"])


EmailStr = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
PasswordStr = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(validate_bcrypt_password)]


class RegisterIn(BaseModel):
    email: str = EmailStr
    password: PasswordStr
    full_name: TrimmedName


class LoginIn(BaseModel):
    email: str = EmailStr
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = None


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: PasswordStr


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    is_admin: bool


def to_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, full_name=u.full_name, is_admin=u.is_admin)


def _audit(db: Session, user: User, action: str) -> None:
    db.add(AuditLog(actor_email=user.email, action=action, entity="USER", entity_id=user.id))


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
def register(body: RegisterIn, response: Response, db: Session = Depends(get_session)):
    email = body.email.strip().lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this e-mail already exists.")
    user = User(email=email, password_hash=hash_password(body.password), full_name=body.full_name)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this e-mail already exists.")
    _audit(db, user, "REGISTER")
    db.commit()
    set_session_cookie(response, create_token(user, totp_ok=False))
    return to_out(user)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, db: Session = Depends(get_session)):
    email = body.email.strip().lower()
    check_login_rate_limit(email)
    user = db.scalar(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None)))
    if user is None or not verify_password(body.password, user.password_hash):
        record_login_failure(email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong e-mail or password.")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated by an administrator.")
    totp_ok = False
    if user.is_admin:
        if not body.totp_code:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "totp_required")
        if not verify_totp(user.totp_secret, body.totp_code):
            record_login_failure(email)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "The authenticator code is not valid.")
        totp_ok = True
    clear_login_failures(email)
    _audit(db, user, "LOGIN")
    db.commit()
    set_session_cookie(response, create_token(user, totp_ok=totp_ok))
    return to_out(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(body: ChangePasswordIn, request: Request, response: Response,
                    user: User = Depends(current_user), db: Session = Depends(get_session)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    _audit(db, user, "CHANGE_PASSWORD")
    db.commit()
    set_session_cookie(response, create_token(user, totp_ok=bool(getattr(request.state, "totp_ok", False))))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, user: User = Depends(current_user), db: Session = Depends(get_session)):
    user.token_version += 1
    db.commit()
    clear_session_cookie(response)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return to_out(user)
