"""Generate the five fictional TrendWear Clothing demo invoices as real PDFs.

All vendors, GSTINs and amounts are fictional DEMO DATA. Run:
    python -m app.demo.generate_invoices
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import fitz

OUT_DIR = Path(__file__).resolve().parents[2] / "sample_data" / "invoices"
BUYER = ("TrendWear Clothing (Demo)", "27AAKCT0000D1Z1", "Plot 14, Demo Industrial Estate, Surat")
C = Decimal("0.01")

INVOICES = [
    {"file": "01_abc_fabrics_INV1042.pdf", "vendor": "ABC Fabrics Pvt Ltd", "gstin": "24AABCA1111F1Z5",
     "addr": "Ring Road Textile Market, Surat (fictional)", "number": "ABC/2026/1042", "date": "18-11-2026",
     "due": "18-12-2026", "rate": Decimal("5"),
     "items": [("Cotton twill fabric", "5208", 40, "380.00"), ("Denim fabric", "5209", 24, "358.73")]},
    {"file": "02_xyz_threads_5531.pdf", "vendor": "XYZ Threads", "gstin": "24AAEFX2222G1Z2",
     "addr": "Udhna Udyog Nagar, Surat (fictional)", "number": "XYZT-5531", "date": "05-11-2026",
     "due": "15-11-2026", "rate": Decimal("12"),
     "items": [("Polyester thread cones", "5401", 100, "48.00"), ("Elastic tape rolls lot", "5604", 1, "2342.86")]},
    {"file": "03_packpro_88217.pdf", "vendor": "PackPro Solutions", "gstin": "24AAHCP3333H1Z9",
     "addr": "Sachin GIDC, Surat (fictional)", "number": "PP-88217", "date": "19-11-2026",
     "due": "04-12-2026", "rate": Decimal("18"),
     "items": [("Corrugated cartons", "4819", 200, "14.50"), ("Poly garment bags", "3923", 500, "2.10"),
               ("Hang tags printed lot", "4821", 1, "287.28")]},
    {"file": "04_metro_logistics_0907.pdf", "vendor": "Metro Logistics", "gstin": "24AAJFM4444J1Z6",
     "addr": "Kadodara Transport Nagar, Surat (fictional)", "number": "ML-2026-0907", "date": "20-11-2026",
     "due": None, "rate": Decimal("5"),
     "items": [("Freight charges Surat to Mumbai", "9965", 1, "2500.00"), ("Loading charges", "9967", 1, "357.14")]},
    {"file": "05_abc_fabrics_INV1042_resent.pdf", "vendor": "ABC Fabrics Pvt Ltd", "gstin": "24AABCA1111F1Z5",
     "addr": "Ring Road Textile Market, Surat (fictional)", "number": "ABC/2026/1042", "date": "18-11-2026",
     "due": "18-12-2026", "rate": Decimal("5"), "note": "Copy re-sent by email on 21-11-2026",
     "items": [("Cotton twill fabric", "5208", 40, "380.00"), ("Denim fabric", "5209", 24, "358.73")]},
]


def _fmt(v: Decimal) -> str:
    return f"{v:,.2f}"


def render(spec: dict) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 60

    def text(x, s, size=10, font="helv"):
        page.insert_text((x, y), s, fontsize=size, fontname=font)

    text(50, spec["vendor"], 16, "hebo")
    y += 18
    text(50, spec["addr"], 9)
    y += 14
    text(50, f"GSTIN: {spec['gstin']}", 9)
    text(420, "TAX INVOICE", 13, "hebo")
    y += 34
    text(50, f"Invoice No: {spec['number']}")
    text(330, f"Invoice Date: {spec['date']}")
    y += 16
    if spec["due"]:
        text(330, f"Due Date: {spec['due']}")
    y += 26
    text(50, f"Bill To: {BUYER[0]}", 10, "hebo")
    y += 14
    text(50, BUYER[2], 9)
    y += 14
    text(50, f"Buyer GSTIN: {BUYER[1]}", 9)
    y += 30
    cols = [50, 75, 300, 360, 420, 500]
    page.draw_line((50, y - 12), (545, y - 12))
    for x, h in zip(cols, ["#", "Description", "HSN", "Qty", "Rate", "Amount"]):
        text(x, h, 10, "hebo")
    y += 6
    page.draw_line((50, y), (545, y))
    y += 18
    taxable = Decimal("0.00")
    for i, (desc, hsn, qty, rate) in enumerate(spec["items"], 1):
        amt = (Decimal(qty) * Decimal(rate)).quantize(C, ROUND_HALF_UP)
        taxable += amt
        for x, v in zip(cols, [str(i), desc, hsn, str(qty), _fmt(Decimal(rate)), _fmt(amt)]):
            text(x, v)
        y += 18
    page.draw_line((50, y - 8), (545, y - 8))
    half = spec["rate"] / 2
    cgst = (taxable * half / 100).quantize(C, ROUND_HALF_UP)
    total = taxable + cgst * 2
    y += 10
    for label, val in [("Taxable Value", taxable), (f"CGST @ {half}%", cgst), (f"SGST @ {half}%", cgst),
                       ("Grand Total INR", total)]:
        text(330, label, 10, "hebo" if "Grand" in label else "helv")
        text(470, _fmt(val), 10, "hebo" if "Grand" in label else "helv")
        y += 18
    y += 20
    text(50, "Payment terms: bank transfer to the account on record.", 9)
    if spec.get("note"):
        y += 14
        text(50, spec["note"], 9)
    page.insert_text((50, 800), "SAMPLE INVOICE FOR FINORA DEMO. FICTIONAL DATA, NOT A REAL TAX DOCUMENT.",
                     fontsize=8, fontname="helv", color=(0.45, 0.45, 0.45))
    data = doc.tobytes()
    doc.close()
    return data


def generate(out_dir: Path = OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for spec in INVOICES:
        p = out_dir / spec["file"]
        p.write_bytes(render(spec))
        paths.append(p)
    return paths


def ensure_generated() -> list[Path]:
    paths = [OUT_DIR / s["file"] for s in INVOICES]
    if not all(p.exists() for p in paths):
        return generate()
    return paths


if __name__ == "__main__":
    for p in generate():
        print(p)
