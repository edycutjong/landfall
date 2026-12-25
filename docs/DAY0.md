# Day-0 kill test

Before building anything on top of it, landfall has to show that the GRID data can support the idea at all. The checks
and pass rules below were fixed in the project plan on 2026-12-12 and committed here on 2026-12-19, **both before any
GRID data was read**, so the verdict is mechanical rather than a judgement made after seeing the numbers. If check 1, 2
or 3 fails, the project switches to its pre-planned fallback instead of being bent to fit.

Everything reported here is an aggregate: counts, rates, key names and timings. No rows, coordinates or identifiers.

## Status: RUN on the full GRID data (25 Dec 2026) — landfall goes ahead

Checks 1, 2 and 3 (the kill checks) all pass, so the project does **not** switch to its fallback. Check 3c failed as
pre-registered and passed after the re-scope the plan allows on day 0 (below). Every figure on this page is in
[`evidence/day0.json`](../evidence/day0.json).

Scope: 857 series in `val/series.csv`, 856 with an ability supplement (762 at about 5 Hz, 94 at about 1 Hz), 39
events. Calibration and clustering use the 5 Hz series and session-valid games only.

| # | Check | Pre-registered PASS rule | Probe | Result |
|---|---|---|---|---|
| 1 | Supplement schema | >= 1 candidate ability has >= 30 casts in 5 Hz series with a supplement, and >= 80% of them have `quality == ok` with a numeric `interpolated` position, view and velocity. A candidate whose id rule matches no GRID ability makes the check INCONCLUSIVE, not FAIL | `schema` | **PASS**: all 5 candidates, 99.8-99.9% complete (3,204 to 27,702 casts each at 5 Hz) |
| 1b | Round integrity | After rollbacks, two-session files and merged maps are handled, per-game round numbers are unique and match `meta/games.csv` scores | `checks 1b` | **PASS**: 1,983 of 1,983 session-valid games match; 442 reversed round starts and 253 reversed round wins removed first |
| 2a | Victim position exists | `player-damaged-player` events give the victim's (x, y) at event time, on the event or rebuilt from that player's nearest position sample within 500 ms, for >= 80% of damage events (PRESENT / RECONSTRUCTIBLE); otherwise **FAIL** | `damage` | **PRESENT**: 100% of 50,277 damage events in 40 feeds across 39 events carry the victim's x, y. No weapon or ability field |
| 2b | Damage-evidenced casts | >= 100 damage-evidenced casts for >= 1 candidate ability (attribution by ability id if present, else a pre-registered time + radius gate around a prior model's predicted landing) | `checks 2` | **PASS**: 4 of 5 candidates reach 100 (table below) |
| 2b-placebo | Attribution is not noise | The same gate on non-damaging abilities, time-jittered casts (+-3-8 s) and bearing-rotated landings each yields <= 20% of the real yield | `checks 2` | **PASS** for Viper snake bite and Sova shock bolt; fails for the other three |
| 2c | Proxy noise floor | Per candidate: split-half noise floor <= 3 m and a unimodal victim cloud, else it cannot be the headline ability | `checks 2` | **PASS**: snake bite 0.0 m, shock bolt 1.6 m; neither bimodal (see the caveat) |
| 3 | Cluster separation | For >= 2 maps a candidate ability has >= 30 casts in scope and HDBSCAN on cast origins finds >= 2 clusters of >= 5 distinct rounds each, reported beside a label-permuted null | `checks 3` | **PASS** for all 5 candidates, but the null finds about as many clusters on most maps (see the caveat) |
| 3b | Self-scout data | >= 1 Cloud9 Game Changers team id has series with a supplement | `checks 3b` | **PASS**: 1 team id, 9 series (21 games), all 5 Hz and session-valid |
| 3c | Demo subset | The exact `make demo` subset rule yields scouting and self-scout views with n above the floor; footprint coverage per demo map reported | `checks 3c` | **FAIL as pre-registered** (V3 missing); **PASS after the re-scope**, 18 series |
| 4 | Licence-safe pipeline | Nothing data-like is tracked or staged; `.gitignore` carries the data patterns; the derived directory is outside the repo | `make guard`, tests | **PASS** (see below) |
| 5 | Ingest speed | The demo subset decompresses, parses and filters in <= 5 min | `checks 3c` | **PASS**: 89 s for the 11 pre-registered series, 94 s for the 18 re-scoped ones |
| 6 | JetBrains toolchain | A Junie task is logged on day 0, and a human Air session on `model/calibrate.py` follows when that file exists | — | Junie task done (below); Air session pending (the file is written next) |

### Check 2 per candidate (method A gate; placebo = placebo yield / real yield, bar 0.20)

| Candidate | Casts in scope | Evidenced | Yield | Placebo: ability / time / bearing | Noise floor | Cloud radius | Qualifies |
|---|---|---|---|---|---|---|---|
| Viper snake bite | 13,709 | 787 | 5.7% | 0.009 / 0.191 / 0.127 | 0.0 m | 0.0 m | **yes** |
| Brimstone incendiary | 2,974 | 118 | 4.0% | 0.089 / **0.212** / 0.110 | 0.0 m | 0.0 m | no (time placebo) |
| KAY/O frag | 4,092 | 53 | 1.3% | **0.239** / **0.245** / **0.245** | 0.0 m | 0.0 m | no (n < 100, placebos) |
| Raze paint shells | 14,662 | 144 | 1.0% | 0.139 / **0.410** / **0.264** | 0.0 m | 0.0 m | no (placebos) |
| Sova shock bolt | 26,262 | 1,098 | 4.2% | 0.101 / 0.170 / 0.090 | 1.6 m | 0.8 m | **yes** |

Method B (the corridor, sensitivity only) finds 490 to 3,786 evidenced casts per candidate. Being looser, it is not
used for any verdict.

### Caveats, stated with the pass

- **The snake-bite noise floor is degenerate.** Its 0.0 m comes from casts whose 2+ damage events are repeated
  ticks on one victim at one recorded position (354 of its 704 multi-event casts have more than one victim spot).
  The same holds for the three non-qualifying candidates. Sova shock bolt has a real floor (1.6 m over 170 casts,
  123 of them with distinct victim spots), so **shock bolt is the recommended first calibration ability**, with
  snake bite second. The bimodality rule did not fire for any candidate: the 2-component mixture wins on BIC because
  of the spike of zero offsets, but its two means are less than 3 m apart.
- **Snake bite's time placebo (0.191) sits just under the bar.** As predicted before the run, pool abilities damage
  for longer than the 3-8 s shift.
- **Check 3 passes mechanically, but the HDBSCAN cluster count does not separate real structure from chance.** The
  x/y-permuted null finds about as many clusters on most (candidate, map) pairs: for example shock bolt on Haven
  442 real vs 536 null, and at team scope 689 of 701 (team, map, candidate) groups vs 678 for the null. Real counts
  clearly exceed the null only for KAY/O frag (Ascent 72 vs 3, Pearl 35 vs 3) and Raze paint shells (Split 154 vs 7).
  So landfall cannot name a setup just because HDBSCAN found a cluster. The setups step must show that an origin spot
  **recurs across series** more often than under the null before naming it. That is the first job of the next
  milestone, and the reason no setup is named on this page.
- The evidence is a damage proxy: where an enemy stood when the caster's damage landed, not an observed landing.

### Check 3c re-scope (allowed on day 0 by the plan: "V1 and V3 candidates with n >= floor must exist, else re-scope")

As pre-registered (opponent depth from Cloud9 GC's opponents, cap 12), the subset took 11 series and 2 opponents.
V1 existed: an opponent's post-plant shock-bolt group with 11 rounds and 2 origin spots. V3 did not: the subset held too
few Cloud9 GC series for any self-scout group to reach 5 rounds with a spot of 3 rounds. **Re-scope:** all 9
qualifying Cloud9 GC series enter the subset first, then opponent depth fills a cap of 24. The result is 18 series,
V1 as before, and V3 = Cloud9 GC snake bite on one map, 35 rounds with 2 spots. The demo subset holds only 19 to 21
evidenced casts per qualifying ability, far below 100, so the judge path cannot calibrate on the subset alone. Per the
plan, its calibration page says "demo subset too small to calibrate" unless a faster path is found. Footprint of the
re-scoped subset: 762 to 4,415 observed 1 m cells on each of its 11 maps, holes 1 to 5%. Plant position is present on 100% of plants
(`player-completed-plantBomb` actor position).

**Bug fixed during the run (not a rule change).** The first full run scored 0 everywhere. It had joined damage, plant
and round-win events to games on `stateDelta.game.id`, which turned out to be a short per-player state id. Extract v2
takes the game id from the stream's current round start (100% of round starts join `meta/games.csv`). The thresholds,
gates and seeds did not change between the two runs.

**Amendments before any data was read (2026-12-19, during code review of the probes).** These make the plan's rules
measurable without loosening any of them:
- 2a: "neither present nor reconstructible" is made operational as a share. PRESENT or RECONSTRUCTIBLE needs >= 80% of
  damage events, the same bar as check 1. A position counts only at a `target` path ending in `position`, and a
  rebuilt sample counts only when the victim's x,y actually changed, so a carried-over value is not fresh.
- 1: a candidate needs >= 30 casts in 5 Hz series (the floor of check 3) before its share counts.
- 1: INCONCLUSIVE instead of FAIL when a candidate's id rule matches nothing, or when only a sample of series was read.
- Feeds for 2a and 5 are sampled round-robin across events with a fixed seed (default 8 and 3 feeds); the sample
  size and the number of events covered are reported.

## Pre-registered before the first attribution and clustering run (2026-12-25)

Committed before `scripts/day0/checks.py` was first run on the GRID data; git history shows the order. What had
been seen by then: the check 1 result, the check 2a result on 1 feed, event key **names**, kill-source **names**
and a histogram of damage per event. No position, no attribution, no cluster had been computed.

**What the schema run changed (2026-12-25):**
- Damage events carry the attacker's and the victim's position but **no weapon or ability field**, and kill events
  credit only guns (`weaponKills` lists weapons). So there is no id-attributed evidence: every damage-evidenced
  cast comes from the time + radius gate below, and the placebos decide whether it may be called evidence.
- The Sova rule `shock` also matched Breach's `aftershock`. It is now the exact id `shock-bolt`. Check 1 passes
  either way (`shock-bolt` alone has more than 30,000 casts).
- The gate radius was first drafted at about half the nominal range. A random bearing at the same range then hits
  the disc asin(r / R) / pi of the time from geometry alone, about 20%, which is the placebo bar itself. Every gate
  now uses r / R of about 0.22, so that floor is 7 to 8%.

**Check 2b gate (method A, the verdict).** A cast is *damage-evidenced* if the caster (the damage event's actor)
damages an enemy whose position at the damage event lies within radius r of the predicted landing
(caster position + nominal range R along the horizontal aim bearing), between dt_min and dt_max after the cast, and
the cast's first such damage event comes within first_max (the flight-time consistency cut). A damage event that
passes for several casts goes to the latest cast before it. Scope: 5 Hz series, session-valid games, `quality == ok`
with a full interpolated state.

| Candidate | GRID id | R (m) | r (m) | dt_min-dt_max (s) | first_max (s) | Placebo abilities (same gate) |
|---|---|---|---|---|---|---|
| Viper snake bite | `snake-bite` | 15 | 3.5 | 0.4-8.0 | 4.0 | `poison-cloud` |
| Brimstone incendiary | `incendiary` | 15 | 3.5 | 0.4-9.0 | 4.0 | `sky-smoke` |
| KAY/O frag | `frag-ment` | 10 | 2.5 | 0.4-4.0 | 3.0 | `flash-drive` |
| Raze paint shells | `paint-shells` | 10 | 2.5 | 0.5-4.5 | 3.5 | the four placebo abilities above and `recon-bolt`, pooled |
| Sova shock bolt | `shock-bolt` | 20 | 4.5 | 0.2-3.0 | 3.0 | `recon-bolt` |

*Source of R, the windows and first_max:* the author's prior from public game knowledge of typical throw distances,
flight times and effect durations. Riot publishes no throw-range figure, nothing here was taken from or fitted to
the GRID data, and these values are not tuned after the run. The gate favours throws near the nominal range, a
selection bias the calibration page will state. *Method B (sensitivity only, not the verdict):* the same time cuts,
victim 2 m to a maximum distance (35 / 35 / 25 / 25 / 45 m) from the caster and within 25 degrees of the bearing.

**2b-placebo.** Yield = evidenced casts / casts in scope. Each must be <= 20% of the candidate's real yield:
(i) the placebo abilities above through the identical gate; (ii) the same casts with the time shifted by +-U(3, 8) s;
(iii) the predicted landing rotated to a uniformly random bearing at the same range. Fixed seed 20261225.
Expected weak spot, stated before the run: the pool abilities (snake bite, incendiary) damage for up to 8-9 s, longer
than the 3-8 s shift, so the time placebo is hardest for them.

**2c.** On casts with >= 2 attributed damage events: noise floor = median distance between the centroids of the
odd and even events (time order); cloud radius = median distance of victims to their cast's centroid; *bimodal* if a
2-component Gaussian mixture on the pooled offsets beats 1 component by > 10 BIC with means >= 3 m apart and the
smaller weight >= 0.2. A candidate qualifies when it passes 2b (>= 100), every placebo, a floor <= 3 m and not bimodal.
Check 2 passes if >= 1 candidate qualifies.

**1b.** PASS if >= 95% of session-valid games have one winner per round number and as many distinct won rounds as
`team1_score + team2_score` in `meta/games.csv` (reversed round starts and wins removed first).

**3.** Per (candidate, map) with >= 30 casts in scope: HDBSCAN(min_cluster_size = 5, min_samples = 5) on cast origins
in metres; count clusters spanning >= 5 distinct rounds. PASS if one candidate has >= 2 such clusters on >= 2 maps.
Null beside it: the same run with x and y permuted independently. Context (not the verdict): the same test per team
x map x candidate, the scope a coach scouts.

**3b.** PASS if a `Cloud9 GC` team id (`meta/teams.csv` name or earlier name) has >= 1 series with a supplement that
is 5 Hz and session-valid.

**3c and 5.** The `make demo` subset rule of the plan, cap 12 series: series with a supplement, 5 Hz, every game
session-valid, a Game Changers event; opponents of Cloud9 GC ranked by such series against it (ties: most recent);
take all of an opponent's qualifying series (most recent first) until >= 2 maps have >= 30 candidate casts and the
opponent has a post-plant (map, candidate) group of >= 5 rounds. 3c PASS if the subset holds an opponent post-plant
group (V1) and a Cloud9 GC group (V3), each with >= 5 rounds and >= 1 origin spot of >= 3 rounds. Footprint per map:
observed 1 m cells from damage and cast positions and the share of enclosed holes. 5 PASS if a fresh, uncached ingest
of the subset (decompress + parse + filter) takes <= 300 s.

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
make day0                         # or: uv run python -m scripts.day0.run --checks footprint,ingest,schema,damage --damage-series 40
uv run python -m scripts.day0.checks --checks 1b,2,3,3b,3c,3c-rescope   # ~15 min on 8 cores, first run
```

Both print aggregates only and write them to `$LANDFALL_DERIVED_DIR/day0/`, outside the repo, after every check. The
per-series extracts are cached there too (one file per series, never committed).
