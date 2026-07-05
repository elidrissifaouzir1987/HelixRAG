# ── build : résolution des dépendances avec uv ───────────────────────────────
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
COPY packages/core/pyproject.toml packages/core/pyproject.toml
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY apps/workers/pyproject.toml apps/workers/pyproject.toml
RUN uv sync --frozen --no-install-workspace --no-dev
COPY packages/ packages/
COPY apps/api/ apps/api/
COPY apps/workers/ apps/workers/
RUN uv sync --frozen --no-dev

# ── run : image minimale sans uv ─────────────────────────────────────────────
FROM python:3.13-slim-bookworm
WORKDIR /app
RUN useradd --create-home appuser
COPY --from=build --chown=appuser /app /app
USER appuser
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "helixrag_api.asgi:app", "--host", "0.0.0.0", "--port", "8000"]
