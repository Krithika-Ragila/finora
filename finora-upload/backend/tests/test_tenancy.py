"""Business-level data isolation enforced by the backend."""
from tests.conftest import DEMO_INSTRUCTION, register


def test_other_business_cannot_read_or_modify(client, demo):
    wf = client.post("/api/workflows", json={"instruction": DEMO_INSTRUCTION}, headers=demo["headers"]).json()
    docs = client.get("/api/documents", headers=demo["headers"]).json()
    invoices = client.get("/api/invoices", headers=demo["headers"]).json()
    approvals = client.get("/api/approvals", headers=demo["headers"]).json()
    assert docs and invoices and approvals

    intruder = register(client, "intruder@example.com", "Other Co")
    h = intruder["headers"]
    # Own business shows nothing of the demo business.
    assert client.get("/api/documents", headers=h).json() == []
    assert client.get("/api/invoices", headers=h).json() == []
    assert client.get("/api/approvals", headers=h).json() == []
    assert client.get("/api/workflows", headers=h).json() == []
    # Direct object access by id is refused.
    assert client.get(f"/api/documents/{docs[0]['id']}", headers=h).status_code == 404
    assert client.get(f"/api/documents/{docs[0]['id']}/file", headers=h).status_code == 404
    assert client.delete(f"/api/documents/{docs[0]['id']}", headers=h).status_code == 404
    assert client.get(f"/api/invoices/{invoices[0]['id']}", headers=h).status_code == 404
    assert client.patch(f"/api/invoices/{invoices[0]['id']}", json={"vendor_name": "X"}, headers=h).status_code == 404
    assert client.get(f"/api/workflows/{wf['id']}", headers=h).status_code == 404
    r = client.post(f"/api/approvals/{approvals[0]['id']}/decision", json={"decision": "approved"}, headers=h)
    assert r.status_code == 404
    # Workflows cannot reference another tenant's documents.
    r = client.post("/api/workflows", json={"instruction": "Process invoices", "document_ids": [docs[0]["id"]]}, headers=h)
    assert r.status_code == 404


def test_spoofed_business_header_rejected(client, demo):
    intruder = register(client, "intruder@example.com", "Other Co")
    h = {**intruder["headers"], "X-Business-Id": demo["business_id"]}
    assert client.get("/api/documents", headers=h).status_code == 403
    assert client.get("/api/dashboard", headers=h).status_code == 403
    assert client.get("/api/reports", headers=h).status_code == 403


def test_demo_workspace_separate_from_real_business(client, demo):
    real = {**demo["headers"]}
    me = client.get("/api/auth/me", headers={"Authorization": real["Authorization"]}).json()
    real_biz = next(b for b in me["businesses"] if not b["is_demo"])
    demo_biz = next(b for b in me["businesses"] if b["is_demo"])
    assert "Demo" in demo_biz["name"]
    h = {**real, "X-Business-Id": real_biz["id"]}
    assert client.get("/api/documents", headers=h).json() == []
    assert len(client.get("/api/documents", headers=demo["headers"]).json()) == 5
