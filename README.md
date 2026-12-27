<div align="center">
  <img src="docs/assets/icon-animated.svg" alt="landfall icon" width="144">
  <h1>landfall 🎯</h1>
  <p><em>Where VALORANT players stand to set up and throw utility, with the sample size and a held-out check.</em></p>
  <img src="docs/assets/readme-hero-animated.svg" alt="landfall: blue cast points pile up; red rings ink in around the usual spots to clear; the strays fade." width="100%">
  <br/>

  [![Live demo](https://img.shields.io/badge/🚀_Live_demo-real_results-06b6d4?style=for-the-badge)](https://landfall.edycu.dev/)
  [![Demo video](https://img.shields.io/badge/🎬_Demo-Video-ef4444?style=for-the-badge)](https://youtu.be/1wLy4ykpeJo)
  [![For judges](https://img.shields.io/badge/⏱️_For_judges-30_seconds-f59e0b?style=for-the-badge)](JUDGE.md)
  [![Devpost](https://img.shields.io/badge/Devpost-Sky's_the_Limit_2026-003e54?style=for-the-badge)](https://devpost.com/software/landfall-h8jfnz)
  [![Architecture](https://img.shields.io/badge/🏗️_Architecture-as_built-8b5cf6?style=for-the-badge)](https://landfall.edycu.dev/architecture.html)
  [![dev.to article](https://img.shields.io/badge/dev.to-The_AI_story-0A0A0A?style=for-the-badge&logo=devdotto&logoColor=white)](https://dev.to/edycutjong/junie-told-us-our-test-was-false-six-junie-cli-tasks-on-a-scouting-app-and-where-the-ai-was-wrong-1i7h)
  [![X post](https://img.shields.io/badge/Post-landfall-000000?style=for-the-badge&logo=x&logoColor=white)](https://x.com/edycutjong/status/2137054778920505491)

  ![Python](https://img.shields.io/badge/Python_3.11--3.12-3776AB?style=flat&logo=python&logoColor=white)
  ![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?style=flat&logo=duckdb&logoColor=black)
  ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white)
  ![React](https://img.shields.io/badge/React_19-20232A?style=flat&logo=react&logoColor=61DAFB)
  ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat&logo=typescript&logoColor=white)
  [![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)
  [![CI](https://github.com/edycutjong/landfall/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/edycutjong/landfall/actions/workflows/ci.yml)
  [![Release](https://img.shields.io/github/v/release/edycutjong/landfall?sort=semver)](https://github.com/edycutjong/landfall/releases/latest)

  [![Open in GitHub Codespaces](https://img.shields.io/badge/Codespaces-open-24292f?style=for-the-badge&logo=github)](https://codespaces.new/edycutjong/landfall?quickstart=1)

  <p>A VALORANT scouting app for coaches, built on your own clone of the GRID data for <b>Sky's the Limit 2026 (Cloud9 x JetBrains), Category 1</b>.<br/>
  <b>Not tied to one roster:</b> the league plan is learned from every team in the data, so any VALORANT team can use it.<br/>
  A coach asks what to clear first; GRID says where the player stood, never where the utility ended up.<br/>
  <b>What a coach gets:</b> pick a map, side and ability; landfall names up to 3 spots players use it from, each with its round count and when the middle half of the casts happen. <b>Placeables come first</b>, because the Category 1 brief gives them priority: Cypher trapwire, Killjoy alarmbot, Vyse shear, Chamber trademark. Every league plan is checked on series held out from learning: usual trapwire spots re-picked without them held <b>45.0%</b> of 21,113 team-rounds, all maps and sides pooled; Haven attack, the scope with the most rounds and the one the app opens on, held 65.5% of 4,784 (<a href="docs/SETUPS.md">SETUPS.md</a>).<br/>
  <b>It also says no.</b> Before the plant, 1 of 14 setup abilities held up as a team habit on later series: Viper's toxic screen (in later rounds with that cast, teams' own earlier spots were the origin in 72.8% vs the league's 68.0%; 3,143 rounds). Pooled over all 14 the edge is small and fragile; a date-ordered stability check, not a confirmation (<a href="docs/PREPLANT.md">PREPLANT.md</a>). For the four placeables no team habit passed that check, so their cards show the league's spots. After the plant, for shock bolt and snake bite, the same: on random held-out series a team's own spots were not measurably better (shock bolt 15.4% vs 16.5%; snake bite 7.7% vs 7.5%). <b>Self-scout, with Cloud9 GC's past matches as the example</b> (one view: shear, Lotus, attacking, 7 series): no edge we can prove (held out, the team's own spots caught 46 of 70 rounds, the league's 41 of 70; 95% interval -4.5 to +20.6 points).<br/>
  Our own throw model failed its pre-registered test, so landfall draws where the player stood, never where the utility lands or the device sits, and its Calibration page shows the miss. <a href="#-jetbrains-tools-what-each-tool-did">JetBrains: 6 Junie CLI tasks, commits listed below.</a></p>

</div>

---

## 📸 See it in Action

**[Open the live demo](https://landfall.edycu.dev/)** (nothing to install). It shows our results on the hackathon's GRID data, all 856 series, with
opponents anonymised. It is a saved copy: spots, counts, held-out rates and the plotted cast marks, made by [`scripts/export_static.py`](scripts/export_static.py).
There is no GRID file in it and no player, series or team id. Those saved files are on the demo site only, not in this repo. The [invented-data version](https://edycutjong.github.io/landfall/) is the same app on the league `make demo-synthetic` makes up.
[Watch the video](https://youtu.be/1wLy4ykpeJo) (2:50; recorded on the live demo with real results).

<p align="center">
  <img src="docs/broll.gif" alt="landfall live demo, Cypher trapwire on Haven attack: Replay every cast in order, the casts appear by the round clock, then three red rings close on the usual spots, each with its round count" width="100%">
  <br><sub>Real results, cut from the demo video: Cypher trapwire, Haven, attack, before the plant. The three spots were used in 2,054, 1,192 and 1,202
  of 4,784 team-rounds. The caption bar and the camera crop are added for the clip, and the last frame is held.</sub>
</p>

## 💡 The Problem & Solution

### The Problem

A coach preparing for an opponent wants "what should we clear first?", not a heat map. GRID's ability supplement says
**where an ability was cast from** and where the caster was aiming, but never **where it landed**.

### The Solution

landfall is a coach app with no typing and no chat box. It ships four views:

1. **Opponent plan.** For a map, side and ability: up to 3 spots, each with its round count and series count, and a
   held-out check. Six abilities: four placeables before the plant, and shock bolt and snake bite before and after it.

   | Usual spots, all maps and sides pooled | Held-out team-rounds with a cast from them | Rounds (series) |
   |---|---|---|
   | Cypher trapwire, before the plant | 45.0% [43.9, 46.2] | 21,113 (521) |
   | Chamber trademark, before the plant | 39.4% [37.4, 41.5] | 7,045 (258) |
   | Killjoy alarmbot, before the plant | 37.8% [35.8, 39.7] | 10,160 (375) |
   | Vyse shear, before the plant | 37.1% [35.9, 38.5] | 14,051 (444) |
   | Sova shock bolt, after the plant | 18.1% [16.8, 19.4] | 3,297 (569) |
   | Viper snake bite, after the plant | 12.3% [11.0, 13.5] | 2,555 (515) |

   Pick an opponent and the card counts that team's own rounds from the same spots. It claims no team habit for any of
   the six, because none passed its held-out check.
2. **Self-scout** (a team checks its own habits). The example is Cloud9 GC's past matches in the GRID data, tested one series at
   a time with that series left out. Verdict: **not settled**. For shear on Lotus attack, one of the team's three spots is not a
   league spot; held out, its own spots caught 46 of 70 rounds
   and the league's 41 of 70 (95% interval -4.5 to +20.6 points, which includes zero) ([`docs/DEMO.md`](docs/DEMO.md)).
3. **Setup habits, before the plant** (team vs league). One opponent's own Viper toxic-screen spots (red rings) with the
   league's usual spots as dashed blue rings, any spot outside the league's usual ones named, with the middle half of its cast times and how often they also use the league's other spots, and the date-ordered
   check on the card, pooled over all teams: on series after 2026-04-03, in the rounds where a team cast toxic screen
   before the plant, its own earlier spots were the origin in 72.8% vs the league's 68.0% (+4.8 pp, 95% interval +1.7
   to +7.8; corrected for 14 abilities +0.4 to +8.8; 3,143 rounds, 99 series). Toxic screen is the only one of 14 setup
   abilities that passed, so it is the only one shown as a team habit ([`docs/PREPLANT.md`](docs/PREPLANT.md)). `make demo` shows the
   committed full-data check, labelled as such; `make demo-synthetic` leaves this tab empty.
4. **Calibration page.** We also tried to infer the landing with a pre-registered throw model. It did not beat a
   constant-range guess (median miss 7.2 m shock bolt, 7.7 m snake bite), so the landing layer stays off and this page
   shows the miss.

On the opponent card an **evidence floor** slider hides spots used in fewer rounds than you choose and redoes every
count live; the held-out figure then stays on screen struck through and stamped *withheld*, because it scored the full
rule, not the shorter list. **Print card** gives the players a paper call sheet: tabs, controls and the slider are left
off the page. On the opponent card the settled map plate carries its own title: map, ability, side, phase and where the numbers come
from, then the decision with its held-out check (league only) or with the picked opponent's rounds from those spots, so a
crop of the map still says what it shows.

## 🏗️ Architecture & Tech Stack

<a href="https://landfall.edycu.dev/architecture.html"><img src="docs/architecture.png" alt="landfall architecture, drawn before the placeables were added: it maps where the utility is thrown from, and its own throw model failed its pre-registered test, so no landing is drawn. Your GRID clone streams into a derived DuckDB store outside the repo; the clearing plan (red; post-plant Sova shock bolt, one plan per map and side, 5 series folds: 18.1% of held-out team-rounds, 24.4% on the training folds) and the throw model (stamped GATE FAIL) read it; a local FastAPI server on 127.0.0.1:3107 serves the coach app, and only derived results are hosted, never a GRID file; the scripts write only aggregates to evidence/*.json, and a pre-commit guard checks the names and sizes of the files being committed." width="100%"></a>

landfall maps where the player stood. Red is its call, from a method scored on held-out series (plans re-picked without a series; the drawn plan uses all series): 18.1% of
post-plant shock-bolt team-rounds, all maps and sides pooled, came from the plan's spots (24.4% on the training folds). The throw model
failed its pre-registered gate, so no landing is drawn. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) lists the files
behind each box, what the plate's numbers mean and what the drawing leaves out.

| Layer | What | Where |
|---|---|---|
| Ingest | streams the GRID extracts with `zstandard`, keeps `quality == ok`, writes a DuckDB store **outside** the repo | `ingest/`, `sql/` |
| Model | origin spots, held-out hit rates, pre-registered throw model, nested error ellipses | `model/`, `scripts/` |
| API | FastAPI on 127.0.0.1:3107. The [live demo](https://landfall.edycu.dev/) and its [invented-data version](https://edycutjong.github.io/landfall/) have no server: their answers are files saved from this API | `api/`, `scripts/export_static.py` |
| UI | React 19 + TypeScript + Vite, built UI committed in `web/dist` | `web/` |
| Evidence | aggregates only: counts, rates, distances | `evidence/*.json` |

## 🏆 JetBrains Tools: what each tool did

Six bounded Junie CLI tasks, each a commit below, with what we had to correct or note. In J4 it corrected our own task
prompt (with a second-moment shape, a 90% Gaussian radius over-covers Student-t3 errors).

| # | Commit | What Junie did | Where Junie was wrong or needed a correction |
|---|---|---|---|
| J1 | [`5521f65`](https://github.com/edycutjong/landfall/commit/5521f65) | pre-commit data guard + tests (`scripts/guard_no_data.py`) | Nothing wrong in review. The prompt missed archive and fitted-parameter file types; Claude added them in `3ab7742`. |
| J2 | [`15ee02e`](https://github.com/edycutjong/landfall/commit/15ee02e) | baselines + held-out scorer (`model/baselines.py`, `model/scoring.py`) | A Junie subagent first wrote a different API than asked, plus helpers outside the task, and the first smoke run broke; Junie's final pass replaced it with the requested API. |
| J3 | [`988c3b0`](https://github.com/edycutjong/landfall/commit/988c3b0) | property-based tests for the setups step (10, one strict xfail) | Its xfail was a real float-rounding defect (fixed in `7f1abf0`). It missed a larger one: one-cast spots counted as "lineups" (`7f1abf0`, found by reading the run's aggregates). No written final report. |
| J4 | [`30b13dc`](https://github.com/edycutjong/landfall/commit/30b13dc) | error-ellipse primitives `model/ellipse.py` + 36 tests | Right twice: it corrected our task prompt (a Gaussian radius over-covers Student-t errors with a second-moment shape) and flagged that shape and radius share residuals; we disclosed that in [`docs/ELLIPSE.md`](docs/ELLIPSE.md). |
| J5 | [`2485b9a`](https://github.com/edycutjong/landfall/commit/2485b9a) | 15 API tests on a synthetic store (`tests/test_api.py`; 21 tests there now) | Its brute-force check assumes well-separated spots, so overlapping spots are not exercised. |
| J6 | [`11ee573`](https://github.com/edycutjong/landfall/commit/11ee573) | judge-path dry run with no data; `tests/test_demo_cli.py`, docs corrected | Found real doc/code mismatches we had written. It dropped the README test count instead of updating it, and did not run the full suite (it said so). Claude restored the count and fixed the `--record` traceback in `1c83dc9`. |

Stated from our run log, not from intention. The engine, the throw model and the app were **written by Claude Code**
(headless sessions, not a JetBrains tool). **Junie CLI** (26.11.4, run headless in this repo) wrote six bounded pieces;
each is a commit in this history. Junie wrote guards, scorers, ellipse primitives and tests, none of the app; Claude Code
wrote the rest. Commits are as Junie wrote them, except that the J3 commit also carries a Claude-written `docs/SETUPS.md` addendum; later fixes by Claude are named in the row.

The longer account, including how the Claude Code chain worked and where it was wrong, is in [`AI_SHOWCASE.md`](AI_SHOWCASE.md).

**PyCharm inspection, no session:** Claude Code ran PyCharm 2026.3's inspection from the command line on `model/`: 24 problems
reported, 2 fixed (an unused parameter and redundant parentheses) ([`evidence/pycharm_inspection.json`](evidence/pycharm_inspection.json)).

**Not done:** no human session in PyCharm, DataGrip, WebStorm or Air is recorded for this project, so there is no `.idea`,
`.junie` or `.air` folder in this repo and we claim none.

## 📊 Engineering Rigor

| Check | Result |
|---|---|
| Python tests (`make test`) | 292: synthetic fixtures. 2 of them need the live demo's saved answers, so they run only on the author's machine: the league cards repeat the committed held-out figures, and no answer holds an id-like string |
| UI tests (`cd web && npx vitest run`) | 60 |
| Browser tests (`make e2e`) | 6 tests, each run on the app and on the hosted invented league, and by the author on the live demo's build before an upload: every ability, phase, side, map and opponent must answer without an error |
| Hosted builds, served locally (Lighthouse, desktop, 3 runs each) | performance 88-92 (live demo) and 99 (invented data); accessibility, best practices and SEO 100 on both ([`evidence/lighthouse.json`](evidence/lighthouse.json)) |
| Judge fast path, GRID clone | 76.0 s from `make demo` to served, **warm uv cache, 62-series subset**, empty output folder, one run on 27 Dec ([`evidence/bench.json`](evidence/bench.json)) |
| No-data path | `make demo-synthetic`, 35.3 s, invented league ([`evidence/bench_synthetic.json`](evidence/bench_synthetic.json)) |
| Data guard | pre-commit hook blocks data, archives and fitted-parameter files |

### Honest limits

1. The throw model failed its pre-registered bar (it did not beat the constant-range baseline: 7.22 vs 7.07 m for shock bolt, difference interval -0.11 to +0.44 m, which includes 0; 7.70 vs 6.70 m for snake bite), so no landing is shown.
2. For shock bolt and snake bite a team's own spots were not measurably better than the league's, so the card names the
   map's usual spots, not the team's.
3. At a 2.5 m radius the plan's spots held 18.1% of held-out post-plant shock-bolt team-rounds and 12.3% for snake bite, so most throws come from somewhere else.
4. For a placeable the spot is where the player stood, not where the device went, and these numbers were not blind: we had seen
   related results for all four abilities before the league-card run ([`docs/SETUPS.md`](docs/SETUPS.md), addendum B). The opponent card serves six abilities and the habit view one. A context look at 79 other abilities pointed at
   pre-plant setup utility; a date-ordered check of 14 setup abilities (chosen by a written rule, protocol committed
   first) found the pooled edge small and fragile (+1.9 pp, gone at a 50% cut), every context gap smaller on later
   series, and only toxic screen passing. It is a stability check on series that look had already seen, not a
   confirmation, and the origin is where the player stood, not where the device went ([`docs/PREPLANT.md`](docs/PREPLANT.md)).
5. Error ellipses are the right size on average but are long lanes (19-29 m), not spots.
6. The 76 s figure is one warm-cache run on 62 series, not a promise for a cold install.
7. CI has no GRID data, so it cannot re-measure a number. The live demo's held-out figures are checked against `evidence/` on the author's machine; re-measuring needs your own clone.

## 🚀 Getting Started

**Fast path (judges):** one command, no Node needed. Requires Python 3.11 or 3.12, uv and **your own GRID starter
clone**: `make demo` reads it through `STL_DATA_DIR`. Details, timings and the subset rule: [`docs/DEMO.md`](docs/DEMO.md).

```bash
git clone https://github.com/edycutjong/landfall && cd landfall
STL_DATA_DIR=/path/to/your/stl-hackathon-2026-grid-starter make demo   # 76.0 s, warm uv cache, 62-series subset
```

**No GRID clone?** `make demo-synthetic` serves the same app on an invented league (the Setup habits tab stays empty:
that check was run on GRID data only, and real GRID figures are never mixed into the invented league), with a permanent
"SYNTHETIC DATA — not GRID" banner (35.3 s). Every number it shows is invented.

**Full scope** (every series with a supplement):

```bash
cp .env.example .env      # if you don't already have .env; then set STL_DATA_DIR to your GRID clone
make setup                # uv sync + pre-commit data guard
make test                 # unit tests, synthetic fixtures
make day0                 # day-0 checks on your clone (~20 min on first run); aggregates only, id-like strings are blocked
make store                # derived DuckDB store outside the repo (about 15 s on 8 processes once the day-0 extracts exist; `evidence/store.json`)
make calibrate            # pre-registered calibration + diagnostics + the post-hoc range curve (calibration step 21.7 s, `evidence/calibration.json`; diagnostics and post-hoc curve not timed)
make setups               # held-out setups test, league card, timing, setup tables outside the repo (~12-20 min: recorded part times sum to ~9.6 min; one earlier run took 19 min)
make ellipse              # nested 68/90% error-ellipse coverage, aggregates to evidence/ (~1 min; recorded runs took 37 and 51 s)
make preplant             # pre-plant setup-utility check, date-ordered, then its post-hoc checks (docs/PREPLANT.md; 17.8 s + 10.9 s after make setups)
make app-full             # serve the full-scope store on http://127.0.0.1:3107 by default (make app also rebuilds the UI; needs Node)
```

### Data licence boundary

The Junie tasks ran on synthetic fixtures and read no GRID file, and Claude Code sessions were told to print aggregates only (a rule we set, not one a tool enforces); they wrote and ran code that read the data.

This repo contains code, documentation and results: `evidence/` (counts, rates, distances). It has no GRID file, no player,
series, game or team id and no fitted model parameters. The live demo's saved answers (spots, counts, held-out rates, map outlines and
one plotted mark per cast, rounded to 10 cm) are on the demo site only; `scripts/export_static.py` makes them and refuses to write them here. On the hackathon Discord, Cloud9 staff said heatmaps and match summaries
may be kept in public materials (18 Dec 2026)
and that what matters is not re-uploading the files as given (24 Dec). We read that as covering the demo site; nobody has reviewed this demo. The GRID data itself is licensed to each participant and is never committed here:

- Point `STL_DATA_DIR` at your own clone of the official data starter (kept outside this repo).
- Derived data goes to `LANDFALL_DERIVED_DIR` (default `~/Data/landfall-derived`), also outside the repo; the code refuses a
  path inside it.
- `.gitignore` blocks data and derived file types; tests and CI run on synthetic fixtures only.

## 🧪 Testing & CI

```bash
make ci      # lint, Python and app tests, dependency audits, data guard
make e2e     # browser tests (run make demo-synthetic and make site first)
```

Every push to `main` and every pull request runs these stages ([`ci.yml`](.github/workflows/ci.yml)): 1 and 2 side by side, then 3,
then 4 and 5 side by side. Stage 6 runs only on `main`, after all the others pass.

| Stage | What must pass |
|---|---|
| 1 Quality | ruff, pytest, TypeScript, vitest, and `web/dist` is the build of this source |
| 2 Security | no licensed data in the repo, no secrets in the full history (gitleaks), pip-audit, npm audit; CodeQL runs beside it |
| 3 Build | the pipeline runs on the invented league and its answers are saved as the [invented-data demo](https://edycutjong.github.io/landfall/) |
| 4 Browser tests | Playwright on the app and on the hosted copy |
| 5 Performance | Lighthouse: performance at least 80, accessibility and best practices at least 90 |
| 6 Deploy | the invented-data demo to GitHub Pages, then a check that it names its data correctly. The live demo is uploaded by the author |

After a green run on `main`, [`release.yml`](.github/workflows/release.yml) works out the next version from the commit messages
and, if there is a `feat:` (minor) or `fix:`/`perf:` (patch) commit, publishes a [release](https://github.com/edycutjong/landfall/releases).

## 📜 Results log

Every dated result, each with the protocol we committed before running it, newest first: [`docs/RESULTS.md`](docs/RESULTS.md)
(moved out of this page so the product comes first; nothing in it was removed).

## 📄 License

MIT for the code (see [LICENSE](LICENSE)). The GRID data is not covered and is not included ([NOTICE.md](NOTICE.md)).
