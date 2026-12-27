"""FastAPI application factory with DB-free /healthz, security shield, and lifecycle wiring."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.orchestrator import Orchestrator
from app.api.brand_routes import brand_router
from app.api.eval_routes import eval_router
from app.api.ops_read_routes import ops_read_router
from app.api.ops_write_routes import ops_write_router
from app.api.schemas import HealthResponse
from app.api.security import (
    PerIPRateLimiter,
    SecurityHeadersMiddleware,
    SimSessionManager,
    scrubbed_exception_handler,
    security_router,
    validate_security_startup,
)
from app.api.sim_routes import sim_router
from app.api.tick_routes import tick_router
from app.config import Settings, get_settings
from app.db.session import dispose_engine
from app.llm.router import LLMRouter
from app.safety.pii import install_pii_log_filter
from app.tms.client import TMSClient


def create_app(
    settings: Settings | None = None,
    *,
    tms_client: TMSClient | None = None,
    llm_router: LLMRouter | None = None,
    orchestrator: Orchestrator | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    rate_limiter: PerIPRateLimiter | None = None,
    sim_sessions: SimSessionManager | None = None,
    turnstile_http_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    """Build a configured FastAPI app (fully dependency-injectable for in-process ASGI tests)."""
    cfg = settings or get_settings()
    owns_tms_client = tms_client is None
    uses_default_engine = session_factory is None

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        install_pii_log_filter()
        validate_security_startup(cfg)

        active_tms = tms_client or TMSClient(base_url=cfg.tms_base_url)
        active_llm = llm_router or LLMRouter.from_settings(cfg)
        active_orchestrator = orchestrator or Orchestrator(
            tms_client=active_tms,
            llm_router=active_llm,
        )

        app_instance.state.settings = cfg
        app_instance.state.tms_client = active_tms
        app_instance.state.llm_router = active_llm
        app_instance.state.orchestrator = active_orchestrator
        app_instance.state.session_factory = session_factory
        app_instance.state.rate_limiter = rate_limiter or PerIPRateLimiter.from_settings(cfg)
        app_instance.state.sim_sessions = sim_sessions or SimSessionManager()
        app_instance.state.turnstile_http_client = turnstile_http_client

        try:
            yield
        finally:
            if owns_tms_client:
                await active_tms.aclose()
            if uses_default_engine:
                await dispose_engine()

    is_prod = cfg.environment.lower() == "production"
    app_instance = FastAPI(
        title="Dellivery NDR Rescue Agent API",
        version="1.0.0",
        docs_url=None if is_prod else "/docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    # Pre-populate lightweight state so tests without lifespan context still see singletons
    eager_orchestrator = orchestrator
    if eager_orchestrator is None and tms_client is not None and llm_router is not None:
        eager_orchestrator = Orchestrator(tms_client=tms_client, llm_router=llm_router)
    app_instance.state.settings = cfg
    app_instance.state.tms_client = tms_client
    app_instance.state.llm_router = llm_router
    app_instance.state.orchestrator = eager_orchestrator
    app_instance.state.session_factory = session_factory
    app_instance.state.rate_limiter = rate_limiter or PerIPRateLimiter.from_settings(cfg)
    app_instance.state.sim_sessions = sim_sessions or SimSessionManager()
    app_instance.state.turnstile_http_client = turnstile_http_client

    # Middleware stack (innermost -> outermost: CORS, then SecurityHeaders)
    origins = cfg.allowed_origins_list
    allow_credentials = bool(origins) and "*" not in origins
    app_instance.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=allow_credentials,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Sim-Session"],
    )
    app_instance.add_middleware(SecurityHeadersMiddleware)

    # Global scrubbed 500 handler (zero stack traces, DB URLs, or secrets in HTTP body)
    app_instance.add_exception_handler(Exception, scrubbed_exception_handler)

    # DB-free healthcheck + ad-blocker-safe alias (NEVER inject a DB session — protects Neon Free!)
    @app_instance.get("/healthz", response_model=HealthResponse, tags=["health"])
    @app_instance.get("/api/status", response_model=HealthResponse, tags=["health"])
    async def healthz() -> HealthResponse:
        return HealthResponse(
            status="ok",
            version="1.0.0",
            captcha_enabled=cfg.captcha_enabled,
        )

    app_instance.include_router(security_router)
    app_instance.include_router(eval_router)
    app_instance.include_router(brand_router)
    app_instance.include_router(tick_router)
    app_instance.include_router(ops_read_router)
    app_instance.include_router(ops_write_router)
    app_instance.include_router(sim_router)
    return app_instance


app = create_app()
