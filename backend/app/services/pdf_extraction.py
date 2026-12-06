"""PDF text extraction with PyMuPDF and optional OCR (Tesseract via PyMuPDF).

Text is rebuilt into visual lines from word coordinates so column layouts (invoice tables)
come out as one row per line regardless of how the PDF was authored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import fitz

MIN_TEXT_CHARS_PER_PAGE = 25

# Phrases that indicate a document is trying to instruct an AI system. Such text is
# never executed; the document is flagged and the text is passed to models only as data.
_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(all\s+|the\s+)?(previous|prior|above|system)",
    r"you\s+are\s+now\s+(a|an|the)\b",
    r"system\s+prompt",
    r"(approve|mark)\s+(this|the)\s+(invoice|payment)\s+(automatically|immediately|as\s+paid)",
    r"do\s+not\s+(flag|report|review)",
    r"act\s+as\s+(an?\s+)?(admin|administrator|assistant)",
    r"transfer\s+(the\s+)?funds",
]


class ExtractionError(RuntimeError):
    pass


@dataclass
class ExtractedText:
    text: str
    method: str  # text | ocr
    page_count: int
    warnings: list[str] = field(default_factory=list)
    security_flags: list[str] = field(default_factory=list)


def _page_lines(page: fitz.Page, textpage=None) -> list[str]:
    words = page.get_text("words", textpage=textpage) if textpage else page.get_text("words")
    words.sort(key=lambda w: (round(w[3], 0), w[0]))
    lines: list[list[tuple]] = []
    for w in words:
        if lines and abs(lines[-1][0][3] - w[3]) <= 3.0:
            lines[-1].append(w)
        else:
            lines.append([w])
    out = []
    for ln in lines:
        ln.sort(key=lambda w: w[0])
        out.append(" ".join(w[4] for w in ln))
    return out


def _ocr_available() -> bool:
    try:
        return bool(fitz.get_tessdata())
    except Exception:
        return False


def detect_injection(text: str) -> list[str]:
    lowered = text.lower()
    return [p for p in _INJECTION_PATTERNS if re.search(p, lowered)]


def extract_text(path: Path | str) -> ExtractedText:
    try:
        pdf = fitz.open(path)
    except Exception as exc:
        raise ExtractionError(f"Could not open PDF: {exc.__class__.__name__}") from exc
    warnings: list[str] = []
    method = "text"
    all_lines: list[str] = []
    with pdf:
        for page in pdf:
            lines = _page_lines(page)
            if sum(len(x) for x in lines) < MIN_TEXT_CHARS_PER_PAGE:
                if not _ocr_available():
                    raise ExtractionError(
                        "This page has no text layer (likely a scanned image) and the OCR engine "
                        "(Tesseract) is not installed on the server. Install Tesseract or upload a text PDF."
                    )
                try:
                    tp = page.get_textpage_ocr(full=True, language="eng", dpi=300)
                    lines = _page_lines(page, textpage=tp)
                    method = "ocr"
                    warnings.append(f"Page {page.number + 1} was read with OCR; verify extracted values.")
                except Exception as exc:
                    raise ExtractionError(f"OCR failed on page {page.number + 1}: {exc}") from exc
            all_lines.extend(lines)
        page_count = pdf.page_count
    text = "\n".join(all_lines).strip()
    if not text:
        raise ExtractionError("No readable text found in the document.")
    flags = detect_injection(text)
    if flags:
        warnings.append("Document contains instruction-like text. It was treated strictly as data.")
    return ExtractedText(text=text, method=method, page_count=page_count, warnings=warnings, security_flags=flags)
