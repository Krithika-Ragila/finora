import fitz

from app.demo.generate_invoices import INVOICES, render


def _pdf_bytes(text: str = "Hello") -> bytes:
    d = fitz.open()
    d.new_page().insert_text((50, 50), text)
    b = d.tobytes()
    d.close()
    return b


def test_upload_list_view_download_delete(client, owner):
    h = owner["headers"]
    data = render(INVOICES[0])
    r = client.post("/api/documents", files=[("files", ("inv.pdf", data, "application/pdf"))], headers=h)
    assert r.status_code == 201
    doc = r.json()["accepted"][0]
    assert doc["status"] == "uploaded" and doc["page_count"] == 1
    assert len(client.get("/api/documents", headers=h).json()) == 1
    f = client.get(f"/api/documents/{doc['id']}/file", headers=h)
    assert f.status_code == 200 and f.content == data
    assert client.delete(f"/api/documents/{doc['id']}", headers=h).status_code == 204
    assert client.get("/api/documents", headers=h).json() == []


def test_rejects_non_pdf_and_fake_pdf(client, owner):
    h = owner["headers"]
    r = client.post("/api/documents", files=[("files", ("a.txt", b"hello", "text/plain")),
                                             ("files", ("b.pdf", b"not really a pdf", "application/pdf")),
                                             ("files", ("c.pdf", b"%PDF-1.4 garbage", "application/pdf")),
                                             ("files", ("d.pdf", b"", "application/pdf"))], headers=h)
    body = r.json()
    assert body["accepted"] == [] and len(body["rejected"]) == 4


def test_rejects_oversized(client, owner, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    r = client.post("/api/documents", files=[("files", ("a.pdf", _pdf_bytes(), "application/pdf"))], headers=owner["headers"])
    assert r.json()["rejected"][0]["error"].startswith("File exceeds")


def test_filename_sanitized(client, owner):
    r = client.post("/api/documents", files=[("files", ("../../etc/pa<ss>wd.pdf", _pdf_bytes(), "application/pdf"))],
                    headers=owner["headers"])
    name = r.json()["accepted"][0]["filename"]
    assert "/" not in name and ".." not in name.split("_")[0] and "<" not in name


def test_member_role_cannot_delete(client, owner):
    from app.database import SessionLocal
    from app.models import BusinessMember

    r = client.post("/api/documents", files=[("files", ("a.pdf", _pdf_bytes(), "application/pdf"))], headers=owner["headers"])
    doc_id = r.json()["accepted"][0]["id"]
    db = SessionLocal()
    m = db.query(BusinessMember).one()
    m.role = "member"
    db.commit()
    db.close()
    assert client.delete(f"/api/documents/{doc_id}", headers=owner["headers"]).status_code == 403
