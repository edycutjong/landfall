<p align="center">
  <img src="docs/assets/readme-hero-animated.svg" alt="landfall — Blue cast points pile up; red rings ink in around the usual spots to clear; the strays fade." width="100%">
</p>

# landfall: Where It Lands

> Work in progress for Sky's The Limit 2026 (Cloud9 x JetBrains), Category 1: VALORANT tactical scouting.

GRID's ability supplement says **where an ability was cast from** and where the caster was aiming, but never **where it landed**.
landfall is a coach app that runs on your own clone of the GRID data. It ships three views: an opponent's clearing plan
(the spots a team throws from, each with its sample size and a held-out check), a Cloud9 GC self-scout tab ("what do we
give away?", answered on series the spots never saw), and a calibration page. We also tried to infer the landing with a
pre-registered throw model; it did not beat a constant-range guess, so the landing layer stays off and the calibration
page shows the miss. **Judges: `STL_DATA_DIR=/path/to/your/grid-starter make demo` serves the app in 143 s after the
dependency install (1 s on a warm uv cache), from a clean clone on our machine ([`docs/DEMO.md`](docs/DEMO.md)).**

<p align="center">
  <img src="docs/broll.gif" alt="landfall on an invented league: Replay the plant clock, invented casts rain in, three red rings lock onto the spots to clear, then the whole answer with its held-out check" width="100%">
  <br><sub>Recorded on <code>make demo-synthetic</code>: invented data, not GRID. No number or verdict in this loop is a real result;
  the pointer and the caption bar under the app are added for the clip, and the camera moves are crops of the real screen.
  On GRID data, held-out tests found no team habit for post-plant snake bite (team 7.7%, league 7.5%, 979 rounds;
  <a href="docs/SETUPS.md">SETUPS.md</a>).</sub>
</p>

## Status

**Where we are (25 Dec 2026), in plain words.** Measured on the full GRID data, on matches each model had not learned from:

- **Where a throw lands:** our pre-registered throw model misses by a median of 7.2 m (Sova shock bolt) and 7.7 m (Viper
  snake bite), no better than "the usual distance along the aim". It failed the bar we set before fitting it.
- **Team habits after the plant:** for those two abilities, a team's own spots from its other matches were not measurably
  better than the whole league's usual spots (shock bolt: 15.4% vs 16.5% of 1,472 rounds), so the card would name the map's
  usual spots, not the team's.
- **Team habits before the plant** do show up in a wider look at 79 other abilities (36 of the 38 team-specific rows
  are pre-plant); the largest gaps are on setup utility (Viper poison cloud: team 68.8% vs league 52.6% of 14,071
  rounds). That look was context, not the pre-registered question.
- **Error ellipses:** the right size on average, but long lanes rather than spots.

The dated results below are newest first; each links the protocol we committed before running it.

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
setup utility (Viper poison cloud: team 68.8% vs league 52.6%, 14,071 rounds). Protocol (committed before the run),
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

## Architecture

<a href="docs/ARCHITECTURE.md"><img src="docs/architecture.png" alt="landfall architecture as built: it maps where the utility is thrown from, and its own throw model failed its pre-registered test, so no landing is drawn. Your GRID clone streams into a derived DuckDB store outside the repo; the clearing plan (red; post-plant Sova shock bolt, one plan per map and side, 5 series folds: 18.1% of held-out team-rounds, 24.4% on the training folds) and the throw model (stamped GATE FAIL) read it; a local FastAPI server on 127.0.0.1:3107 serves the coach app, with no hosted copy; the scripts write only aggregates to evidence/*.json, and a pre-commit guard checks the names and sizes of the files being committed." width="100%"></a>

landfall maps where the utility is thrown from. Red is its call, from a method scored on series it never saw: 18.1% of
held-out post-plant shock-bolt team-rounds came from the plan's spots (24.4% on the training folds). The throw model
failed its pre-registered gate, so no landing is drawn. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) lists the files
behind each box, what the plate's numbers mean and what the drawing leaves out.

## Data licence boundary

This repo contains code, documentation and aggregate results (`evidence/`: counts, rates, distances; no rows,
coordinates or identifiers, and no fitted model parameters). The GRID data is licensed to each participant and is
never committed here:

- Point `STL_DATA_DIR` at your own clone of the official data starter (kept outside this repo).
- Derived data goes to `LANDFALL_DERIVED_DIR` (default `~/Data/landfall-derived`), also outside the repo; the code refuses a
  path inside it.
- `.gitignore` blocks data and derived file types; tests and CI run on synthetic fixtures only.

## Run

**Fast path (judges):** one command, no Node needed. Requires Python 3.11 or 3.12, uv and your own GRID starter clone.
Details, timings and the subset rule are in [`docs/DEMO.md`](docs/DEMO.md).

```bash
STL_DATA_DIR=/path/to/your/stl-hackathon-2026-grid-starter make demo   # 143.2 s after install on one clean run (evidence/bench.json)
```

**Full scope** (every series with a supplement):

```bash
cp .env.example .env      # if you don't already have .env; then set STL_DATA_DIR to your GRID clone
make setup                # uv sync + pre-commit data guard
make test                 # unit tests, synthetic fixtures
make day0                 # day-0 checks on your clone (~20 min on first run); aggregates only, id-like strings are blocked
make store                # derived DuckDB store outside the repo (~1 min once the day-0 extracts exist)
make calibrate            # pre-registered calibration + diagnostics + the post-hoc range curve (~1 min)
make setups               # held-out setups test, league card, timing, setup tables outside the repo (~12-20 min: recorded part times sum to ~11.5 min; one earlier run took 19 min)
make ellipse              # nested 68/90% error-ellipse coverage, aggregates to evidence/ (~1 min; recorded runs took 37 and 51 s)
make app-full             # serve the full-scope store on http://127.0.0.1:3107 by default (make app also rebuilds the UI; needs Node)
```

Tests: 260 Python tests (`make test`) and 34 UI tests (`cd web && npx vitest run`), all on synthetic fixtures.

## Licence

MIT for the code (see [LICENSE](LICENSE)). The GRID data is not covered and is not included.
