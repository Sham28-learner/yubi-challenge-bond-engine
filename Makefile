.PHONY: test lint run bench

test:
	uv run --frozen pytest

lint:
	uv run --frozen ruff check .

run:
	uv sync --locked
	uv run --frozen pytest tests/unit tests/property tests/perf -q
	uv run --frozen python -m bondengine.runner

bench:
	uv run --frozen python -m bondengine.batch.benchmark
