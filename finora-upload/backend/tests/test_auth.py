from tests.conftest import register


def test_register_login_me(client):
    acct = register(client)
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {acct['token']}"})
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "owner@example.com"
    assert r.json()["businesses"][0]["role"] == "owner"
    r = client.post("/api/auth/login", json={"email": "OWNER@example.com", "password": "Str0ngPassw0rd"})
    assert r.status_code == 200 and r.json()["access_token"]


def test_password_is_hashed(client):
    register(client)
    from app.database import SessionLocal
    from app.models import User

    db = SessionLocal()
    u = db.query(User).one()
    assert u.password_hash != "Str0ngPassw0rd" and u.password_hash.startswith("$2")
    db.close()


def test_wrong_password_and_unknown_user(client):
    register(client)
    assert client.post("/api/auth/login", json={"email": "owner@example.com", "password": "nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "x@example.com", "password": "nope"}).status_code == 401


def test_duplicate_email_rejected(client):
    register(client)
    r = client.post("/api/auth/register", json={"email": "owner@example.com", "password": "Str0ngPassw0rd",
                                                 "full_name": "Other", "business_name": "Other"})
    assert r.status_code == 409


def test_weak_password_and_bad_email(client):
    r = client.post("/api/auth/register", json={"email": "a@b.com", "password": "short", "full_name": "A B",
                                                 "business_name": "Biz"})
    assert r.status_code == 422 and r.json()["errors"]
    r = client.post("/api/auth/register", json={"email": "not-an-email", "password": "Str0ngPassw0rd",
                                                 "full_name": "A B", "business_name": "Biz"})
    assert r.status_code == 422


def test_protected_routes_need_valid_token(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/documents", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_login_rate_limited(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_minute", 3)
    codes = [client.post("/api/auth/login", json={"email": "a@b.com", "password": "x"}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and 429 in codes[3:]
