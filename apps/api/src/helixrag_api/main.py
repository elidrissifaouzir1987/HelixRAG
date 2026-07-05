from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from helixrag_api.routers import (
    admin_stats,
    auth,
    collections,
    conversations,
    demo,
    documents,
    graph,
    health,
    ingest_jobs,
    providers,
    search,
    settings_web,
    sources,
    traces,
    uploads,
    users,
    viewer,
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


async def _due_source_run_ids(session_factory: Any, now: datetime) -> list[uuid.UUID]:
    """Sources actives dont le cron est dû (pas de run dans la minute écoulée)."""
    from croniter import croniter
    from sqlalchemy import select

    from helixrag_core.models import Source, SourceRun
    from helixrag_core.models.source import RunStatus, SourceStatus

    due: list[uuid.UUID] = []
    async with session_factory() as session:
        sources = list(
            await session.scalars(
                select(Source).where(
                    Source.status == SourceStatus.ACTIVE,
                    Source.schedule.is_not(None),
                )
            )
        )
        for source in sources:
            if not source.schedule or not croniter.is_valid(source.schedule):
                continue
            last = await session.scalar(
                select(SourceRun.started_at)
                .where(SourceRun.source_id == source.id)
                .order_by(SourceRun.started_at.desc())
                .limit(1)
            )
            base = last or source.created_at
            next_due = croniter(source.schedule, base).get_next(datetime)
            running = await session.scalar(
                select(SourceRun.id).where(
                    SourceRun.source_id == source.id,
                    SourceRun.status == RunStatus.RUNNING,
                )
            )
            if next_due <= now and running is None:
                due.append(source.id)
    return due


async def _schedule_loop(session_factory: Any, job_queue: JobQueue) -> None:
    """Vérifie chaque minute les sources planifiées et enfile leur synchronisation."""
    from helixrag_core.db import utcnow
    from helixrag_core.services.source_service import start_run

    while True:
        try:
            due = await _due_source_run_ids(session_factory, utcnow())
            for source_id in due:
                async with session_factory() as session:
                    try:
                        run = await start_run(session, source_id)
                        await session.commit()
                    except Exception:
                        await session.rollback()
                        continue
                await job_queue.enqueue("sync_source", run_id=run.id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("scheduler_tick_error")
        await asyncio.sleep(60)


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

        async def sync_source(run_id: uuid.UUID) -> None:
            from helixrag_core.services.source_service import run_sync

            await run_sync(
                run_id,
                session_factory=app.state.session_factory,
                blob_store=app.state.blob_store,
                settings=resolved,
                queue=app.state.job_queue,
            )

        async def entities_extract(job_id: uuid.UUID) -> None:
            # Extraction rétroactive d'entités (004, FR-010) : job dédié.
            from helixrag_core.graph.extraction import run_extract_job

            await run_extract_job(
                job_id,
                session_factory=app.state.session_factory,
                settings=resolved,
            )

        job_queue.register("ingest_document", ingest_document)
        job_queue.register("sync_source", sync_source)
        job_queue.register("entities_extract", entities_extract)
        app.state.job_queue = job_queue
        await job_queue.start()
        # SC-009 : reprise des jobs orphelins au démarrage.
        await requeue_orphans(app.state.session_factory, job_queue)

        # Planification cron (mode LocalJobQueue) : boucle asyncio minute par minute.
        scheduler_task: asyncio.Task[None] | None = None
        if not resolved.redis_url:
            scheduler_task = asyncio.create_task(
                _schedule_loop(app.state.session_factory, job_queue)
            )
        app.state.scheduler_task = scheduler_task

        logger.info("api_started", env=resolved.env)
        yield

        if scheduler_task is not None:
            scheduler_task.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler_task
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
    # Refresh : légitime en rafale (rechargements, requêtes parallèles, blob fetch)
    # — limiteur dédié bien plus large (le 429 sur refresh casse l'UX, vu en live).
    app.state.refresh_limiter = SlidingWindowLimiter(max_events=60, window_seconds=60)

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
        graph.router,
        sources.router,
        search.router,
        conversations.router,
        providers.models_router,
        providers.providers_router,
        settings_web.router,
        viewer.router,
        traces.router,
        admin_stats.router,
        demo.router,
    ):
        app.include_router(router, prefix="/api/v1")

    return app
