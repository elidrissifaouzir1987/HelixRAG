# Service d'inférence locale (GPU) — image volumineuse par nature (torch CUDA).
FROM ghcr.io/astral-sh/uv:python3.12-bookworm AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY packages/core/ packages/core/
COPY apps/ml-inference/pyproject.toml apps/ml-inference/uv.lock* apps/ml-inference/
WORKDIR /app/apps/ml-inference
RUN uv sync --no-dev
COPY apps/ml-inference/ .

EXPOSE 8100
ENV PATH="/app/apps/ml-inference/.venv/bin:$PATH"
CMD ["uvicorn", "helixrag_ml.main:app", "--host", "0.0.0.0", "--port", "8100"]
