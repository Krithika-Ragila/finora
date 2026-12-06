"""Agent execution: retries, failure handling, permissions, live-mode (fake LLM) safeguards."""
import pytest

from tests.conftest import DEMO_INSTRUCTION


def test_agent_failure_is_retried_and_reported(client, demo, monkeypatch):
    from app.agents import specialists
    from app.config import get_settings

    calls = {"n": 0}

    def broken(gw, llm, state):
        calls["n"] += 1
        raise RuntimeError("simulated outage")

    monkeypatch.setitem(specialists.SPECIALIST_FUNCS, "payment_tracking", broken)
    h = demo["headers"]
    r = client.post("/api/workflows", json={"instruction": "Find overdue payments"}, headers=h)
    wf = client.get(f"/api/workflows/{r.json()['id']}", headers=h).json()
    attempts = [x for x in wf["executions"] if x["agent_key"] == "payment_tracking"]
    assert calls["n"] == get_settings().agent_max_retries + 1 == len(attempts)
    assert all(x["status"] == "failed" and "simulated outage" in x["error"] for x in attempts)
    assert wf["tasks"][0]["status"] == "failed"
    assert wf["status"] == "completed" and "simulated outage" in wf["error"]  # honest: completed with failure
    assert any(not c["passed"] for c in wf["validation"]["checks"])


def test_tool_permissions_enforced(client, demo):
    from app.agents.tools import ToolGateway, ToolPermissionError
    from app.database import SessionLocal
    from app.models import AuditLog, Workflow

    db = SessionLocal()
    wf = Workflow(business_id=demo["business_id"], instruction="x")
    db.add(wf)
    db.commit()
    gw = ToolGateway(db, "financial_analyst", demo["business_id"], wf.id)
    with pytest.raises(ToolPermissionError):
        gw.call("approvals.request", action_type="x", title="x", reason="x", risk_explanation="x")
    with pytest.raises(ToolPermissionError):
        gw.call("os.system", cmd="rm -rf /")
    assert db.query(AuditLog).filter_by(event_type="permission_denied").count() == 2
    db.close()


class FakeLLM:
    """Simulates a misbehaving model: proposes invented values and ungrounded insights."""
    engine_label = "llm:fake:test"

    def structured(self, task, content, schema):
        name = schema.__name__
        if name == "LLMPlanProposal":
            return schema(intent_summary="Process and report", agents=["invoice_intelligence", "financial_analyst"])
        if name == "LLMInvoiceExtraction":
            return schema(invoice_number=None, vendor_name=None, total_amount="99999.00", due_date="2027-01-01")
        if name == "LLMCategory":
            return schema(category="utilities", confidence=0.99, rationale="guess")
        if name == "LLMInsights":
            return schema(insights=["Invoices total INR 66,000.00.", "Profit will grow 300% next year."])
        if name == "LLMExplanation":
            return schema(explanation="Matching number, date and amount.")
        raise AssertionError(name)


def test_live_mode_llm_cannot_override_verified_data(client, demo, monkeypatch):
    import app.agents.specialists as sp
    import app.orchestration.graph as g

    monkeypatch.setattr(g, "get_llm", lambda: FakeLLM())
    h = demo["headers"]
    r = client.post("/api/workflows", json={"instruction": DEMO_INSTRUCTION}, headers=h)
    wf = client.get(f"/api/workflows/{r.json()['id']}", headers=h).json()
    # Dependencies enforced by code even though the model omitted them.
    assert {"expense_manager", "anomaly_detection"} <= set(wf["selected_agents"])
    invoices = client.get("/api/invoices", headers=h).json()
    assert all(i["total_amount"] != "99999.00" for i in invoices)  # ungrounded value rejected
    # Strong keyword evidence disagreeing with the model is flagged for review, not silently replaced.
    cats = client.get("/api/expenses", headers=h).json()["items"]
    assert all(c["category"] != "utilities" for c in cats)
    assert any(a["action_type"] == "confirm_category" for a in wf["approvals"])
    fa = next(x for x in wf["executions"] if x["agent_key"] == "financial_analyst")["output"]
    ai = [i["text"] for i in fa["insights"] if i["source"] == "ai_observation"]
    assert ai == ["Invoices total INR 66,000.00."] and fa["dropped_insights"] == 1
    assert sp  # module imported for monkeypatch clarity

    # After the owner confirms the duplicate, the pre-decision AI text must not reach the report.
    for a in wf["approvals"]:
        client.post(f"/api/approvals/{a['id']}/decision", json={"decision": "approved"}, headers=h)
    wf = client.get(f"/api/workflows/{wf['id']}", headers=h).json()
    assert wf["status"] == "completed"
    assert any("left out of the report" in line for line in wf["result"]["summary_lines"])
    report = client.get(f"/api/reports/{wf['result']['report_id']}", headers=h).json()
    insights = report["snapshot"]["agent_outputs"]["financial_analyst"]["insights"]
    assert insights and all(i["source"] == "rule_observation" for i in insights)


def test_invoice_correction_updates_ledger(client, demo):
    h = demo["headers"]
    r = client.post("/api/workflows", json={"instruction": DEMO_INSTRUCTION}, headers=h)
    wf = client.get(f"/api/workflows/{r.json()['id']}", headers=h).json()
    inv = next(i for i in client.get("/api/invoices", headers=h).json() if i["vendor_name"] == "Metro Logistics")
    r = client.patch(f"/api/invoices/{inv['id']}", json={"due_date": "2026-12-20"}, headers=h)
    assert r.status_code == 200 and r.json()["review_status"] == "corrected" and "due_date" not in r.json()["missing_fields"]
    bad = client.patch(f"/api/invoices/{inv['id']}", json={"total_amount": "-5"}, headers=h)
    assert bad.status_code == 422
    pay = client.post(f"/api/invoices/{inv['id']}/payments", json={"amount": "1000.00", "paid_on": "2026-11-22"}, headers=h)
    assert pay.json()["payment_status"] == "partial"
    over = client.post(f"/api/invoices/{inv['id']}/payments", json={"amount": "5000.00", "paid_on": "2026-11-22"}, headers=h)
    assert over.status_code == 422
    assert wf["id"]


def test_manual_transactions_and_analytics(client, owner):
    h = owner["headers"]
    r = client.post("/api/transactions", json={"txn_type": "income", "amount": "1500.50", "txn_date": "2026-11-02",
                                               "description": "Retail sales"}, headers=h)
    assert r.status_code == 201
    client.post("/api/transactions", json={"txn_type": "expense", "amount": "500.25", "txn_date": "2026-11-03",
                                           "description": "Electricity bill", "category": "utilities"}, headers=h)
    s = client.get("/api/analytics/summary", headers=h).json()
    assert s["total_income"] == "1500.50" and s["total_expenses"] == "500.25" and s["net"] == "1000.25"
    assert client.get("/api/analytics/summary?start=2026-12-01&end=2026-11-01", headers=h).status_code == 422
    rep = client.post("/api/reports", json={}, headers=h).json()
    assert client.get(f"/api/reports/{rep['id']}/csv", headers=h).status_code == 200
    tid = r.json()["id"]
    assert client.delete(f"/api/transactions/{tid}", headers=h).status_code == 204
    assert client.get("/api/analytics/summary", headers=h).json()["total_income"] == "0.00"


def test_agents_endpoint_and_settings(client, demo):
    h = demo["headers"]
    client.post("/api/workflows", json={"instruction": DEMO_INSTRUCTION}, headers=h)
    agents = {a["key"]: a for a in client.get("/api/agents", headers=h).json()}
    assert len(agents) == 7 and agents["invoice_intelligence"]["tasks_completed"] >= 1
    r = client.patch("/api/business", json={"disabled_agents": ["payment_tracking"]}, headers=h)
    assert r.status_code == 200
    r = client.post("/api/workflows", json={"instruction": "Find overdue payments"}, headers=h)
    wf = client.get(f"/api/workflows/{r.json()['id']}", headers=h).json()
    assert wf["selected_agents"] == [] and any("disabled" in w for w in wf["warnings"])
    assert client.patch("/api/business", json={"gstin": "BAD"}, headers=h).status_code == 422
