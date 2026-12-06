"""Request dependencies: authentication and business (tenant) context.

The active business is chosen with the ``X-Business-Id`` header and is always verified
against the caller's memberships on the server. Routes receive a ``BusinessContext`` and
must scope every query with ``ctx.business_id``.
"""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Business, BusinessMember, User
from app.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user_id = decode_access_token(creds.credentials)
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")
    return user


@dataclass
class BusinessContext:
    user: User
    business: Business
    role: str

    @property
    def business_id(self) -> str:
        return self.business.id

    @property
    def actor(self) -> str:
        return f"user:{self.user.id}"

    def require_role(self, *roles: str) -> None:
        if self.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role does not permit this action")


def get_business_context(
    x_business_id: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessContext:
    q = select(BusinessMember).where(BusinessMember.user_id == user.id)
    if x_business_id:
        q = q.where(BusinessMember.business_id == x_business_id)
    membership = db.scalars(q.order_by(BusinessMember.created_at)).first()
    if membership is None:
        # Same response whether the business exists or not: no tenant enumeration.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this business")
    return BusinessContext(user=user, business=membership.business, role=membership.role)
