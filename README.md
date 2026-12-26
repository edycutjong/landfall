<div align="center">
  <img src="docs/assets/icon.svg" alt="landfall icon" width="120">
  <h1>landfall 🎯</h1>
  <p><em>Which spots to clear first, with the sample size and a held-out check.</em></p>
  <img src="docs/assets/readme-hero-animated.svg" alt="landfall: blue cast points pile up; red rings ink in around the usual spots to clear; the strays fade." width="100%">
  <br/>
  <p>A VALORANT scouting app for coaches, built on your own clone of the GRID data for <b>Sky's the Limit 2026 (Cloud9 x JetBrains), Category 1</b>.<br/>
  <b>The result:</b> for each map and side it names up to 3 origin spots for an ability, each with its round count. On series held out from picking them, the post-plant Sova shock-bolt spots held <b>18.1%</b> of team-rounds (24.4% on the series they were picked from; 3,297 team-rounds, 569 series; <a href="docs/SETUPS.md">SETUPS.md</a>). It is a league-wide plan: a team's own spots were not measurably better than the league's (15.4% vs 16.5%). Before the plant, 1 of 14 setup abilities held up as a team habit on later series: Viper's toxic screen (in later rounds with that cast, teams' own earlier spots were the origin in 72.8% vs the league's 68.0%; 3,143 rounds). Pooled over all 14 the edge is small and fragile; a date-ordered stability check, not a confirmation (<a href="docs/PREPLANT.md">PREPLANT.md</a>).<br/>
  <b>Self-scout, Cloud9 GC</b> (one view: snake bite, before the plant, attacking, 7 series): no edge we can prove (held out, our spots caught 15 of 35 rounds, the league's 12 of 35; 95% interval -3.0 to +17.1 points).<br/>
  Our own throw model failed its pre-registered test, so no landing is drawn. <a href="#-jetbrains-tools-what-each-tool-did">JetBrains: 6 Junie CLI tasks, commits listed below.</a></p>

  [![Devpost](https://img.shields.io/badge/Devpost-Sky's_the_Limit_2026-003e54?style=for-the-badge)](https://cloud9.devpost.com/)
  [![No GRID clone?](https://img.shields.io/badge/🧪_No_GRID_clone%3F-make_demo--synthetic_(30_s)-06b6d4?style=for-the-badge)](docs/DEMO.md)
  [![Architecture](https://img.shields.io/badge/🏗️_Architecture-as_built-8b5cf6?style=for-the-badge)](docs/ARCHITECTURE.md)

  ![Python](https://img.shields.io/badge/Python_3.11--3.12-3776AB?style=flat&logo=python&logoColor=white)
  ![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?style=flat&logo=duckdb&logoColor=black)
  ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)
  ![React](https://img.shields.io/badge/React_19-20232A?style=flat&logo=react&logoColor=61DAFB)
  ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat&logo=typescript&logoColor=white)
  [![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

</div>

---

## 📸 See it in Action

<p align="center">
  <img src="docs/broll.gif" alt="landfall on an invented league: Replay the plant clock, invented casts rain in, three red rings lock onto the spots to clear, then the whole answer with its held-out check" width="100%">
  <br><sub>Recorded on <code>make demo-synthetic</code>: invented data, not GRID. No number or verdict in this loop is a real result;
  the pointer and the caption bar under the app are added for the clip, and the camera moves are crops of the real screen.
  On GRID data, held-out tests found no team habit for post-plant snake bite (team 7.7%, league 7.5%, 979 rounds;
  <a href="docs/SETUPS.md">SETUPS.md</a>).</sub>
</p>

## 💡 The Problem & Solution

### The Problem

GRID's ability supplement says **where an ability was cast from** and where the caster was aiming, but never **where it
landed**. A coach preparing for an opponent wants "what should we clear first?", not a heat map.

### The Solution

landfall is a coach app with no typing and no chat box. It ships four views:

1. **Opponent clearing plan.** For a map, side and ability: up to 3 origin spots, each with its round count and series
   count, and a held-out check. At full scope the post-plant shock-bolt plan holds 18.1% of held-out team-rounds
   (12.3% for snake bite), and the card says so when a team's own habit is no better than the league's (it is not, for
   these two abilities: shock bolt team 15.4% vs league 16.5% of 1,472 rounds).
2. **Cloud9 GC self-scout** ("what do we give away?"), tested one series at a time with that series left out. Verdict: **not
   settled**. At full scope one of three snake-bite spots is Cloud9 GC's alone; held out, our spots caught 15 of 35 rounds
   and the league's 12 of 35 (95% interval -3.0 to +17.1 points, which includes zero) ([`docs/DEMO.md`](docs/DEMO.md)).
3. **Setup habits, before the plant** (team vs league). One opponent's own Viper toxic-screen spots (red rings) with the
   league's usual spots as dashed blue rings, any spot outside the league's usual ones named, with the middle half of its cast times and how often they also use the league's other spots, and the date-ordered
   check on the card, pooled over all teams: on series after 2026-04-03, in the rounds where a team cast toxic screen
   before the plant, its own earlier spots were the origin in 72.8% vs the league's 68.0% (+4.8 pp, 95% interval +1.7
   to +7.8; corrected for 14 abilities +0.4 to +8.8; 3,143 rounds, 99 series). Toxic screen is the only one of 14 setup
   abilities that passed, so it is the only one shown ([`docs/PREPLANT.md`](docs/PREPLANT.md)). `make demo` shows the
   committed full-data check, labelled as such; `make demo-synthetic` leaves this tab empty.
4. **Calibration page.** We also tried to infer the landing with a pre-registered throw model. It did not beat a
   constant-range guess (median miss 7.2 m shock bolt, 7.7 m snake bite), so the landing layer stays off and this page
   shows the miss.

## 🏗️ Architecture & Tech Stack

<a href="docs/ARCHITECTURE.md"><img src="docs/architecture.png" alt="landfall architecture as built: it maps where the utility is thrown from, and its own throw model failed its pre-registered test, so no landing is drawn. Your GRID clone streams into a derived DuckDB store outside the repo; the clearing plan (red; post-plant Sova shock bolt, one plan per map and side, 5 series folds: 18.1% of held-out team-rounds, 24.4% on the training folds) and the throw model (stamped GATE FAIL) read it; a local FastAPI server on 127.0.0.1:3107 serves the coach app, with no hosted copy; the scripts write only aggregates to evidence/*.json, and a pre-commit guard checks the names and sizes of the files being committed." width="100%"></a>

landfall maps where the utility is thrown from. Red is its call, from a method scored on series it never saw: 18.1% of
held-out post-plant shock-bolt team-rounds came from the plan's spots (24.4% on the training folds). The throw model
failed its pre-registered gate, so no landing is drawn. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) lists the files
behind each box, what the plate's numbers mean and what the drawing leaves out.

| Layer | What | Where |
|---|---|---|
| Ingest | streams the GRID extracts with `zstandard`, keeps `quality == ok`, writes a DuckDB store **outside** the repo | `ingest/`, `sql/` |
| Model | origin spots, held-out hit rates, pre-registered throw model, nested error ellipses | `model/`, `scripts/` |
| API | FastAPI on 127.0.0.1:3107, no hosted copy | `api/` |
| UI | React 19 + TypeScript + Vite, built UI committed in `web/dist` | `web/` |
| Evidence | aggregates only: counts, rates, distances | `evidence/*.json` |

## 🏆 JetBrains Tools: what each tool did

Stated from our run log, not from intention. The engine, the throw model and the app were **written by Claude Code**
(headless sessions, not a JetBrains tool). **Junie CLI** (26.11.4, run headless in this repo) wrote six bounded pieces;
each is a commit in this history. Junie wrote guards, scorers, ellipse primitives and tests, none of the app; Claude Code
wrote the rest. Commits are as Junie wrote them, except that the J3 commit also carries a Claude-written `docs/SETUPS.md` addendum; later fixes by Claude are named in the row.

| # | Commit | What Junie did | Where Junie was wrong or needed a correction |
|---|---|---|---|
| J1 | [`5521f65`](https://github.com/edycutjong/landfall/commit/5521f65) | pre-commit data guard + tests (`scripts/guard_no_data.py`) | Nothing wrong in review. The prompt missed archive and fitted-parameter file types; Claude added them in `3ab7742`. |
| J2 | [`6654268`](https://github.com/edycutjong/landfall/commit/6654268) | baselines + held-out scorer (`model/baselines.py`, `model/scoring.py`) | A Junie subagent first wrote a different API than asked, plus helpers outside the task, and the first smoke run broke; Junie's final pass replaced it with the requested API. |
| J3 | [`8c64913`](https://github.com/edycutjong/landfall/commit/8c64913) | property-based tests for the setups step (10, one strict xfail) | Its xfail was a real float-rounding defect (fixed in `ae8e3d4`). It missed a larger one: one-cast spots counted as "lineups" (`ae8e3d4`, found by reading the run's aggregates). No written final report. |
| J4 | [`b9941e7`](https://github.com/edycutjong/landfall/commit/b9941e7) | error-ellipse primitives `model/ellipse.py` + 36 tests | Right twice: it corrected our task prompt (a Gaussian radius over-covers Student-t errors with a second-moment shape) and flagged that shape and radius share residuals; we disclosed that in [`docs/ELLIPSE.md`](docs/ELLIPSE.md). |
| J5 | [`4339491`](https://github.com/edycutjong/landfall/commit/4339491) | 15 API tests on a synthetic store (`tests/test_api.py`; 20 tests there now) | Its brute-force check assumes well-separated spots, so overlapping spots are not exercised. |
| J6 | [`bd5f7c1`](https://github.com/edycutjong/landfall/commit/bd5f7c1) | judge-path dry run with no data; `tests/test_demo_cli.py`, docs corrected | Found real doc/code mismatches we had written. It dropped the README test count instead of updating it, and did not run the full suite (it said so). Claude restored the count and fixed the `--record` traceback in `e439e45`. |

**Not done:** no human session in PyCharm, DataGrip, WebStorm or Air is recorded for this project, so there is no `.idea`,
`.junie` or `.air` folder in this repo and we claim none.

## 📊 Engineering Rigor

| Check | Result |
|---|---|
| Python tests (`make test`) | 274, synthetic fixtures only |
| UI tests (`cd web && npx vitest run`) | 40 |
| Judge fast path, GRID clone | 143.2 s from `make demo` to served, **warm uv cache, 62-series subset**, one clean run ([`evidence/bench.json`](evidence/bench.json)) |
| No-data path | `make demo-synthetic`, 30.2 s, invented league ([`evidence/bench_synthetic.json`](evidence/bench_synthetic.json)) |
| Data guard | pre-commit hook blocks data, archives and fitted-parameter files |

### Honest limits

1. The throw model failed its pre-registered bar (below the constant-range baseline), so no landing is shown.
2. For shock bolt and snake bite a team's own spots were not measurably better than the league's, so the card names the
   map's usual spots, not the team's.
3. Three spots cover about a quarter of post-plant shock-bolt team-rounds at a 2.5 m radius, and under a fifth for snake bite.
4. The opponent card serves two abilities and the habit view one. A context look at 79 other abilities pointed at
   pre-plant setup utility; a date-ordered check of 14 setup abilities (chosen by a written rule, protocol committed
   first) found the pooled edge small and fragile (+1.9 pp, gone at a 50% cut), every context gap smaller on later
   series, and only toxic screen passing. It is a stability check on series that look had already seen, not a
   confirmation, and the origin is where the player stood, not where the device went ([`docs/PREPLANT.md`](docs/PREPLANT.md)).
5. Error ellipses are the right size on average but are long lanes (19-29 m), not spots.
6. The 143 s figure is one warm-cache run on 62 series, not a promise for a cold install.
7. CI is written ([`ci.yml`](.github/workflows/ci.yml)); its job is gated to run only once the repo is public, so no CI job has executed yet (every push so far was skipped).

## 🚀 Getting Started

**Fast path (judges):** one command, no Node needed. Requires Python 3.11 or 3.12, uv and **your own GRID starter
clone**: `make demo` reads it through `STL_DATA_DIR`. Details, timings and the subset rule: [`docs/DEMO.md`](docs/DEMO.md).

```bash
git clone https://github.com/edycutjong/landfall && cd landfall
STL_DATA_DIR=/path/to/your/stl-hackathon-2026-grid-starter make demo   # 143.2 s, warm uv cache, 62-series subset
```

**No GRID clone?** `make demo-synthetic` serves the same app on an invented league (the Setup habits tab stays empty:
invented data has no setup utility, and real GRID figures are never shown there), with a permanent
"SYNTHETIC DATA — not GRID" banner (30.2 s). Every number it shows is invented.

**Full scope** (every series with a supplement):

```bash
cp .env.example .env      # if you don't already have .env; then set STL_DATA_DIR to your GRID clone
make setup                # uv sync + pre-commit data guard
make test                 # unit tests, synthetic fixtures
make day0                 # day-0 checks on your clone (~20 min on first run); aggregates only, id-like strings are blocked
make store                # derived DuckDB store outside the repo (about 15 s on 8 processes once the day-0 extracts exist; `evidence/store.json`)
make calibrate            # pre-registered calibration + diagnostics + the post-hoc range curve (calibration step 21.7 s, `evidence/calibration.json`; diagnostics and post-hoc curve not timed)
make setups               # held-out setups test, league card, timing, setup tables outside the repo (~12-20 min: recorded part times sum to ~11.4 min; one earlier run took 19 min)
make ellipse              # nested 68/90% error-ellipse coverage, aggregates to evidence/ (~1 min; recorded runs took 37 and 51 s)
make preplant             # pre-plant setup-utility check, date-ordered, then its post-hoc checks (docs/PREPLANT.md; 17.8 s + 10.9 s after make setups)
make app-full             # serve the full-scope store on http://127.0.0.1:3107 by default (make app also rebuilds the UI; needs Node)
```

### Data licence boundary

The Junie tasks ran on synthetic fixtures and read no GRID file, and Claude Code sessions were told to print aggregates only (a rule we set, not one a tool enforces); they wrote and ran code that read the data.

This repo contains code, documentation and aggregate results (`evidence/`: counts, rates, distances; no rows,
coordinates or identifiers, and no fitted model parameters). The GRID data is licensed to each participant and is
never committed here:

- Point `STL_DATA_DIR` at your own clone of the official data starter (kept outside this repo).
- Derived data goes to `LANDFALL_DERIVED_DIR` (default `~/Data/landfall-derived`), also outside the repo; the code refuses a
  path inside it.
- `.gitignore` blocks data and derived file types; tests and CI run on synthetic fixtures only.

## 📜 Results log (dated, newest first)

Each result links the protocol we committed before running it. (Measured on the full GRID data, on matches each
model had not learned from.)

**Pre-plant setup utility (26 Dec 2026): the team habit mostly does not last; toxic screen does.** The 25 Dec context
look had found the largest team-vs-league gaps before the plant, on setup utility. We wrote a protocol first
([`d13aba2`](https://github.com/edycutjong/landfall/commit/d13aba2)): 14 abilities that leave a persistent device, picked
by a written rule from the 79 names, learned on the 507 series up to 2026-04-03 and scored on the 216 after it, with the
setups test's spot and hit rules. Pooled, teams' own spots beat the league's by +1.9 pp [+0.3, +3.6] (45.0% vs 43.2%,
16,262 rounds, 142 series), which passes the pre-registered rule, but at a 50% cut it is +0.4 pp [-0.9, +1.5]. All 14
gaps are smaller than in the context look: Viper poison cloud falls from +16.2 to +4.9 pp and does not pass its
corrected test. Only Viper toxic screen passes (72.8% vs 68.0%, +4.8 pp, corrected interval +0.4 to +8.8, 3,143 rounds,
99 series), and the app shows it as the habit view. For arc rose a team's own spots did worse than the league's
(-5.9 pp). The context look had already seen these series, so this is a stability check, not a confirmation.
Protocol, results and caveats: [`docs/PREPLANT.md`](docs/PREPLANT.md); figures in [`evidence/preplant.json`](evidence/preplant.json).

**Error ellipses (25 Dec 2026): the right size on average, but long and thin.** Each ellipse is built without the
matches it is tested on (nested folds), and its size comes from those other matches' errors rather than from a
bell-curve assumption. On matches it had not seen, the damage evidence fell inside the 68% ellipse about 69 times in
100 for shock bolt with the throw model (0.686 [0.668, 0.704]; 90% ellipse 0.900 [0.889, 0.912]; 3,786 throws, 578
series) and about 67 in 100 for snake bite (0.666 [0.648, 0.684]; 0.888 [0.875, 0.902]; 3,274 throws, 535 series); the
same holds for the two simpler estimators, and a bell-curve radius misses in 5 of 6 cases. Two limits: only throws with
a matching enemy hit within 25 degrees of the aim count (14% of shock bolts, 24% of snake bites, about a quarter of
those hits estimated unrelated), and that gate caps the sideways error by construction. The 68% ellipse reaches about
5-6 m either side of the aim and 9-14 m short or long, so it marks a lane 19-29 m long, not a spot. A correctly sized
ellipse is expected from this method for almost any estimator, and it does not make the throw model's point estimate
any better (still FAIL, below). Protocol (committed before the code), results and caveats:
[`docs/ELLIPSE.md`](docs/ELLIPSE.md); figures in [`evidence/ellipse.json`](evidence/ellipse.json).

**Setups test (25 Dec 2026): team-specific setups are NOT supported for Sova shock bolt or Viper snake bite.** On
series held out from learning (random folds, not date order), counting the rounds in which a team threw a post-plant
shock bolt, its own spots from its other series were the origin in 15.4%, and the other teams' usual spots on that map
and side in 16.5% (difference -1.1 pp [-3.0, +0.9], 1,472 rounds, 374 series); snake bite and both pre-plant rows are
not measurably better than the league either (at the pre-registered 2.5 m radius; at 1.5 m both pre-plant rows pass by
about 1 pp). So for these abilities the card the app will show is where the ability is usually thrown from on that
map and side, with its held-out hit rate (all teams, up to 3 spots: 18.1% of post-plant shock-bolt team-rounds, 12.3%
for snake bite), naming no team. At a 2.5 m spot radius, three spots cover about a quarter of post-plant shock-bolt
team-rounds and under a fifth of post-plant snake-bite ones even on the rounds they were learned from. A context run over 79
other abilities finds team-specific spots almost only before the plant (36 of 38 passing rows); the largest gaps are on
setup utility (Viper poison cloud: team 68.8% vs league 52.6%, 14,071 rounds; on later series it shrank to +4.9 pp and
did not pass, see the 26 Dec entry above). Protocol (committed before the run),
results, errata and caveats: [`docs/SETUPS.md`](docs/SETUPS.md); figures in [`evidence/setups.json`](evidence/setups.json)
and [`evidence/timing.json`](evidence/timing.json).

**First calibration (25 Dec 2026): the pre-registered throw model FAILS its bar.** On series it never saw, the
3-parameter ballistic model misses the damage-evidenced landing proxy by a median of 7.22 m (Sova shock bolt) and
7.70 m (Viper snake bite), scored on corridor-gate evidence (3,786 and 3,274 casts). That is not better than a
constant "median distance along the aim" (7.07 m, 6.70 m); the bar was <= 6 m and better than both baselines. The
distance to the damaged enemy levels off near 25 m as pitch rises, which a simple arc does not (placebo evidence levels
off too, so the cause is not established). One post-hoc range curve that levels off scores 5.66 m for snake bite and
6.44 m for shock bolt, but for snake bite a plain aim-ray from 2.0 m eye height does about as well (5.80 m). Protocol (committed before the fit),
results, a corrected fold bug and caveats: [`docs/CALIBRATION.md`](docs/CALIBRATION.md); figures in
[`evidence/calibration.json`](evidence/calibration.json).

**Day 0's three kill checks passed on the full GRID data (25 Dec 2026).** The pass rules were committed before any
attribution or clustering result existed ([`docs/DAY0.md`](docs/DAY0.md); figures in
[`evidence/day0.json`](evidence/day0.json)):

- Sampled damage events carry the victim's position (100.00% of 50,277, from 40 feeds) but no weapon or ability
  field. So a cast counts as damage-evidenced only through a time + radius gate, and three placebo gates check that.
- 2 of the 5 candidate abilities pass every gate: Sova shock bolt (1,098 evidenced casts) and Viper snake bite (787).
- Caveats: origin clusters do not clearly beat a shuffled-position null on most (ability, map) pairs (under 1.5x on
  27 of 43), so no setup is named until a spot is shown to recur across series (tested since: see the setups result above). The gate's own
  evidence cannot score the throw model's error, so that error was measured on corridor evidence the gate did not
  select (above).


## 📄 License

MIT for the code (see [LICENSE](LICENSE)). The GRID data is not covered and is not included.
