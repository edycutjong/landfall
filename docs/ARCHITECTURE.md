# Architecture, as built

<img src="architecture.png" alt="landfall architecture as built: it maps where the utility is thrown from, and its own throw model failed its pre-registered test, so no landing is drawn. Your GRID clone streams into a derived DuckDB store outside the repo; the clearing plan (red; post-plant Sova shock bolt, one plan per map and side, 5 series folds: 18.1% of held-out team-rounds, 24.4% on the training folds) and the throw model (stamped GATE FAIL) read it; a local FastAPI server on 127.0.0.1:3107 serves the coach app, and only derived results are hosted, never a GRID file; the scripts write only aggregates to evidence/*.json, and a pre-commit guard checks the names and sizes of the files being committed." width="100%">

Blue is what GRID gives (where each ability was cast from); red is landfall’s call (the usual spots to clear). The plan the app draws is learned from all series; the method behind it was scored on series held out from learning (the league plan in five folds in turn, Cloud9 GC's self-scout plan one series out at a time). The dashed line is the licence boundary. Anything headed into git passes the data guard, a pre-commit hook: the scripts write only aggregates to `evidence/`, and the guard also refuses data, database and fitted-parameter file types, the derived folders and any file over 5 MB. It checks names and sizes, not contents. The server reads the committed evidence files directly (RESULTS), so that arrow crosses the boundary outside the guard.

## Where each box lives

| Box | Files |
|---|---|
| **Your GRID clone** | `$STL_DATA_DIR` (`val/`, `val-ability-supplements/`, `meta/` of the official starter), read only; `ingest/config.py` refuses a data or derived path inside this repo |
| **Ingest** | `ingest/stream.py` (zstd JSON-Lines, line by line, errors scrubbed), `ingest/store.py`, `scripts/day0/` (per-series extract cache, outside the repo) |
| **Derived store** | `$LANDFALL_DERIVED_DIR/landfall.duckdb` (default `~/Data/landfall-derived`), outside the repo |
| **Clearing plan** | `model/setups.py` (origin spots, greedy cover), `scripts/setups.py` (held-out test, league and team plans) → `setups.duckdb` (outside the repo, read by the server) + `evidence/setups.json`; protocol in `docs/SETUPS.md`. What the plate's numbers mean: below the table |
| **Throw model** | `model/throw.py`, `model/calibrate.py`, `model/evidence.py`, `scripts/calibrate.py` → `evidence/calibration.json`; pre-registered protocol and result in `docs/CALIBRATION.md`. It failed its gate, so its results appear on the Calibration tab and never on the map |
| **Local server** | `api/app.py` (one process for `/api/*` and the built UI, binds 127.0.0.1, port 3107), `api/engine.py` (recomputes the plan and refuses to draw if it differs from the stored table), `api/store.py` + the named queries in `sql/`, `model/selfscout.py`; reads team names from `meta/teams.csv` in your clone at run time (opponents stay anonymous unless `LANDFALL_NAMES=real`) |
| **Coach app** | `web/src/App.tsx` (the four tabs), `web/src/Habits.tsx`, `web/src/Chart.tsx`, `web/src/Calibration.tsx`; prebuilt in `web/dist` |
| **Aggregate evidence** | `evidence/*.json`: counts, rates, distances, times; the throw model's fitted parameter values stay in the derived store |
| **Data guard** | `scripts/guard_no_data.py` (pre-commit hook, installed by `make setup`; also `.pre-commit-config.yaml`) and `.gitignore`. It checks file names and sizes, not contents |
| **Judge path** | `make demo` (`scripts/demo.py`) runs store, setups (verdict, league and product parts), timing, calibration and ellipses on a rule-selected subset of your clone, then serves the app; 76.0 s after install in `evidence/bench.json`. It writes its data outputs, its evidence included, to `$LANDFALL_DEMO_DIR`, outside the repo |
| **Live demo** | `scripts/export_static.py` saves the server's answers; `make site` builds the [invented-data copy](https://edycutjong.github.io/landfall/) that CI deploys. The author builds the [live demo](https://landfall.edycu.dev/) on the full data (`make hosted`, `make real-site`) and uploads it from outside the repo, because it holds one mark per cast. Team keys are replaced, cast marks rounded to 10 cm, and any id-like string stops the export |

## What the plate's numbers mean

- 24.4% → 18.1% is post-plant Sova shock bolt, all maps and sides pooled. Each plan (one per map, side and fold, at most 3 spots) learns on 4 of 5 series folds and is tested on the 5th, in turn.
- The figures are the share of team-rounds with that throw that had a cast from the plan's spots: 24.4% on the training folds, 18.1% held out (3,297 team-rounds, 569 series; `league` in `evidence/setups.json`).
- The plan the app draws is then learned from all series. Cloud9 GC's self-scout plan is scored leaving one series out at a time (`model/selfscout.py`).
- On held-out series a team's own habit did not beat a league plan built from other teams' rounds (post-plant shock bolt: −1.1 points, 95% CI −3.0 to +0.9; `verdict` in `evidence/setups.json`).
- Placeables were added after this plate was drawn: their held-out rates are in `docs/SETUPS.md`, addendum B.
- The map is the same invented schematic as `docs/assets/readme-hero-animated.svg` and `docs/assets/og-image.png`, not GRID data.

## Left out of the drawing

- The nested error ellipses (`model/ellipse.py` → `evidence/ellipse.json`, shown on the Calibration tab) and the post-hoc range curve (`model/rangecurve.py` → `evidence/calibration_v2_posthoc.json`) take the throw model’s path: aggregates into `evidence/`, nothing drawn on the map.
- The server's run-time read of `meta/teams.csv` from your clone (team names; how the self-scout finds Cloud9 GC).
- Day-0 checks (`scripts/day0/checks.py`), the timing summary and the tests (synthetic fixtures in `tests/fixtures/synth.py`).

The drawing's source is [`architecture.html`](architecture.html) (open it in a browser); `architecture.png` is its SVG
rendered at 2x.
