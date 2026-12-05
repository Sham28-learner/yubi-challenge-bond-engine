FROM node:22-slim AS web-builder

WORKDIR /web
COPY src/web/package.json src/web/package-lock.json ./
RUN npm ci
COPY src/web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm

# Pin uv to match local toolchain version
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Install dependencies from the lockfile first for layer caching
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# Copy source, tests, built frontend bundle, and package metadata
COPY README.md ./
COPY src/ ./src/
COPY --from=web-builder /web/dist ./src/web/dist
COPY tests/ ./tests/
RUN uv sync --locked

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "bondengine.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
