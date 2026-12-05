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

# Copy source, tests, and package metadata, then install the project
COPY README.md ./
COPY src/ ./src/
COPY tests/ ./tests/
RUN uv sync --locked

# Default command runs the test suite (updated to app/runner entrypoint in Phase 7/8)
CMD ["uv", "run", "--no-sync", "pytest"]
