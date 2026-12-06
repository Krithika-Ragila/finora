from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.registry import SPECIALISTS
from app.api import serializers as S
from app.api.schemas import BusinessUpdateIn
from app.config import get_settings
from app.database import get_db
from app.deps import BusinessContext, get_business_context, get_current_user
from app.models import Business, BusinessMember, Document, User
from app.services import storage
from app.services.audit import audit
from app.services.compliance import DEFAULT_DEADLINES

router = APIRouter(tags=["business"])

DEMO_NAME = "TrendWear Clothing (Demo)"


@router.get("/business")
def current_business(ctx: BusinessContext = Depends(get_business_context)):
    return S.business(ctx.business, ctx.role)


@router.patch("/business")
def update_business(body: BusinessUpdateIn, ctx: BusinessContext = Depends(get_business_context),
                    db: Session = Depends(get_db)):
    ctx.require_role("owner", "admin")
    biz = db.get(Business, ctx.business_id)
    changes = body.model_dump(exclude_unset=True, mode="json")
    for f in ("name", "industry", "gstin"):
        if f in changes:
            setattr(biz, f, changes[f])
    settings = dict(biz.settings or {})
    if "large_transaction_threshold" in changes:
        settings["large_transaction_threshold"] = changes["large_transaction_threshold"]
    if "compliance_deadlines" in changes:
        settings["compliance_deadlines"] = changes["compliance_deadlines"]
    if "disabled_agents" in changes:
        bad = [a for a in changes["disabled_agents"] or [] if a not in SPECIALISTS]
        if bad:
            raise HTTPException(422, f"Unknown agents: {', '.join(bad)}")
        settings["disabled_agents"] = changes["disabled_agents"]
    biz.settings = settings
    audit(db, "business_updated", ctx.actor, "Business settings updated", business_id=biz.id, user_id=ctx.user.id,
          details={"fields": sorted(changes)})
    db.commit()
    return S.business(biz, ctx.role)


@router.post("/demo/workspace", status_code=201)
def create_demo_workspace(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create (or reset) a separate, clearly labelled demo business with five sample invoice PDFs.

    Demo data lives in its own business, so it never mixes with the user's real records.
    """
    from app.demo.generate_invoices import BUYER, ensure_generated

    for m in db.scalars(select(BusinessMember).where(BusinessMember.user_id == user.id)).all():
        if m.business.is_demo and m.role == "owner":
            old_id = m.business.id
            db.delete(m.business)
            db.commit()
            shutil.rmtree(get_settings().upload_dir / old_id, ignore_errors=True)
    biz = Business(name=DEMO_NAME, industry="Clothing manufacturing (fictional demo)", gstin=BUYER[1], is_demo=True,
                   settings={"compliance_deadlines": DEFAULT_DEADLINES, "large_transaction_threshold": "100000.00"})
    db.add(biz)
    db.flush()
    db.add(BusinessMember(business_id=biz.id, user_id=user.id, role="owner"))
    for path in ensure_generated():
        data = path.read_bytes()
        pages = storage.validate_pdf_bytes(data, path.name)
        db.add(Document(business_id=biz.id, uploaded_by=user.id, original_filename=path.name,
                        storage_key=storage.save_file(biz.id, data), size_bytes=len(data),
                        sha256=storage.sha256_hex(data), page_count=pages))
    audit(db, "demo_workspace_created", f"user:{user.id}", "Demo workspace created with 5 sample invoices",
          business_id=biz.id, user_id=user.id)
    db.commit()
    return S.business(biz, "owner")
