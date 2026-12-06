from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api import serializers as S
from app.config import get_settings
from app.database import get_db
from app.deps import BusinessContext, get_business_context
from app.models import Document
from app.services import storage
from app.services.audit import audit

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_FILES_PER_REQUEST = 20


def _get(db: Session, ctx: BusinessContext, doc_id: str) -> Document:
    doc = db.scalars(select(Document).where(Document.id == doc_id, Document.business_id == ctx.business_id)
                     .options(selectinload(Document.invoice))).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@router.post("", status_code=201)
async def upload(files: list[UploadFile] = File(...), ctx: BusinessContext = Depends(get_business_context),
                 db: Session = Depends(get_db)):
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(422, f"Upload at most {MAX_FILES_PER_REQUEST} files at a time")
    limit = get_settings().max_upload_mb * 1024 * 1024
    accepted, rejected = [], []
    for f in files:
        name = storage.sanitize_filename(f.filename or "document.pdf")
        data = await f.read(limit + 1)
        try:
            pages = storage.validate_pdf_bytes(data, name)
        except storage.UploadRejected as exc:
            rejected.append({"filename": name, "error": str(exc)})
            continue
        sha = storage.sha256_hex(data)
        dup = db.scalars(select(Document.id).where(Document.business_id == ctx.business_id, Document.sha256 == sha)).first()
        doc = Document(business_id=ctx.business_id, uploaded_by=ctx.user.id, original_filename=name,
                       storage_key=storage.save_file(ctx.business_id, data), size_bytes=len(data), sha256=sha,
                       page_count=pages)
        db.add(doc)
        db.flush()
        audit(db, "document_uploaded", ctx.actor, f"Uploaded {name}", business_id=ctx.business_id,
              user_id=ctx.user.id, entity_type="document", entity_id=doc.id,
              details={"size_bytes": len(data), "identical_to_existing": bool(dup)})
        accepted.append({**S.document(doc), "identical_file_exists": bool(dup)})
    db.commit()
    return {"accepted": accepted, "rejected": rejected}


@router.get("")
def list_documents(ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).where(Document.business_id == ctx.business_id)
                      .options(selectinload(Document.invoice)).order_by(Document.created_at.desc())).all()
    return [S.document(d) for d in docs]


@router.get("/{doc_id}")
def get_document(doc_id: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    return S.document(_get(db, ctx, doc_id), with_text=True)


@router.get("/{doc_id}/file")
def download(doc_id: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    doc = _get(db, ctx, doc_id)
    path = storage.file_path(ctx.business_id, doc.storage_key)
    if not path.exists():
        raise HTTPException(404, "Stored file is missing")
    return FileResponse(path, media_type="application/pdf", filename=doc.original_filename,
                        content_disposition_type="inline")


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: str, ctx: BusinessContext = Depends(get_business_context), db: Session = Depends(get_db)):
    ctx.require_role("owner", "admin")
    doc = _get(db, ctx, doc_id)
    if doc.status == "processing":
        raise HTTPException(409, "Document is being processed; try again when processing finishes")
    key, name = doc.storage_key, doc.original_filename
    if doc.invoice:
        db.delete(doc.invoice)
    db.delete(doc)
    audit(db, "document_deleted", ctx.actor, f"Deleted {name} and its extracted records",
          business_id=ctx.business_id, user_id=ctx.user.id, entity_type="document", entity_id=doc_id)
    db.commit()
    storage.delete_file(ctx.business_id, key)
