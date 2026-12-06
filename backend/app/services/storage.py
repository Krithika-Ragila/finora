"""Tenant-partitioned file storage. Paths are always server generated."""
from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path

import fitz  # PyMuPDF

from app.config import get_settings

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")


class UploadRejected(ValueError):
    pass


def sanitize_filename(name: str) -> str:
    base = Path(name or "document.pdf").name
    cleaned = _SAFE_NAME.sub("_", base).strip() or "document.pdf"
    return cleaned[:200]


def validate_pdf_bytes(data: bytes, filename: str) -> int:
    """Validate an uploaded PDF and return its page count. Raises UploadRejected."""
    s = get_settings()
    if not filename.lower().endswith(".pdf"):
        raise UploadRejected("Only PDF files are accepted.")
    if len(data) == 0:
        raise UploadRejected("The file is empty.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise UploadRejected(f"File exceeds the {s.max_upload_mb} MB limit.")
    if not data.startswith(b"%PDF-"):
        raise UploadRejected("The file is not a valid PDF (missing PDF header).")
    try:
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise UploadRejected("Password-protected PDFs are not supported.")
            pages = pdf.page_count
    except UploadRejected:
        raise
    except Exception as exc:  # corrupted file
        raise UploadRejected(f"The PDF could not be opened: {exc.__class__.__name__}.") from exc
    if pages == 0:
        raise UploadRejected("The PDF has no pages.")
    if pages > s.max_pdf_pages:
        raise UploadRejected(f"PDFs are limited to {s.max_pdf_pages} pages.")
    return pages


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _business_dir(business_id: str) -> Path:
    # business_id is a server-side UUID; validate anyway to make path traversal impossible.
    uuid.UUID(business_id)
    d = get_settings().upload_dir / business_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_file(business_id: str, data: bytes) -> str:
    key = f"{uuid.uuid4().hex}.pdf"
    (_business_dir(business_id) / key).write_bytes(data)
    return key


def file_path(business_id: str, storage_key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}\.pdf", storage_key):
        raise ValueError("Invalid storage key")
    return _business_dir(business_id) / storage_key


def delete_file(business_id: str, storage_key: str) -> None:
    try:
        file_path(business_id, storage_key).unlink(missing_ok=True)
    except ValueError:
        pass
