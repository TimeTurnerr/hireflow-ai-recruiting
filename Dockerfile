# syntax=docker/dockerfile:1
# Single image shared by the FastAPI backend and the Streamlit UI (see docker-compose.yml).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# 1. Install third-party dependencies first (cached layer while only app code changes)
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# 2. Copy application code and install the hireflow package itself
COPY src ./src
COPY scripts ./scripts
COPY ui ./ui
COPY mcp_servers ./mcp_servers
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

EXPOSE 8000 8501

CMD ["uvicorn", "hireflow.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
