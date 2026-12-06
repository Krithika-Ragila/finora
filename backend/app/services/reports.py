"""Render stored report snapshots to PDF (PyMuPDF Story) and CSV.

Verified figures (deterministic calculations from records) are printed separately from
AI-generated or rule-generated observations.
"""
from __future__ import annotations

import csv
import html
import io

import fitz

from app.models import Business, Report


def _e(v) -> str:
    return html.escape("" if v is None else str(v))


def _table(headers: list[str], rows: list[list]) -> str:
    th = "".join(f"<th>{_e(h)}</th>" for h in headers)
    trs = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{trs}</table>" if rows else "<p class='muted'>No records.</p>"


def report_sections(rep: Report) -> dict:
    snap = rep.snapshot
    summary = snap["verified"]["summary"]
    outstanding = snap["verified"]["outstanding"]
    outputs = snap.get("agent_outputs", {})
    invoices = (outputs.get("invoice_intelligence") or {}).get("processed", [])
    anomalies = (outputs.get("anomaly_detection") or {}).get("findings", [])
    insights = (outputs.get("financial_analyst") or {}).get("insights", [])
    return {"snap": snap, "summary": summary, "outstanding": outstanding, "invoices": invoices,
            "anomalies": anomalies, "insights": insights, "expenses": (outputs.get("expense_manager") or {}).get("categorized", [])}


def render_pdf(rep: Report, business: Business) -> bytes:
    s = report_sections(rep)
    sm = s["summary"]
    demo = " (DEMO DATA, fictional business)" if business.is_demo else ""
    body = f"""
    <h1>Finora financial report</h1>
    <p class='muted'>{_e(business.name)}{demo} | {_e(rep.title)} | Generated {_e(s['snap']['generated_at'][:19])} UTC | Engine: {_e(s['snap'].get('engine'))}</p>
    <h2>Verified figures</h2>
    <p class='muted'>Computed deterministically from recorded transactions and invoices.</p>
    {_table(["Measure", "INR"], [
        ["Total income", sm['total_income']], ["Total expenses (included)", sm['total_expenses']], ["Net", sm['net']],
        ["Submitted invoice value", sm['submitted_invoice_value']],
        ["Confirmed duplicates (excluded)", sm['confirmed_duplicate_value']],
        ["Suspected duplicates (unconfirmed)", sm['suspected_duplicate_value']],
        ["Distinct invoice value", sm['distinct_invoice_value']],
    ])}
    <h2>Expenses by category</h2>
    {_table(["Category", "INR", "Share %", "Count"], [[c['label'], c['amount'], c['share_pct'], c['count']] for c in sm['category_breakdown']])}
    <h2>Invoices processed in this workflow</h2>
    {_table(["File", "Invoice no.", "Vendor", "Total", "Review"], [[i['filename'], i['invoice_number'], i['vendor_name'], i['total_amount'], 'Needs review' if i['needs_review'] else 'OK'] for i in s['invoices']])}
    <h2>Detected anomalies</h2>
    {_table(["Type", "Severity", "Status", "Explanation"], [[a['anomaly_type'], a['severity'], a['status'], a['explanation']] for a in s['anomalies']])}
    <h2>Outstanding payments (as of {_e(s['outstanding']['as_of'])})</h2>
    {_table(["Party", "Invoice no.", "Outstanding", "Due", "Status"], [[o['party'], o['invoice_number'], o['outstanding'], o['due_date'] or 'Not stated', o['status']] for o in s['outstanding']['items'] if o['status'] != 'paid'])}
    <h2>Owner decisions</h2>
    {_table(["Request", "Agent", "Decision"], [[a['title'], a['requesting_agent'], a['status']] for a in s['snap'].get('approvals', [])])}
    <h2>Observations (not verified figures)</h2>
    <p class='muted'>Rule observations are generated from the verified figures by fixed templates. AI observations are written by a language model and filtered so that every number matches a verified figure. Neither is accounting advice.</p>
    {''.join(f"<p>[{'AI observation' if i['source']=='ai_observation' else 'Rule observation'}] {_e(i['text'])}</p>" for i in s['insights']) or "<p class='muted'>None.</p>"}
    <p class='muted'>Finora provides decision support only. Verify all figures before using them for accounting, tax or legal purposes.</p>
    """
    css = ("body{font-family:sans-serif;font-size:9pt;color:#101B2B} h1{font-size:16pt} h2{font-size:11pt;margin-top:12pt}"
           " table{border-collapse:collapse;width:100%} th{background-color:#17263A;color:#FFFFFF;text-align:left;padding:3pt}"
           " td{border-bottom:1px solid #DDDDDD;padding:3pt} .muted{color:#666666;font-size:8pt}")
    story = fitz.Story(html=f"<html><body>{body}</body></html>", user_css=css)
    buf = io.BytesIO()
    writer = fitz.DocumentWriter(buf)
    rect = fitz.paper_rect("a4")
    where = rect + (40, 40, -40, -40)
    more = True
    while more:
        dev = writer.begin_page(rect)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def render_csv(rep: Report, business: Business) -> str:
    s = report_sections(rep)
    sm = s["summary"]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Finora report", rep.title, business.name + (" (DEMO DATA)" if business.is_demo else "")])
    w.writerow(["section", "label", "value_inr", "detail", "data_type"])
    for k in ["total_income", "total_expenses", "net", "submitted_invoice_value", "confirmed_duplicate_value",
              "suspected_duplicate_value", "distinct_invoice_value"]:
        w.writerow(["summary", k, sm[k], "", "verified"])
    for c in sm["category_breakdown"]:
        w.writerow(["category", c["label"], c["amount"], f"{c['share_pct']}% of {c['count']} expense(s)", "verified"])
    for e in s["expenses"]:
        w.writerow(["expense", e["vendor_name"], e["amount"], f"{e['category']} (confidence {e['confidence']})", "verified"])
    for i in s["invoices"]:
        w.writerow(["invoice", i["invoice_number"], i["total_amount"], f"{i['vendor_name']} | {i['filename']}", "verified"])
    for a in s["anomalies"]:
        w.writerow(["anomaly", a["anomaly_type"], "", f"{a['severity']} | {a['status']} | {a['explanation']}", "rule_finding"])
    for o in s["outstanding"]["items"]:
        if o["status"] != "paid":
            w.writerow(["outstanding", o["party"], o["outstanding"], f"{o['invoice_number']} due {o['due_date']} {o['status']}", "verified"])
    for i in s["insights"]:
        w.writerow(["observation", "", "", i["text"], i["source"]])
    return out.getvalue()
