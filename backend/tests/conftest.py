from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="finora-tests-"))
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(_TMP / 'boot.db').as_posix()}",
    "UPLOAD_DIR": str(_TMP / "uploads"),
    "WORKFLOW_EXECUTION": "inline",
    "LLM_PROVIDER": "none",
    "JWT_SECRET": "test-secret-not-for-production-use-0123456789",
    "RATE_LIMIT_AUTH_PER_MINUTE": "1000",
    "RATE_LIMIT_WORKFLOWS_PER_MINUTE": "1000",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import database  # noqa: E402
from app.database import Base  # noqa: E402
from app.services.rate_limit import limiter  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    database.configure_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(database.engine)
    limiter.reset()
    from app.main import app

    with TestClient(app) as c:
        yield c
    database.engine.dispose()


def register(client: TestClient, email: str = "owner@example.com", business: str = "Acme Garments") -> dict:
    r = client.post("/api/auth/register", json={"email": email, "password": "Str0ngPassw0rd", "full_name": "Test Owner",
                                                 "business_name": business})
    assert r.status_code == 201, r.text
    data = r.json()
    return {"token": data["access_token"], "business_id": data["businesses"][0]["id"],
            "headers": {"Authorization": f"Bearer {data['access_token']}",
                        "X-Business-Id": data["businesses"][0]["id"]}}


@pytest.fixture()
def owner(client):
    return register(client)


@pytest.fixture()
def demo(client, owner):
    r = client.post("/api/demo/workspace", headers={"Authorization": owner["headers"]["Authorization"]})
    assert r.status_code == 201, r.text
    biz = r.json()["id"]
    return {**owner, "business_id": biz, "headers": {**owner["headers"], "X-Business-Id": biz}}


DEMO_INSTRUCTION = ("Process today's invoices, categorize all expenses, identify possible duplicates and "
                    "prepare my financial summary.")
