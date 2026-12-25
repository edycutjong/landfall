# landfall: Where It Lands

> Work in progress for Sky's The Limit 2026 (Cloud9 x JetBrains), Category 1: VALORANT tactical scouting.

GRID's ability supplement says **where an ability was cast from** and where the caster was aiming, but never **where it landed**.
landfall is being built to infer the landing with a per-ability throw model calibrated on damage events, draw the error
ellipse, and turn recurring setups into a short "clear these spots" plan, each claim shown with its sample size. The
throw model, setups and coach app do not exist yet; the day-0 data check below has run.

## Status

**Day 0 passed on the full GRID data (25 Dec 2026)**: the pass rules were fixed and committed before the run, and the
three kill checks pass ([`docs/DAY0.md`](docs/DAY0.md), figures in [`evidence/day0.json`](evidence/day0.json)):

- Every damage event carries the victim's position (50,277 of 50,277 sampled). There is no weapon or ability field,
  so a cast counts as damage-evidenced only through a time + radius gate, and three placebo gates check that.
- 2 of the 5 candidate abilities pass every gate: Sova shock bolt (1,098 evidenced casts) and Viper snake bite (787).
- Caveat: origin clusters alone do not beat a shuffled-position null on most maps, so no setup is named until a spot
  is shown to recur across series. That is the next milestone.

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
make day0                 # day-0 checks on your clone (~15 min first run); aggregates only, id-like strings are blocked
```

## Licence

MIT for the code (see [LICENSE](LICENSE)). The GRID data is not covered and is not included.
