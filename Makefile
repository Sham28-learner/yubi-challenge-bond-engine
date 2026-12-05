.PHONY: test lint run bench

test:
	uv run --frozen pytest

lint:
	uv run --frozen ruff check .

run:
	uv run --frozen pytest
	@echo "End-to-end CLI/API runner will be wired in later phases (P8.1)."

bench:
	@echo "Benchmark harness will be implemented in Phase 6 (P6.2)."
