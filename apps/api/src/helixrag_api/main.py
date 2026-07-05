from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from helixrag_api.routers import (
    auth,
    collections,
    documents,
    health,
    ingest_jobs,
    sources,
    uploads,
    users,
)
from helixrag_core.config import Settings, load_settings
from helixrag_core.db import Base, create_db_engine, create_session_factory
from helixrag_core.errors import AppError
from helixrag_core.jobs.queue import JobQueue, LocalJobQueue, requeue_orphans
from helixrag_core.logging import configure_logging, get_logger
from helixrag_core.ml.client import MLClient, MLClientProtocol
from helixrag_core.ratelimit import SlidingWindowLimiter
from helixrag_core.services.auth_service import bootstrap_admin
from helixrag_core.stores.blob import LocalDiskBlobStore

logger = get_logger(__name__)


def _build_job_queue(settings: Settings) -> JobQueue:
    if settings.redis_url:
        from helixrag_core.jobs.arq_queue import ArqJobQueue

        return ArqJobQueue(settings.redis_url)
    return LocalJobQueue(settings.ingest_concurrency)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings if settings is not None else load_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(resolved.database_url)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        if resolved.env != "prod":
            # En prod, le schéma est géré exclusivement par alembic.
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        async with app.state.session_factory() as session:
            await bootstrap_admin(session, resolved)
            await session.commit()

        # ── Ingestion (002) : blob store, client ML, file de jobs ──
        app.state.blob_store = LocalDiskBlobStore(Path(resolved.blob_dir))
        app.state.ml_client = MLClient(resolved.ml_inference_url)
        job_queue = _build_job_queue(resolved)

        async def ingest_document(job_id: uuid.UUID) -> None:
            # app.state est lu À CHAQUE appel : les tests y injectent FakeMLClient.
            from helixrag_core.ingestion.pipeline import run_ingest_job

            ml: MLClientProtocol = app.state.ml_client
            await run_ingest_job(
                job_id,
                session_factory=app.state.session_factory,
                ml=ml,
                blob_store=app.state.blob_store,
                settings=resolved,
            )

        job_queue.register("ingest_document", ingest_document)
        app.state.job_queue = job_queue
        await job_queue.start()
        # SC-009 : reprise des jobs orphelins au démarrage.
        await requeue_orphans(app.state.session_factory, job_queue)

        logger.info("api_started", env=resolved.env)
        yield

        await job_queue.stop()
        ml_client = app.state.ml_client
        if hasattr(ml_client, "aclose"):
            await ml_client.aclose()
        await engine.dispose()

    app = FastAPI(
        title="Omniscia API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = resolved
    app.state.login_limiter = SlidingWindowLimiter(max_events=5, window_seconds=60)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        body: dict[str, object] = {"code": exc.code, "message": exc.message}
        if exc.details is not None:
            body["details"] = exc.details
        return JSONResponse(status_code=exc.status, content={"error": body})

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {"loc": [str(part) for part in err.get("loc", [])], "msg": str(err.get("msg", ""))}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Requête invalide",
                    "details": details,
                }
            },
        )

    for router in (
        health.router,
        auth.router,
        users.router,
        collections.router,
        uploads.router,
        ingest_jobs.router,
        documents.router,
        sources.router,
    ):
        app.include_router(router, prefix="/api/v1")

    return app
