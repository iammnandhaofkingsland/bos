"""Phone + OTP login, JWT access tokens, rotating refresh tokens, role checks."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.models import Business, Membership, User

bearer = HTTPBearer(auto_error=False)
ALGO = "HS256"

ROLE_ACTIONS: dict[str, set[str]] = {
    "owner": {"*"},
    "manager": {"*"},
    "staff": {"sale", "payment_in", "stock_adjust", "expense", "query"},
    "salesman": {"order", "sale", "payment_in", "query"},
    "supervisor": {"production", "stock_adjust", "query"},
    "driver": {"shipment", "query"},
}


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise HTTPException(422, "Enter a valid 10-digit Indian mobile number")
    return digits


def otp_hash(phone: str, code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def new_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def make_access_token(user: User) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.id), "phone": user.phone, "iat": now, "exp": now + timedelta(minutes=s.jwt_access_minutes),
               "typ": "access"}
    return jwt.encode(payload, s.jwt_secret, algorithm=ALGO)


def make_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def hash_refresh(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                       session: AsyncSession = Depends(get_session)) -> User:
    if not cred:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required")
    try:
        data = jwt.decode(cred.credentials, get_settings().jwt_secret, algorithms=[ALGO])
        if data.get("typ") != "access":
            raise jwt.InvalidTokenError("wrong token type")
        uid = uuid.UUID(data["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again") from None
    user = await session.get(User, uid)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found")
    return user


class BusinessCtx:
    def __init__(self, user: User, business: Business, role: str) -> None:
        self.user, self.business, self.role = user, business, role

    def can(self, action_type: str) -> bool:
        allowed = ROLE_ACTIONS.get(self.role, set())
        return "*" in allowed or action_type in allowed


async def business_ctx(x_business_id: str | None = Header(default=None, alias="X-Business-Id"),
                       user: User = Depends(current_user),
                       session: AsyncSession = Depends(get_session)) -> BusinessCtx:
    if not x_business_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "X-Business-Id header is required")
    try:
        bid = uuid.UUID(x_business_id)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid business id") from None
    row = (await session.execute(
        select(Membership, Business).join(Business, Business.id == Membership.business_id)
        .where(Membership.user_id == user.id, Membership.business_id == bid)
    )).first()
    if not row:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access to this business")
    m, b = row
    return BusinessCtx(user, b, m.role)


def require_manager(ctx: BusinessCtx = Depends(business_ctx)) -> BusinessCtx:
    if ctx.role not in ("owner", "manager"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owner or a manager can do this")
    return ctx
