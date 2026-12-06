"""LLM client resilience: retries for transient errors, no retry for permanent ones, circuit breaker."""
import httpx
import pytest
from pydantic import BaseModel

from app.agents import llm as L


class Out(BaseModel):
    ok: bool


def _resp(status: int, body: dict) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://example.test"))


GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    L.breaker.reset()
    yield
    L.breaker.reset()


def test_transient_errors_are_retried(monkeypatch):
    calls = []

    def post(*a, **k):
        calls.append(1)
        return _resp(503, {"error": {"message": "high demand"}}) if len(calls) < 3 else _resp(200, GEMINI_OK)

    monkeypatch.setattr(L.httpx, "post", post)
    out = L.LLMClient("gemini", "m", "k").structured("t", "u", Out)
    assert out.ok and len(calls) == 3


def test_exhausted_credits_not_retried(monkeypatch):
    calls = []

    def post(*a, **k):
        calls.append(1)
        return _resp(429, {"error": {"message": "You have no credits remaining. Add credits."}})

    monkeypatch.setattr(L.httpx, "post", post)
    with pytest.raises(L.LLMError) as e:
        L.LLMClient("openai", "m", "k", "https://x").structured("t", "u", Out)
    assert len(calls) == 1 and "no credits" in str(e.value) and "{" not in str(e.value)


def test_breaker_pauses_provider_after_repeated_failures(monkeypatch):
    calls = []

    def post(*a, **k):
        calls.append(1)
        return _resp(404, {"error": {"message": "model not found"}})

    monkeypatch.setattr(L.httpx, "post", post)
    client = L.LLMClient("gemini", "m", "k")
    for _ in range(L.BREAKER_THRESHOLD):
        with pytest.raises(L.LLMError):
            client.structured("t", "u", Out)
    n = len(calls)
    with pytest.raises(L.LLMError) as e:
        client.structured("t", "u", Out)
    assert len(calls) == n and "paused" in str(e.value)  # no network call while paused
