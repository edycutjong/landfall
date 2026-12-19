# Day-0 kill test

Before building anything on top of it, landfall has to show that the GRID data can support the idea at all. The checks
and pass rules below were fixed in the project plan on 2026-12-12 and committed here on 2026-12-19, **both before any
GRID data was read**, so the verdict is mechanical rather than a judgement made after seeing the numbers. If check 1, 2
or 3 fails, the project switches to its pre-planned fallback instead of being bent to fit.

Everything reported here is an aggregate: counts, rates, key names and timings. No rows, coordinates or identifiers.

## Status: NOT RUN on the GRID data

The probes are written and tested on a synthetic stand-in for the starter (`tests/test_day0_probes.py`). The data
licence (section 4(c)) allows AI-assisted processing only once every training and retention opt-out of the tools
involved is confirmed on, and that confirmation comes first. Check 4 needs no data and is reported below; every other
row is pending and this page is updated with the measured results when the run happens.

| # | Check | Pre-registered PASS rule | Probe | Result |
|---|---|---|---|---|
| 1 | Supplement schema | >= 1 candidate ability has >= 30 casts in 5 Hz series with a supplement, and >= 80% of them have `quality == ok` with a numeric `interpolated` position, view and velocity. A candidate whose id rule matches no GRID ability makes the check INCONCLUSIVE, not FAIL | `schema` | not run |
| 1b | Round integrity | After rollbacks, two-session files and merged maps are handled, per-game round numbers are unique and match `meta/games.csv` scores | (next) | not run |
| 2a | Victim position exists | `player-damaged-player` events give the victim's (x, y) at event time, on the event or rebuilt from that player's nearest position sample within 500 ms, for >= 80% of damage events (PRESENT / RECONSTRUCTIBLE); otherwise **FAIL** | `damage` | not run |
| 2b | Damage-evidenced casts | >= 100 damage-evidenced casts for >= 1 candidate ability (attribution by ability id if present, else a pre-registered time + radius gate around a prior model's predicted landing) | (next) | not run |
| 2b-placebo | Attribution is not noise | The same gate on non-damaging abilities, time-jittered casts (+-3-8 s) and bearing-rotated landings each yields <= 20% of the real yield | (next) | not run |
| 2c | Proxy noise floor | Per candidate: split-half noise floor <= 3 m and a unimodal victim cloud, else it cannot be the headline ability | (next) | not run |
| 3 | Cluster separation | For >= 2 maps a candidate ability has >= 30 casts in scope and HDBSCAN on cast origins finds >= 2 clusters of >= 5 distinct rounds each, reported beside a label-permuted null | (next) | not run |
| 3b | Self-scout data | >= 1 Cloud9 Game Changers team id has series with a supplement | (next) | not run |
| 3c | Demo subset | The exact `make demo` subset rule yields scouting and self-scout views with n above the floor; footprint coverage per demo map reported | (next) | not run |
| 4 | Licence-safe pipeline | Nothing data-like is tracked or staged; `.gitignore` carries the data patterns; the derived directory is outside the repo | `make guard`, tests | PASS on the code (see below) |
| 5 | Ingest speed | The demo subset decompresses, parses and filters in <= 5 min | `ingest` (throughput proxy) | not run |
| 6 | JetBrains toolchain | A Junie task is logged on day 0, and a human Air session on `model/calibrate.py` follows when that file exists | — | Junie task done (below); Air session pending |

**Amendments before any data was read (2026-12-19, during code review of the probes).** These make the plan's rules
measurable without loosening any of them:
- 2a: "neither present nor reconstructible" is made operational as a share. PRESENT or RECONSTRUCTIBLE needs >= 80% of
  damage events, the same bar as check 1. A position counts only at a `target` path ending in `position`, and a
  rebuilt sample counts only when the victim's x,y actually changed, so a carried-over value is not fresh.
- 1: a candidate needs >= 30 casts in 5 Hz series (the floor of check 3) before its share counts.
- 1: INCONCLUSIVE instead of FAIL when a candidate's id rule matches nothing, or when only a sample of series was read.
- Feeds for 2a and 5 are sampled round-robin across events with a fixed seed (default 8 and 3 feeds); the sample
  size and the number of events covered are reported.

**Reading of check 1.** The candidates are the abilities the product may choose from. An ability can be chosen only if it
passes check 1 on its own, so the verdict asks whether at least one candidate qualifies. The pooled share across all
candidates is reported beside it.

**Candidate abilities**, in pre-registered order (none is added after seeing errors, and every candidate's result is
published): Viper snake bite, Brimstone incendiary, KAY/O frag, Raze paint shells, Sova shock bolt. The substring rules
that map each one to a GRID ability id are fixed in `scripts/day0/probes.py` (`CANDIDATES`), and the probe reports every
id each rule matched.

**Fixed before the first fit (2b), to be recorded here before any attribution run:** time window, radius, the
flight-time tolerance, and each candidate's nominal range (value + source).

**Check 5 probe.** `ingest` times whole feeds (decompress + parse, MB/s) as a throughput proxy and runs before the
other feed probes so the OS cache does not flatter it. The pass rule applies to the demo subset once its selection rule
exists.

**Check 4 evidence (code, no data needed).**
- `ingest/config.py` refuses a data or derived directory that resolves inside the repo (symlinks and relative paths
  included), and a derived directory inside the data clone (`tests/test_config.py`).
- `ingest/stream.py` never echoes a data line or an id-bearing file name in an error (`tests/test_stream.py`).
- Probe output is re-checked before printing or writing: any string that looks like an id (UUID, 5+ digit run) blocks
  that check's output (`scripts/day0/run.py`, `tests/test_day0_probes.py`).
- `.gitignore` blocks data, derived, archive and fitted-parameter file types.
- `scripts/guard_no_data.py` fails any commit that stages one of those types, a data directory or a blob over 5 MB.
  It runs as a pre-commit hook (`make hooks`) and as a CI step (`tests/test_guard_no_data.py`).
- The guard was first written by Junie CLI (JetBrains) as the project's first agent task. It was then extended to
  archive and fitted-parameter types, because the repo ships code, never parameters fitted on licensed data.

## Reproduce

```bash
cp .env.example .env              # STL_DATA_DIR = your clone of the GRID starter
make setup                        # uv sync + the pre-commit data guard
make day0                         # or: uv run python -m scripts.day0.run --checks footprint,ingest,schema,damage
```

The run prints aggregates and writes them to `$LANDFALL_DERIVED_DIR/day0/`, outside the repo, after every check.
