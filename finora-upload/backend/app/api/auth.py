from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import serializers as S
from app.api.schemas import LoginIn, RegisterIn
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models import Business, BusinessMember, User
from app.security import create_access_token, hash_password, verify_password
from app.services.audit import audit
from app.services.compliance import DEFAULT_DEADLINES
from app.services.rate_limit import client_key, limiter

router = APIRouter(prefix="/auth", tags=["auth"])
_DUMMY_HASH = hash_password("timing-equalizer-0")


def _me(db: Session, user: User) -> dict:
    members = db.scalars(select(BusinessMember).where(BusinessMember.user_id == user.id)
                         .order_by(BusinessMember.created_at)).all()
    return {"user": S.user(user), "businesses": [S.business(m.business, m.role) for m in members]}


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(client_key(request, "register"), get_settings().rate_limit_auth_per_minute)
    email = body.email.lower()
    if db.scalars(select(User).where(func.lower(User.email) == email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    user = User(email=email, full_name=body.full_name, password_hash=hash_password(body.password))
    biz = Business(name=body.business_name, industry=body.industry,
                   settings={"compliance_deadlines": DEFAULT_DEADLINES, "large_transaction_threshold": "100000.00"})
    db.add_all([user, biz])
    db.flush()
    db.add(BusinessMember(business_id=biz.id, user_id=user.id, role="owner"))
    audit(db, "user_registered", f"user:{user.id}", "Account and business created", business_id=biz.id, user_id=user.id)
    db.commit()
    return {"access_token": create_access_token(user.id), "token_type": "bearer", **_me(db, user)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(client_key(request, "login"), get_settings().rate_limit_auth_per_minute)
    user = db.scalars(select(User).where(func.lower(User.email) == body.email.lower())).first()
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        audit(db, "login_failed", "anonymous", "Failed login attempt", details={"email_domain": body.email.split("@")[-1]})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    audit(db, "user_login", f"user:{user.id}", "Signed in", user_id=user.id)
    db.commit()
    return {"access_token": create_access_token(user.id), "token_type": "bearer", **_me(db, user)}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _me(db, user)


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # JWTs are stateless; the client discards the token. The event is still audited.
    audit(db, "user_logout", f"user:{user.id}", "Signed out", user_id=user.id)
    db.commit()
    return {"ok": True}
