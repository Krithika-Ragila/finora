"""End-to-end hackathon scenario: TrendWear Clothing, five invoices, one instruction."""
from tests.conftest import DEMO_INSTRUCTION


def _run(client, h, instruction=DEMO_INSTRUCTION):
    r = client.post("/api/workflows", json={"instruction": instruction}, headers=h)
    assert r.status_code == 202, r.text
    return client.get(f"/api/workflows/{r.json()['id']}", headers=h).json()


def test_demo_scenario_end_to_end(client, demo):
    h = demo["headers"]
    wf = _run(client, h)

    # Plan: the Operations Manager selected every agent the instruction requires.
    assert wf["engine_mode"] == "rule-based"
    assert set(wf["selected_agents"]) == {"invoice_intelligence", "expense_manager", "anomaly_detection",
                                         "financial_analyst"}
    stages = {t["agent_key"]: t["stage"] for t in wf["tasks"]}
    assert stages["invoice_intelligence"] < stages["expense_manager"] == stages["anomaly_detection"] < stages["financial_analyst"]
    assert all(t["status"] == "completed" for t in wf["tasks"])

    # Paused for human approval of the suspected duplicate.
    assert wf["status"] == "awaiting_approval"
    pending = [a for a in wf["approvals"] if a["status"] == "pending"]
    assert [a["action_type"] for a in pending] == ["confirm_duplicate"]
    dup = pending[0]
    assert dup["payload"]["evidence"]["invoice_number_match"] and dup["payload"]["evidence"]["date_match"]
    assert dup["payload"]["evidence"]["identical_file"] is False

    # Real executions were recorded for each agent.
    agents_run = {x["agent_key"] for x in wf["executions"] if x["status"] == "completed"}
    assert {"operations_manager", "invoice_intelligence", "expense_manager", "anomaly_detection",
            "financial_analyst"} <= agents_run

    # Figures before the decision: duplicate only suspected.
    inv_out = next(x for x in wf["executions"] if x["agent_key"] == "invoice_intelligence")["output"]
    assert len(inv_out["processed"]) == 5 and inv_out["failed"] == []
    fa = next(x for x in wf["executions"] if x["agent_key"] == "financial_analyst")["output"]["summary"]
    assert fa["submitted_invoice_value"] == "66000.00"
    assert fa["suspected_duplicate_value"] == "25000.00"
    assert fa["distinct_invoice_value"] == "66000.00"  # not excluded until confirmed

    dash = client.get("/api/dashboard", headers=h).json()
    assert dash["pending_approvals"] == 1 and dash["suspected_duplicates"] == 1

    # Owner confirms the duplicate. The workflow resumes and finalizes.
    r = client.post(f"/api/approvals/{dup['id']}/decision", json={"decision": "approved", "comment": "Same invoice re-sent"}, headers=h)
    assert r.status_code == 200 and r.json()["workflow_resumed"] is True
    wf = client.get(f"/api/workflows/{wf['id']}", headers=h).json()
    assert wf["status"] == "completed"
    final = wf["result"]["financial_summary"]
    assert final["submitted_invoice_value"] == "66000.00"
    assert final["confirmed_duplicate_value"] == "25000.00"
    assert final["distinct_invoice_value"] == "41000.00"
    assert final["total_expenses"] == "41000.00"
    cats = {c["category"]: c["amount"] for c in final["category_breakdown"]}
    assert cats == {"raw_materials": "33000.00", "packaging": "5000.00", "transportation": "3000.00"}

    # Decision is persisted and cannot be repeated.
    again = client.post(f"/api/approvals/{dup['id']}/decision", json={"decision": "rejected"}, headers=h)
    assert again.status_code == 409

    # Report generated and downloadable as PDF and CSV.
    rid = wf["result"]["report_id"]
    pdf = client.get(f"/api/reports/{rid}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    csv = client.get(f"/api/reports/{rid}/csv", headers=h).text
    assert "distinct_invoice_value,41000.00" in csv and "DEMO DATA" in csv

    # Audit trail covers the lifecycle.
    events = {e["event_type"] for e in client.get("/api/audit-logs?limit=500", headers=h).json()["items"]}
    assert {"workflow_created", "workflow_planned", "agent_assigned", "agent_executed", "tool_call",
            "approval_requested", "approval_decided", "workflow_completed"} <= events


def test_rejecting_duplicate_keeps_both(client, demo):
    h = demo["headers"]
    wf = _run(client, h)
    dup = next(a for a in wf["approvals"] if a["action_type"] == "confirm_duplicate")
    client.post(f"/api/approvals/{dup['id']}/decision", json={"decision": "rejected"}, headers=h)
    wf = client.get(f"/api/workflows/{wf['id']}", headers=h).json()
    assert wf["status"] == "completed"
    assert wf["result"]["financial_summary"]["distinct_invoice_value"] == "66000.00"
    inv = client.get(f"/api/invoices/{dup['invoice_id']}", headers=h).json()
    assert inv["duplicate_status"] == "not_duplicate"


def test_follow_up_instructions(client, demo):
    h = demo["headers"]
    wf = _run(client, h)
    dup = next(a for a in wf["approvals"] if a["action_type"] == "confirm_duplicate")
    client.post(f"/api/approvals/{dup['id']}/decision", json={"decision": "approved"}, headers=h)

    wf2 = _run(client, h, "Find overdue payments")
    assert wf2["selected_agents"] == ["payment_tracking"] and wf2["status"] == "completed"
    out = next(x for x in wf2["executions"] if x["agent_key"] == "payment_tracking")["output"]
    overdue = [i for i in out["outstanding"]["items"] if i["status"] == "overdue"]
    # XYZ Threads was due 2026-11-15; depends on today's date, so only assert consistency.
    assert out["overdue_count"] == len(overdue)
    assert all(i["duplicate_status"] != "confirmed" for i in out["outstanding"]["items"])

    wf3 = _run(client, h, "Check which documents are missing")
    assert wf3["selected_agents"] == ["compliance_assistant"]
    comp = next(x for x in wf3["executions"] if x["agent_key"] == "compliance_assistant")["output"]
    metro = next(i for i in comp["checklist"]["invoices"] if i["vendor"] == "Metro Logistics")
    assert "Payment due date" in metro["missing"]

    wf4 = _run(client, h, "Find possible duplicate invoices")
    an = next(x for x in wf4["executions"] if x["agent_key"] == "anomaly_detection")["output"]
    assert an["findings"] == []  # already decided pairs are not re-flagged

    wf5 = _run(client, h, "Tell me a joke about cats")
    assert wf5["status"] == "completed" and wf5["selected_agents"] == []
    assert wf5["plan"]["understood"] is False


def test_concurrent_workflow_blocked_and_validation(client, demo):
    h = demo["headers"]
    assert client.post("/api/workflows", json={"instruction": "  "}, headers=h).status_code == 422
    from app.database import SessionLocal
    from app.models import Workflow

    db = SessionLocal()
    db.add(Workflow(business_id=demo["business_id"], instruction="x", status="running"))
    db.commit()
    db.close()
    assert client.post("/api/workflows", json={"instruction": "Find overdue payments"}, headers=h).status_code == 409
