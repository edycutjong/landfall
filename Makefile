# landfall — one command per job. Data is read from STL_DATA_DIR (your clone of the GRID starter);
# derived data goes to LANDFALL_DERIVED_DIR, outside this repo. Both are read from the environment or .env
# (see .env.example) by the Python code itself.
PORT ?= 3107
DEMO_ARGS ?=
export LANDFALL_HOSTED_DIR ?= $(HOME)/Data/landfall-derived/hosted

.PHONY: site hosted real-site e2e audit ci setup hooks test lint guard day0 store calibrate setups preplant ellipse web app app-full demo demo-synthetic clean help

help:
	@echo "make setup  - install Python deps into .venv (uv)"
	@echo "make test   - unit tests on synthetic fixtures (no GRID data needed)"
	@echo "make lint   - ruff"
	@echo "make guard  - check staged files for licensed data"
	@echo "make day0   - day-0 data checks on your GRID clone (aggregates only)"
	@echo "make store  - derived DuckDB store outside the repo (needs the day-0 extracts)"
	@echo "make calibrate - throw-model calibration (docs/CALIBRATION.md), aggregates to evidence/"
	@echo "make setups - held-out setups test (docs/SETUPS.md) + setup tables outside the repo"
	@echo "make preplant - pre-plant setup-utility stability check, date-ordered (docs/PREPLANT.md)"
	@echo "make ellipse - nested 68/90% error-ellipse coverage (docs/ELLIPSE.md), aggregates to evidence/"
	@echo "make app    - build the coach app and serve it on http://127.0.0.1:$(PORT) (needs make store + make setups)"
	@echo "make site   - the hosted demo as static files in site/ (needs make demo-synthetic running, and Node)"
	@echo "make hosted - author step: save the full store's answers outside the repo (needs make app-full running)"
	@echo "make real-site - author step: build the results site around those answers, outside the repo"
	@echo "make e2e    - browser tests against make demo-synthetic and site/"
	@echo "make audit  - known vulnerabilities in the Python and npm dependencies"
	@echo "make ci     - lint, tests, audits and the data guard, as CI runs them"
	@echo "make demo   - JUDGE FAST PATH: your GRID clone -> coach app on http://127.0.0.1:$(PORT) in < 10 min (docs/DEMO.md)"
	@echo "make demo-synthetic - NO GRID DATA NEEDED: the same app on an invented league (banner: SYNTHETIC DATA - not GRID)"
	@echo "make app-full - serve the full-scope store (needs make store + make setups) without rebuilding the UI"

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

preplant:
	uv run python -m scripts.preplant
	uv run python -m scripts.preplant --posthoc-only
	uv run python -m scripts.timing_summary

ellipse:
	uv run python -m scripts.ellipse

web:
	cd web && npm ci --no-audit --no-fund && npm run build

# one process on PORT serves /api/* and the built UI (no second dev port)
app: web
	uv run python -m api.app

app-full:
	uv run python -m api.app

# Judge fast path (docs/DEMO.md). The dependency install is timed and printed separately from the <= 10 min budget.
# The UI is prebuilt in web/dist (committed), so this needs Python + uv only, no Node. Writes only to
# LANDFALL_DEMO_DIR (default ~/Data/landfall-derived/demo); delete that folder to start clean.
demo:
	@start=$$(python3 -c 'import time; print(time.time())'); \
	uv sync --frozen --quiet && \
	echo "[demo] dependencies installed in $$(python3 -c "import time; print(round(time.time() - $$start, 1))") s (not counted in the demo budget)" && \
	PORT=$(PORT) uv run --frozen python -m scripts.demo --install-started $$start $(DEMO_ARGS)

# No-data path: the same coach app and the same pipeline from store on, on an invented league from tests/fixtures/synth.py. STL_DATA_DIR is
# overridden (no GRID file is read); writes only to LANDFALL_SYNTH_DIR (default ~/Data/landfall-derived/synthetic).
demo-synthetic:
	@uv sync --frozen --quiet && PORT=$(PORT) uv run --frozen python -m scripts.demo --synthetic $(DEMO_ARGS)

# The hosted demo (https://edycutjong.github.io/landfall/): the same app with every API answer saved as a file, on the
# invented league. Export from a running `make demo-synthetic`. Needs Node, no GRID data. CI builds and deploys this one.
site:
	cd web && npx vite build --mode static
	cp docs/assets/og-image.png docs/architecture.html docs/architecture.png site/
	uv run --frozen python -m scripts.export_static --base http://127.0.0.1:$(PORT) --scope synthetic --out site

# Author steps for the results site (https://landfall.edycu.dev/), kept OUTSIDE the repo in LANDFALL_HOSTED_DIR because its files
# hold one mark per cast. `hosted`: with `make app-full` running, save the full store's answers (opponents anonymous, no
# player or series id, no GRID file: scripts/export_static.py). `real-site`: put the page around them.
hosted:
	uv run --frozen python -m scripts.export_static --base http://127.0.0.1:$(PORT) --scope full --out "$(LANDFALL_HOSTED_DIR)"

real-site:
	cd web && LANDFALL_SITE_URL=https://landfall.edycu.dev/ npx vite build --mode static --outDir "$(LANDFALL_HOSTED_DIR)/site" --emptyOutDir
	cp docs/assets/og-image.png docs/architecture.html docs/architecture.png "$(LANDFALL_HOSTED_DIR)/site/"
	cp -R "$(LANDFALL_HOSTED_DIR)/api" "$(LANDFALL_HOSTED_DIR)/site/api"

# Browser tests. Need a running `make demo-synthetic`, and `make site` for the hosted copy.
e2e:
	cd web && npx playwright test

audit:
	uv export --frozen --no-hashes --quiet -o .audit-requirements.txt
	uvx pip-audit@2.10.1 --no-deps --disable-pip -r .audit-requirements.txt; s=$$?; rm -f .audit-requirements.txt; exit $$s
	cd web && npm audit --audit-level=high

ci: lint test audit
	uv run --frozen python scripts/guard_no_data.py --all
	cd web && npm run typecheck && npm test

clean:
	rm -rf .pytest_cache .ruff_cache .hypothesis
