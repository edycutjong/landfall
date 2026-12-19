# Day-0 kill test

Before building anything on top of it, landfall has to show that the GRID data can support the idea at all. The checks
and their pass thresholds below were **written down on 2026-12-12, before any data was read**, so the verdict is
mechanical rather than a judgement made after seeing the numbers. If check 1, 2 or 3 fails, the project switches to its
pre-planned fallback instead of being bent to fit.

Everything reported here is an aggregate: counts, rates, key names and timings. No rows, coordinates or identifiers.

## Status: NOT RUN

The probes are written and tested on synthetic fixtures (`tests/test_day0_probes.py`). They have not yet been run on the
GRID data. The data licence (section 4(c)) allows AI-assisted processing only once every training and retention opt-out
of the tools involved is confirmed on, and that confirmation comes first. This page is updated with the measured
results as soon as the run happens; until then, nothing on it is a result.

| # | Check | Pre-registered PASS rule | Probe | Result |
|---|---|---|---|---|
| 1 | Supplement schema | In 5 Hz series with a supplement, >= 80% of casts of a candidate ability have `quality == ok` and a full `interpolated` position, view and velocity | `schema` | not run |
| 1b | Round integrity | After rollbacks, two-session files and merged maps are handled, per-game round numbers are unique and match `meta/games.csv` scores | (next) | not run |
| 2a | Victim position exists | `player-damaged-player` events carry the victim's (x, y) at event time, or it can be rebuilt from that player's nearest position sample within 500 ms. Neither = **FAIL** | `damage` | not run |
| 2b | Damage-evidenced casts | >= 100 damage-evidenced casts for >= 1 candidate ability (attribution by ability id if present, else a pre-registered time + radius gate around a prior model's predicted landing) | (next) | not run |
| 2b-placebo | Attribution is not noise | The same gate on non-damaging abilities, time-jittered casts (+-3-8 s) and bearing-rotated landings each yields <= 20% of the real yield | (next) | not run |
| 2c | Proxy noise floor | Per candidate: split-half noise floor <= 3 m and a unimodal victim cloud, else it cannot be the headline ability | (next) | not run |
| 3 | Cluster separation | For >= 2 maps a candidate ability has >= 30 casts in scope and HDBSCAN on cast origins finds >= 2 clusters of >= 5 distinct rounds each, reported beside a label-permuted null | (next) | not run |
| 3b | Self-scout data | >= 1 Cloud9 Game Changers team id has series with a supplement | (next) | not run |
| 3c | Demo subset | The exact `make demo` subset rule yields scouting and self-scout views with n above the floor; footprint coverage per demo map reported | (next) | not run |
| 4 | Licence-safe pipeline | Nothing data-like is tracked or staged; `.gitignore` carries the data patterns; the derived directory is outside the repo (enforced in `ingest/config.py`) | `make guard`, tests | PASS (code + tests; see below) |
| 5 | Ingest speed | The demo subset decompresses, parses and filters in <= 5 min | `ingest` | not run |

Candidate abilities, in pre-registered order (none is added after seeing errors, and every candidate's result is
published): Viper snake bite, Brimstone incendiary, KAY/O frag, Raze paint shells, Sova shock bolt. The substring rules
that map each one to a GRID ability id are fixed in `scripts/day0/probes.py` (`CANDIDATES`), and the probe reports
every id each rule matched.

**Fixed before the first fit (2b), to be recorded here before any attribution run:** time window, radius, the
flight-time tolerance, and each candidate's nominal range (value + source).

Check 4 is the only one that needs no data. `ingest/config.py` refuses a data or derived directory that resolves inside
the repo (`tests/test_config.py`), `ingest/stream.py` never echoes a data line in an error (`tests/test_stream.py`), and
`.gitignore` blocks `*.zst *.jsonl *.parquet *.sqlite *.duckdb *.db *.csv`. `scripts/guard_no_data.py` (pre-commit hook + CI step, `tests/test_guard_no_data.py`) fails any commit that
stages a data, derived, archive or fitted-parameter file type, a data directory, or a blob over 5 MB.

## Reproduce

```bash
cp .env.example .env              # STL_DATA_DIR = your clone of the GRID starter
make setup
make day0                         # or: uv run python -m scripts.day0.run --checks footprint,schema,damage,ingest
```

The run prints aggregates and writes them to `$LANDFALL_DERIVED_DIR/day0/`, outside the repo.
