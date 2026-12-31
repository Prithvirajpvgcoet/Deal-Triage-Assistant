"""FastAPI application entrypoint and lifespan wiring (v2)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.repository import Repository, create_engine_and_sessionmaker, init_db
from app.services.mcp_client import MCPClient
from app.services.orchestrator import Orchestrator
from app.services.summariser import Summariser


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine, session_factory = create_engine_and_sessionmaker(cfg.database_url)
        await init_db(engine)

        ref_today = date.fromisoformat(cfg.reference_today)
        repository = Repository(session_factory)
        mcp_client = MCPClient(
            server_url=cfg.mcp_server_url,
            timeout=cfg.mcp_timeout_seconds,
        )
        summariser = Summariser(
            model_name=cfg.llm_model,
            base_url=cfg.llm_base_url,
            api_key=cfg.llm_api_key,
            provider=cfg.llm_provider,
            timeout=cfg.llm_timeout_seconds,
            today=ref_today,
        )
        orchestrator = Orchestrator(
            mcp_client=mcp_client,
            summariser=summariser,
            repository=repository,
            max_parallel=cfg.max_parallel_calls,
            timeout=cfg.mcp_timeout_seconds,
            max_retries=cfg.mcp_max_retries,
            top_k_drafts=cfg.top_k_drafts,
            today=ref_today,
            pg_weight=cfg.pg_weight,
            pmp_weight=cfg.pmp_weight,
        )

        app.state.settings = cfg
        app.state.engine = engine
        app.state.repository = repository
        app.state.orchestrator = orchestrator
        app.state.background_tasks = set()

        try:
            yield
        finally:
            for task in list(app.state.background_tasks):
                task.cancel()
            await engine.dispose()

    app = FastAPI(
        title="Deal Triage Assistant API",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    return app


app = create_app()
