# landfall: Where It Lands

> Work in progress for Sky's The Limit 2026 (Cloud9 x JetBrains), Category 1: VALORANT tactical scouting.

GRID's ability supplement says **where an ability was cast from** and where the caster was aiming, but never **where it landed**.
landfall is being built to infer the landing with a per-ability throw model calibrated on damage events, draw the error
ellipse, and turn recurring setups into a short "clear these spots" plan, each claim shown with its sample size. None of
that exists yet: the first milestone is the day-0 data check below.

## Status

Day-0 data checks are written and tested on synthetic fixtures. They have **not** been run on the GRID data yet: see
[`docs/DAY0.md`](docs/DAY0.md). No result is claimed until it is measured.

## Data licence boundary

This repo contains **code only**. The GRID data is licensed to each participant and is never committed here:

- Point `STL_DATA_DIR` at your own clone of the official data starter (kept outside this repo).
- Derived data goes to `LANDFALL_DERIVED_DIR` (default `~/Data/landfall-derived`), also outside the repo; the code refuses a
  path inside it.
- `.gitignore` blocks data and derived file types; tests and CI run on synthetic fixtures only.

## Run

```bash
cp .env.example .env      # set STL_DATA_DIR to your clone of the GRID starter
make setup                # uv sync + pre-commit data guard
make test                 # unit tests, synthetic fixtures
make day0                 # day-0 checks on your clone; output is aggregates (id-like strings are blocked)
```

## Licence

MIT for the code (see [LICENSE](LICENSE)). The GRID data is not covered and is not included.
