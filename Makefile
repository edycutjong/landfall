# landfall — one command per job. Data is read from STL_DATA_DIR (your clone of the GRID starter);
# derived data goes to LANDFALL_DERIVED_DIR, outside this repo. Both are read from the environment or .env
# (see .env.example) by the Python code itself.
PORT ?= 3107

.PHONY: setup hooks test lint guard day0 store calibrate setups ellipse web app demo clean help

help:
	@echo "make setup  - install Python deps into .venv (uv)"
	@echo "make test   - unit tests on synthetic fixtures (no GRID data needed)"
	@echo "make lint   - ruff"
	@echo "make guard  - check staged files for licensed data"
	@echo "make day0   - day-0 data checks on your GRID clone (aggregates only)"
	@echo "make store  - derived DuckDB store outside the repo (needs the day-0 extracts)"
	@echo "make calibrate - throw-model calibration (docs/CALIBRATION.md), aggregates to evidence/"
	@echo "make setups - held-out setups test (docs/SETUPS.md) + setup tables outside the repo"
	@echo "make ellipse - nested 68/90% error-ellipse coverage (docs/ELLIPSE.md), aggregates to evidence/"
	@echo "make app    - build the coach app and serve it on http://127.0.0.1:$(PORT) (needs make store + make setups)"
	@echo "make demo   - judge fast path (lands in a later milestone)"

setup: hooks
	uv sync

# `make hooks` is the no-dependency twin of .pre-commit-config.yaml (which needs the pre-commit tool); both run the same guard.
hooks:
	@printf '#!/bin/sh\n# local hook (not tracked): block licensed/derived data from any commit\nexec uv run python scripts/guard_no_data.py\n' > .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit && echo 'pre-commit data guard installed'

test:
	uv run pytest

lint:
	uv run ruff check .

guard:
	uv run python scripts/guard_no_data.py

day0:  ## both day-0 stages; the second extracts every series once (~20 min on 8 cores), cached outside the repo
	uv run python -m scripts.day0.run --damage-series 40
	uv run python -m scripts.day0.checks --checks 1b,2,3,3b,3c,3c-rescope

store:
	uv run python -m ingest.store
	uv run python -m scripts.store_summary

calibrate:
	uv run python -m scripts.calibrate
	uv run python -m scripts.diagnose_calibration
	uv run python -m scripts.calibrate_v2_posthoc

setups:
	uv run python -m scripts.setups
	uv run python -m scripts.timing_summary

ellipse:
	uv run python -m scripts.ellipse

web:
	cd web && npm ci --no-audit --no-fund && npm run build

# one process on PORT serves /api/* and the built UI (no second dev port)
app: web
	uv run python -m api.app

demo:
	@echo "make demo is not built yet: it lands with the coach app milestone (see docs/DAY0.md for current status)." && exit 1

clean:
	rm -rf .pytest_cache .ruff_cache .hypothesis
