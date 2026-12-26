# Judge fast path: `make demo`

One command takes your own clone of the GRID data starter to the coach app on `http://127.0.0.1:3107` by default.

```bash
git clone https://github.com/edycutjong/landfall && cd landfall
STL_DATA_DIR=/path/to/your/stl-hackathon-2026-grid-starter make demo
```

You need Python 3.11 or 3.12, [uv](https://docs.astral.sh/uv/) and your clone of the official GRID starter. You do **not**
need Node: the built UI is committed in `web/dist`. Stop it with Ctrl-C.

The Setup habits tab on `make demo` uses the committed full-data result of the pre-plant check
(`evidence/preplant.json`, [`PREPLANT.md`](PREPLANT.md)) and says so on the card; the demo subset is too small to rerun it,
while the spots it draws come from your subset.

## No GRID clone? `make demo-synthetic`

```bash
make demo-synthetic
```

The same app (its Setup habits tab stays empty: invented data has no setup utility) and the same pipeline from `store` onward, on an invented league (a `generate` step replaces
`select`, and every invented series is loaded). `tests/fixtures/synth.py` (`build_league`) writes a fake starter
(60 series, two invented two-site maps, eight invented teams) into `~/Data/landfall-derived/synthetic` (or
`LANDFALL_SYNTH_DIR`), and the pipeline reads only that: `STL_DATA_DIR` is overridden, so no GRID file is read. A
permanent "SYNTHETIC DATA — not GRID" strip sits above the app, a stamp sits on the chart, and the self-scout team is
"Home (synthetic)", never Cloud9 GC. Every number it shows is invented and says nothing about any real team. It
regenerates on every run (deterministic); a clean run served in 30.2 s on an Apple Silicon Mac (10 CPUs),
dependency install not included (`evidence/bench_synthetic.json`). The README b-roll (`docs/broll.gif`) is recorded
from this mode: two real presses of "Replay the plant clock"; the camera moves are crops of the real screen, and the
pointer (headless Chrome draws none) and the caption bar under the frame are added for the clip.

## Measured

A clean clone from GitHub, run in a scratch folder with a fresh demo folder, on 26 Dec 2026
([`evidence/bench.json`](../evidence/bench.json)):

| Stage | What it does | Seconds |
|---|---|---|
| select | applies the subset rule below; decompresses only the candidate series (62 of 856), 8 processes | 65.6 |
| store | builds the derived DuckDB store for those 62 series | 6.6 |
| setups | held-out setups test, league plans and team plans (`scripts/setups.py`, parts verdict, league, product) | 43.2 |
| timing | cast-time summary | 1.5 |
| calibrate | throw-model calibration on the subset | 16.7 |
| ellipse | 68/90% error-ellipse coverage on the subset | 7.4 |
| serve | API + UI up, canned view V1 answering | 1.8 |
| **total** | **pipeline start to served, excluding install** | **143.2** (budget 600) |

Machine: Apple Silicon Mac, 10 CPUs, Python 3.11. The dependency install (`uv sync --frozen`) is timed separately and
is not part of the budget: 1.0 s on that run, because uv's download cache on that machine was already warm. A first
install on a machine that has never downloaded these packages will take longer. We have not measured that case.

The selection step is the slowest stage because decompressing GRID feeds is the costly part. It scales with your CPU
count (`--workers`, default `min(8, CPUs)`). From the day-0 measurement, a single process would take about 7 minutes
for the same 62 series ([`docs/DAY0.md`](DAY0.md), check 3c re-scope). That run did not measure the later stages
single-process.

## Where it writes

Demo pipeline outputs go to `LANDFALL_DEMO_DIR` from the shell (default `~/Data/landfall-derived/demo`), which must be
outside both the repo and the GRID starter. The demo ignores `LANDFALL_DERIVED_DIR` and `LANDFALL_DEMO_DIR` in `.env`.
The committed full-scope evidence in `evidence/` is never touched by `make demo`: the demo's
own aggregates and timings go to `$LANDFALL_DEMO_DIR/evidence/`. Dependency installation also writes to `.venv` and uv's
cache; `.venv` is ignored by git. Delete the demo folder to start from scratch. A second run can reuse its extract cache;
when that cache is nonempty the banner says "not a clean run".

The default port is 3107. To choose another, set `PORT` in the shell or on the make command line, for example
`PORT=3108 make demo`. A `PORT` value in `.env` does not set the port for `make demo` or `make app-full`.
After installing dependencies, the demo validates the starter path first: it requires `val/series.csv`,
`val-ability-supplements` and `meta/games.csv`, and reports a configuration error if they are missing. If the path is
valid but the chosen port is busy, it stops and names the port; an empty demo directory may already have been created.
The Python CLI exits 2 for a configuration error, 3 for a busy port, or 4 when the API exits during start-up or does not
answer within 60 s; make reports any recipe failure as exit 2.
It never falls back to another port.

Run `uv run python -m scripts.demo --help` for the CLI options. For example,
`DEMO_ARGS="--workers 4 --exit-when-served" make demo` sets the worker count and stops the server as soon as the
first canned view answers. `--install-started` is used by `make demo` for dependency timing; `--record` is the author
step below. The 96-series cap is fixed in the demo; `DEMO_MAX_SERIES` is not an environment setting.

## The demo subset rule

Computed from your clone's `val/series.csv` and `meta/*.csv`. No series ids are committed. This is the day-0 check 3c
rule after its recorded re-scope ([`docs/DAY0.md`](DAY0.md)), and the code is `scripts/day0/checks.py` `demo_subset`:

1. Cloud9 Game Changers is resolved once from `meta/teams.csv` (`name` or `other_names` = "Cloud9 GC"), never from the
   broadcast `teams` string.
2. A series qualifies if it has an ability supplement, every game is `session_valid`, it belongs to a Game Changers
   event, and its supplement is 5 Hz.
3. Qualifying Cloud9 GC series enter first, most recent first, up to the cap (9 on the starter as cloned for this event).
4. Cloud9 GC's opponents are ranked by qualifying series against Cloud9 GC (most first, then the most recent). The rule
   takes each opponent's qualifying series, against anyone, most recent first, one opponent at a time up to the cap of
   96 series. After each opponent it checks whether >= 2 maps have >= 30 casts across the five day-0 candidate abilities,
   that opponent has a post-plant group of >= 5 rounds, and shock bolt or snake bite has >= 100 damage-evidenced casts.
   It also stops if the cap or the list of opponents is exhausted.

On the starter used here, the rule picks 62 series: 9 Cloud9 GC and 6 opponents. `make demo` reads the extract of a
series only when the rule might pick it, so it decompresses those 62 and no others. We checked that this lazy
version picks the same rows, in the same order, as the day-0 run that extracted all 856.

## The three canned views (picked by rule, never by K)

The scope bar at the top shows them. The rule is in `api/engine.py` `demo_views()` and in the tooltip on "Canned views":

- **V1, opponent plan.** The post-plant scope × opponent with the most rounds (>= 5). The app opens here with the
  clearing plan already drawn; "Watch every cast in order" plays the reveal (it was labelled "Play the plant clock" when the b-roll was recorded).
- **V2, calibration.** The calibration page for V1's ability: the throw model's held-out miss against its baselines,
  and whether the error ellipses hold what they claim.
- **V3, self-scout.** Cloud9 GC's scope with the most of its own rounds.

What they showed on that run (demo scope, figures in [`evidence/demo_scope.json`](../evidence/demo_scope.json) beside
the same scopes at full scope):

- **V1:** "Clear these 3 spots" (shock bolt, defenders, after the plant). The 3 spots cover 24 of 57 rounds on the
  series used to pick them. On held-out series the rate is 33.3% (95% interval 22.2 to 43.9; 57 rounds, 26 series).
  The chosen opponent threw from them in 7 of its 21 rounds. At full scope the same scope also names 3 spots, held out
  at 23.1% over 654 rounds and 282 series.
- **V2:** the gate fails at demo scope as it does at full scope. On 442 evidenced casts the throw model misses by a
  median of 7.2 m and a constant-range guess by 6.8 m, so the landing layer stays off.
- **V3:** Cloud9 GC threw its snake bite from 3 spots in 18 of 35 rounds (7 series, before the plant, attacking), and
  all 3 are league spots too. Held out series by series, our own past spots and the league's caught the same 13 of
  35 rounds. At full scope one of the three spots is Cloud9 GC's alone. Held out the same way, our spots caught 15 of
  35 and the league's 12 of 35, a gap of +8.6 points with a 95% interval of -3.0 to +17.1, so it is not settled.

The demo subset is small on purpose. Every card says how many rounds and series stand behind it, and the scope bar
says "Demo scope". Any screenshot or video we publish from the full data is built by the same code on all series
(full scope) and will say so beside it.

## Full scope

The same code on every series with a supplement (about 20 minutes for the first extract, then a few minutes per step):

```bash
make day0 && make store && make setups && make calibrate && make ellipse && make preplant && make app-full
```

## Names

Opponents are shown as "Opponent A, B, ...", ordered by series count. Cloud9 GC is named because the self-scout tab is
about it. `LANDFALL_NAMES=real make demo` shows the names from your clone's `meta/teams.csv`, on your machine only.

## Author step (not needed to run)

After a clean-clone run, export `STL_DATA_DIR` and `LANDFALL_DEMO_DIR` in your shell as the starter and finished demo
directories, and build the full-scope stores via `make store` and `make setups`. Then run
`uv run python -m scripts.demo --record "$LANDFALL_DEMO_DIR"`. It reads those stores and the finished demo's stores and
timings, and writes `evidence/bench.json` and `evidence/demo_scope.json` in the repo (aggregates only; it refuses
id-like strings).
