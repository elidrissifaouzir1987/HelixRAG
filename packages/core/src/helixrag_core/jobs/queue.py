"""JobQueue — interface + implémentation locale (research R1).

La table `ingest_jobs` est la source de vérité de l'état ; la queue n'est que
l'ordonnanceur. `LocalJobQueue` exécute les coroutines dans le process courant
(dev natif, tests) ; `ArqJobQueue` (arq_queue.py) délègue à ARQ/Redis (compose).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from helixrag_core.logging import get_logger

logger = get_logger(__name__)

JobHandler = Callable[..., Awaitable[None]]


class JobQueue(Protocol):
    def register(self, name: str, handler: JobHandler) -> None: ...

    async def enqueue(self, name: str, **kwargs: Any) -> None: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class LocalJobQueue:
    """File asyncio à concurrence bornée, dans le process de l'API."""

    def __init__(self, concurrency: int = 2) -> None:
        self._handlers: dict[str, JobHandler] = {}
        self._queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
        self._concurrency = concurrency
        self._workers: list[asyncio.Task[None]] = []
        self._stopping = False

    def register(self, name: str, handler: JobHandler) -> None:
        self._handlers[name] = handler

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        if name not in self._handlers:
            raise KeyError(f"handler inconnu: {name}")
        await self._queue.put((name, kwargs))

    async def _worker(self, worker_id: int) -> None:
        while not self._stopping:
            try:
                name, kwargs = await self._queue.get()
            except asyncio.CancelledError:
                return
            try:
                await self._handlers[name](**kwargs)
            except asyncio.CancelledError:
                return
            except Exception:
                # Le handler est responsable de marquer le job failed en base ;
                # la queue ne perd jamais son worker pour autant.
                logger.exception("job_handler_error", job=name, worker=worker_id)
            finally:
                self._queue.task_done()

    async def start(self) -> None:
        self._stopping = False
        self._workers = [
            asyncio.create_task(self._worker(i)) for i in range(self._concurrency)
        ]

    async def stop(self) -> None:
        self._stopping = True
        for task in self._workers:
            task.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers = []

    async def join(self) -> None:
        """Attend que la file soit vide (tests)."""
        await self._queue.join()


async def requeue_orphans(
    session_factory: Any, queue: JobQueue, job_name: str = "ingest_document"
) -> int:
    """SC-009 : au démarrage, les jobs pending/running orphelins sont ré-enfilés.

    Retourne le nombre de jobs ré-enfilés.
    """
    from sqlalchemy import select, update

    from helixrag_core.models.source import IngestJob, JobStatus

    async with session_factory() as session:
        await session.execute(
            update(IngestJob)
            .where(IngestJob.status == JobStatus.RUNNING)
            .values(status=JobStatus.PENDING, stage=None, progress=0.0)
        )
        pending_ids = list(
            await session.scalars(
                select(IngestJob.id).where(IngestJob.status == JobStatus.PENDING)
            )
        )
        await session.commit()

    for job_id in pending_ids:
        await queue.enqueue(job_name, job_id=job_id)
    return len(pending_ids)


def job_id_arg(job_id: uuid.UUID) -> dict[str, uuid.UUID]:
    return {"job_id": job_id}
