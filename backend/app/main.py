"""Finora API application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.agents.llm import engine_mode
from app.agents.registry import AGENT_SPECS
from app.api import auth, businesses, documents, insights, records, workflows
from app.config import get_settings
from app.database import SessionLocal
from app.models import Agent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("finora")


def sync_agents() -> None:
    """Upsert the agent catalog into the database."""
    db = SessionLocal()
    try:
        existing = {a.key: a for a in db.scalars(select(Agent)).all()}
        for spec in AGENT_SPECS:
            a = existing.get(spec["key"]) or Agent(key=spec["key"])
            for f in ("name", "title", "description", "responsibilities", "allowed_tools"):
                setattr(a, f, spec[f])
            db.add(a)
        db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.orchestration.runner import recover_interrupted

    sync_agents()
    n = recover_interrupted()
    if n:
        log.warning("Marked %s interrupted workflow(s) as failed", n)
    log.info(engine_mode()["label"])
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Finora API", version="0.1.0", lifespan=lifespan,
                  description="Finora: multi-agent financial operations for small businesses.")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "X-Business-Id"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Invalid input", "errors": errors})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    for r in (auth.router, businesses.router, documents.router, records.router, workflows.router, insights.router):
        app.include_router(r, prefix="/api")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/system/status")
    def system_status():
        return {"product": "Finora", "engine": engine_mode(), "max_upload_mb": s.max_upload_mb,
                "environment": s.environment}

    return app


app = create_app()
