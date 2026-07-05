from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from helixrag_api.routers import auth, collections, health, users
from helixrag_core.config import Settings, load_settings
from helixrag_core.db import Base, create_db_engine, create_session_factory
from helixrag_core.errors import AppError
from helixrag_core.logging import configure_logging, get_logger
from helixrag_core.ratelimit import SlidingWindowLimiter
from helixrag_core.services.auth_service import bootstrap_admin

logger = get_logger(__name__)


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
        logger.info("api_started", env=resolved.env)
        yield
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

    for router in (health.router, auth.router, users.router, collections.router):
        app.include_router(router, prefix="/api/v1")

    return app
