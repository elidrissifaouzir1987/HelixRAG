"""ArqJobQueue — backend Redis/ARQ (mode compose/prod, research R1).

Le worker ARQ (apps/workers) enregistre les mêmes handlers ; ici on ne fait
qu'enfiler. L'API n'importe ce module que si HELIXRAG_REDIS_URL est défini.
"""

from __future__ import annotations

from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from helixrag_core.jobs.queue import JobHandler


class ArqJobQueue:
    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._pool: ArqRedis | None = None
        self._handlers: dict[str, JobHandler] = {}  # référence, exécutés par le worker

    def register(self, name: str, handler: JobHandler) -> None:
        self._handlers[name] = handler

    async def enqueue(self, name: str, **kwargs: Any) -> None:
        if self._pool is None:
            raise RuntimeError("ArqJobQueue non démarrée")
        await self._pool.enqueue_job(name, **kwargs)

    async def start(self) -> None:
        self._pool = await create_pool(RedisSettings.from_dsn(self._redis_url))

    async def stop(self) -> None:
        if self._pool is not None:
            await self._pool.aclose()
            self._pool = None
