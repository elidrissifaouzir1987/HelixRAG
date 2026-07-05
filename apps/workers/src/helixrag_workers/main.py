"""Hôte ARQ (mode compose/prod) — exécute les mêmes coroutines que la
LocalJobQueue du dev natif (research 002 R1).

Démarrage : `arq helixrag_workers.main.WorkerSettings`
"""

from __future__ import annotations

import os
import uuid
from typing import Any, ClassVar

from arq.connections import RedisSettings

from helixrag_core.config import Settings, load_settings
from helixrag_core.db import create_db_engine, create_session_factory
from helixrag_core.logging import configure_logging, get_logger
from helixrag_core.ml.client import MLClient
from helixrag_core.stores.blob import LocalDiskBlobStore

logger = get_logger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    settings: Settings = load_settings()
    engine = create_db_engine(settings.database_url)
    ctx["settings"] = settings
    ctx["engine"] = engine
    ctx["session_factory"] = create_session_factory(engine)
    ctx["ml"] = MLClient(settings.ml_inference_url)
    ctx["blob_store"] = LocalDiskBlobStore(__import__("pathlib").Path(settings.blob_dir))
    logger.info("worker_started")


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["ml"].aclose()
    await ctx["engine"].dispose()


async def ingest_document(ctx: dict[str, Any], job_id: uuid.UUID) -> None:
    from helixrag_core.ingestion.pipeline import run_ingest_job

    await run_ingest_job(
        job_id,
        session_factory=ctx["session_factory"],
        ml=ctx["ml"],
        blob_store=ctx["blob_store"],
        settings=ctx["settings"],
    )


# arq lit `redis_settings` comme ATTRIBUT de classe au chargement — lecture env
# directe (le worker n'a pas de sens sans Redis ; défaut = service compose).
_REDIS_DSN = os.environ.get("HELIXRAG_REDIS_URL", "redis://redis:6379/0")


class WorkerSettings:
    functions: ClassVar[list[Any]] = [ingest_document]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings: ClassVar[RedisSettings] = RedisSettings.from_dsn(_REDIS_DSN)
