# landfall — one command per job. Data is read from STL_DATA_DIR (your clone of the GRID starter);
# derived data goes to LANDFALL_DERIVED_DIR, outside this repo. See .env.example.
-include .env
export

PORT ?= 3107

.PHONY: setup test lint guard day0 demo clean help

help:
	@echo "make setup  - install Python deps into .venv (uv)"
	@echo "make test   - unit tests on synthetic fixtures (no GRID data needed)"
	@echo "make lint   - ruff"
	@echo "make guard  - check staged files for licensed data"
	@echo "make day0   - day-0 data checks on your GRID clone (aggregates only)"
	@echo "make demo   - judge fast path (lands in a later milestone)"

setup:
	uv sync

test:
	uv run pytest

lint:
	uv run ruff check .

guard:
	uv run python scripts/guard_no_data.py

day0:
	uv run python -m scripts.day0.run

demo:
	@echo "make demo is not built yet: it lands with the coach app milestone (see docs/DAY0.md for current status)." && exit 1

clean:
	rm -rf .pytest_cache .ruff_cache .hypothesis
