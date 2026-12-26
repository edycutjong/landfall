# Day-0 kill test

Before building anything on top of it, landfall has to show that the GRID data can support the idea at all. The
checks and their core pass rules were written into the project plan on 2026-12-12 and committed here on 2026-12-19,
**before any GRID data was read**. The gate parameters and the operational details of checks 1b, 2b, 2c, 3, 3c and 5
were committed on 2026-12-25 (commit `b0f3b20`), after the schema and victim-position probes had run but before any
attribution or clustering result existed. The verdict is therefore mechanical, not a judgement made after seeing the
numbers. If check 1, 2 or 3 fails, the project switches to its pre-planned fallback instead of being bent to fit.

Everything reported here is an aggregate: counts, rates, key names and timings. No rows, coordinates or identifiers.

## Terms used on this page

- **Supplement**: GRID's per-series file of ability casts with the caster's position, aim (view) and velocity. It
  is recorded at about 5 Hz for most series and about 1 Hz for VCT Americas 2025. **Session-valid**: GRID did not
  invalidate the game (`meta/games.csv`).
- **Candidate ability**: one of the five damaging abilities landfall may calibrate on (listed further down).
- **Damage-evidenced cast**: a cast followed by the caster damaging an enemy near where a simple prior says it lands.
  That is the **gate**: method A is a disc around the predicted landing and decides the verdict; method B is a wider
  corridor along the aim, reported for comparison only. **Yield** = evidenced casts / casts.
- **Placebo**: the same gate run where it should find nothing (non-damaging abilities, shifted times, random aim).
  The ratio is placebo yield / real yield; 0.17 means a chance gate finds 17% as much.
- **Noise floor**: for casts with 2+ damage events, the distance between the centre of the odd events and the centre
  of the even events (median over casts). **Cloud radius**: the median distance of the victims from their centre.
- **HDBSCAN**: a density clustering method; here it groups cast origins (where the caster stood). **Null**: the same
  run after shuffling x and y separately, which keeps the spread but destroys real spots.
- **Origin spot**: a cluster of cast origins spanning several rounds. **V1 / V3**: the demo's opponent post-plant
  view and its Cloud9 Game Changers self-scout view.
- **BIC**: a model-fit score that penalises extra parameters; lower is better.

## Status: RUN on the full GRID data (25 Dec 2026) — landfall goes ahead

The three kill checks (1, 2 and 3) pass, so the project does **not** switch to its fallback. Check 3c failed as
pre-registered and passed after a re-scope (below). Every measured result of the final run is in
[`evidence/day0.json`](../evidence/day0.json). Gate parameters and subset caps are constants in
`scripts/day0/checks.py`.

Scope: 857 series in `val/series.csv`, 856 with an ability supplement (762 at about 5 Hz, 94 at about 1 Hz), 39
events. Calibration and clustering use the 5 Hz series and session-valid games only.

| # | Check | Pre-registered PASS rule | Probe | Result |
|---|---|---|---|---|
| 1 | Supplement schema | >= 1 candidate ability has >= 30 casts in 5 Hz series with a supplement, and >= 80% of them have `quality == ok` with a numeric `interpolated` position, view and velocity. A candidate whose id rule matches no GRID ability makes the check INCONCLUSIVE, not FAIL | `schema` | **PASS**: all 5 candidates, 99.8-99.9% complete (3,204 to 27,702 casts each at 5 Hz) |
| 1b | Round integrity | After rollbacks, two-session files and merged maps are handled, per-game round numbers are unique and match `meta/games.csv` scores | `checks 1b` | **PASS**: 1,983 of 1,983 session-valid games have one winner per round and the right round total (none excluded); 442 reversed round starts and 253 reversed round wins removed first |
| 2a | Victim position exists | `player-damaged-player` events give the victim's (x, y) at event time, on the event or rebuilt from that player's nearest position sample within 500 ms, for >= 80% of damage events (PRESENT / RECONSTRUCTIBLE); otherwise **FAIL** | `damage` | **PRESENT**: 100.00% of 50,277 sampled damage events (40 feeds, 39 events) carry the victim's x, y. No weapon or ability field |
| 2b | Damage-evidenced casts | >= 100 damage-evidenced casts for >= 1 candidate ability (attribution by ability id if present, else a pre-registered time + radius gate around a prior model's predicted landing) | `checks 2` | **PASS**: 4 of 5 candidates reach 100 (table below) |
| 2b-placebo | Attribution is not noise | The same gate on non-damaging abilities, time-jittered casts (+-3-8 s) and bearing-rotated landings each yields <= 20% of the real yield | `checks 2` | **PASS** for Viper snake bite and Sova shock bolt; fails for the other three |
| 2c | Proxy noise floor | Per candidate: split-half noise floor <= 3 m and a unimodal victim cloud, else it cannot be the headline ability | `checks 2` | **PASS** as written: snake bite 0.0 m, shock bolt 1.6 m, none flagged bimodal. Only shock bolt's floor is informative (caveats) |
| 3 | Cluster separation | For >= 2 maps a candidate ability has >= 30 casts in scope and HDBSCAN on cast origins finds >= 2 clusters of >= 5 distinct rounds each, reported beside a label-permuted null | `checks 3` | **PASS** for all 5 candidates. The null often finds about as many clusters (caveats) |
| 3b | Self-scout data | >= 1 Cloud9 Game Changers team id has series with a supplement | `checks 3b` | **PASS**: 1 team id, 9 series (21 games), all 5 Hz and session-valid |
| 3c | Demo subset | The exact `make demo` subset rule yields scouting and self-scout views with n above the floor; footprint coverage per demo map reported | `checks 3c` | **FAIL as pre-registered** (no self-scout view, V3); **PASS after the re-scope**: 62 series |
| 4 | Licence-safe pipeline | Nothing data-like is tracked or staged; `.gitignore` carries the data patterns; the derived directory is outside the repo | `make guard`, tests | **PASS** (see below) |
| 5 | Ingest speed | The demo subset decompresses, parses and filters in <= 5 min | `checks 3c` | **PASS**: 77 s for the 11 pre-registered series (1 process); 72 s for the 62 re-scoped series (8 processes) |
| 6 | JetBrains toolchain | A Junie task is logged on day 0, and a human Air session on `model/calibrate.py` follows when that file exists | — | Junie task done (below); Air session pending (the file is written next). **Update 26 Dec: not done; no human Air or IDE session is recorded (README, JetBrains tools).** |

### Check 2 per candidate (method A gate; placebo = placebo yield / real yield, bar 0.20)

| Candidate | Casts in scope | Evidenced | Yield | Placebo: ability / time / bearing | Noise floor | Cloud radius | Qualifies |
|---|---|---|---|---|---|---|---|
| Viper snake bite | 13,704 | 787 | 5.7% | 0.009 / 0.187 / 0.133 | 0.0 m | 0.0 m | **yes** |
| Brimstone incendiary | 2,974 | 118 | 4.0% | 0.089 / **0.212** / 0.110 | 0.0 m | 0.0 m | no (time placebo) |
| KAY/O frag | 4,090 | 53 | 1.3% | **0.239** / **0.208** / 0.132 | 0.0 m | 0.0 m | no (n < 100, placebos) |
| Raze paint shells | 14,662 | 144 | 1.0% | 0.139 / **0.410** / **0.264** | 0.0 m | 0.0 m | no (placebos) |
| Sova shock bolt | 26,256 | 1,098 | 4.2% | 0.101 / 0.161 / 0.097 | 1.6 m | 0.8 m | **yes** |

The damage events used come only from enemies: 961,312 kept in the series with in-scope casts, 0 self or same-side
hits found (the feed files self and team damage under other event types,
`player-selfdamaged-player` and `player-teamdamaged-player`), 941 dropped because their round was rolled
back. Method B (the corridor, comparison only) finds 490 to 3,786 evidenced casts per candidate.

### Caveats, stated with the pass

- **The evidence is truncated by the gate.** Every method-A point lies within r (3.5 m for snake bite, 4.5 m for
  shock bolt) of the prior's predicted landing, so on this evidence the prior is never more than r off, by
  construction. The next milestone's error bar (<= 6 m and better than both baselines) therefore cannot be scored on
  method-A evidence alone. It will be scored, for the fitted model and for the nominal-range prior, on evidence not
  selected by the disc (the method-B corridor, held out by series). That evaluation is fixed in writing before
  the first fit: [`CALIBRATION.md`](CALIBRATION.md) ("Protocol").
- **A passing placebo still means some chance hits.** A time-placebo ratio of 0.161 (shock bolt) or 0.187 (snake
  bite) suggests that roughly one attribution in six can be chance. Snake bite's is close to the 0.20 bar. Its pool
  damages over several seconds, and the 3-8 s shift does not fully clear that window (expected before the run; the
  pool duration itself was not measured).
- **Snake bite's noise floor of 0.0 m is not informative.** At least half of its 704 multi-event casts have odd and
  even centroids less than 1 cm apart, and 350 of them have a single recorded victim spot. The same holds for the three
  non-qualifying candidates. Shock bolt has a real floor: 1.6 m over 170 casts, 123 of them with victims at distinct
  spots. Together with the most evidence and every placebo passing, that makes **shock bolt the recommended first
  calibration ability**, with snake bite second.
- **The bimodality test, as designed, could hardly fire.** It pools each victim's offset from its own cast's centre,
  which is centred on zero by construction. "Not bimodal" is therefore weak evidence. For every candidate the
  2-component mixture scores better on BIC (likely because of the many zero offsets), but its two means are less than
  3 m apart.
- **Check 3 passes mechanically, but the HDBSCAN cluster count often does not beat chance.** Across the 43
  (candidate, map) pairs, the real count is at least twice the null's on 10 and under 1.5 times it on 27. For the two
  qualifying abilities, shock bolt clearly beats the null on Breeze (64 vs 2) and Corrode (17 vs 2), but not on Haven
  (443 vs 517) or Ascent (208 vs 238). Snake bite is close to the null on every map. At team scope (team x map x
  candidate, >= 30 casts), 689 of 701 groups have 2+ clusters against 677 for the null. So landfall cannot name a setup
  just because HDBSCAN found a cluster. The setups step must first show that an origin spot **recurs across series**
  more often than under the null. That is the first job of the next milestone, and the reason this page names no setup.
- The ground truth is a damage proxy: where an enemy stood when the caster's damage landed, not an observed landing.
- Passing day 0 does not settle the plan's midpoint test, which asks for a measured calibration error.

### Check 3c re-scope (the plan allows it at this step: "V1 and V3 candidates with n >= floor must exist, else re-scope")

*As pre-registered* (opponent depth from Cloud9 GC's opponents, cap 12), the subset took 11 series and 2 opponents.
V1 existed: an opponent's post-plant group with 11 rounds and 2 origin spots. V3 did not: no Cloud9 GC group in the
subset reached 5 rounds with an origin spot of 3 rounds. *Re-scope, added after that result:* all 9 qualifying Cloud9 GC series enter first, then
opponent depth continues until the plan's other demo target is also met (>= 100 damage-evidenced casts for a
qualifying ability), with the cap raised within the ingest budget. Result: 62 series, 6 opponents, 13 maps with
>= 30 candidate casts. Shock bolt has 130 evidenced casts. The largest V1 group is an opponent's post-plant shock bolt
(21 rounds over 12 series, 2 spots) and the largest V3 group is Cloud9 GC's snake bite (35 rounds over 7 series,
2 spots). The fresh ingest of those 62 series took 72 s on 8 processes. Estimated from the 11-series single-process run (77 s),
one process would take roughly 7 minutes, over the 5-minute bar, so the judge path depends on parallel ingest. Footprint of the re-scoped
subset: 2,026 to 5,275 observed 1 m cells on each of its 13 maps, holes 2 to 5%. Plant position is present on 100% of
its 2,102 plants (`player-completed-plantBomb` actor position). The per-team group table is kept out of the public
repo; only the largest V1 and V3 sizes are in `evidence/day0.json`.

**Join bug fixed during the run (not a rule change).** The first full run matched no games in check 1b and attributed
no damage in check 2. It had joined damage, plant and round-win events to games on `stateDelta.game.id`, which turned
out to be a short per-entity (player or team) state id. Extract v2 takes the game id from the stream's current round
start: 100% of the 42,589 round starts join `meta/games.csv`. The thresholds, gates and seeds did not change between
runs.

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

**Errata and changes after the first results (2026-12-25, after a review of this page and the code).** The text
above is left as committed; these lines correct it:
- The draft gate at half the nominal range would have had a geometric floor of asin(0.5) / pi, about 17%, not 20%.
  The committed gates use r / R between 0.225 and 0.25, a floor of 7 to 8%.
- The Raze placebo is `poison-cloud`, `sky-smoke`, `flash-drive` and `recon-bolt`, pooled (four abilities).
- The check 3 null permutes x and y independently; the plan's term "label-permuted" means this.
- **Two filters were added after the first full results, and both only remove evidence:** damage where the attacker is
  the victim or on the victim's side, and every cast, plant and damage event inside a round that the feed later rolled
  back. Before them, events from a rolled-back round fell into the previous round. The verdicts below are from the run
  with both filters. Gates, windows, thresholds and seeds did not change.
- The 3c re-scope now also applies the plan's second demo target (>= 100 damage-evidenced casts for a qualifying
  ability, raising the series cap within the ingest budget). The first re-scope had left it out.

**Reading of check 1.** The candidates are the abilities the product may choose from. An ability can be chosen only if it
passes check 1 on its own, so the verdict asks whether at least one candidate qualifies. The pooled share across all
candidates is reported beside it.

**Candidate abilities**, in pre-registered order (none is added after seeing errors, and every candidate's result is
published): Viper snake bite, Brimstone incendiary, KAY/O frag, Raze paint shells, Sova shock bolt. The substring rules
that map each one to a GRID ability id are fixed in `scripts/day0/probes.py` (`CANDIDATES`), and the probe reports every
id each rule matched.

**Fixed before the first fit (2b):** time window, radius, the flight-time tolerance, and each candidate's nominal range
(value + source). *(Note, 2026-12-25: recorded above, in the 2b gate table.)*

**Check 5 probe.** `ingest` times whole feeds (decompress + parse, MB/s) as a throughput proxy and runs before the
other feed probes so the OS cache does not flatter it. *(Note, 2026-12-25: the pass rule is applied to the demo subset
by `scripts/day0/checks.py`; see 3c and 5 above.)*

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
uv run python -m scripts.day0.checks --checks 1b,2,3,3b,3c,3c-rescope   # ~20 min on 8 cores on first run (extracts every series)
```

Both print aggregates only and write them to `$LANDFALL_DERIVED_DIR/day0/`, outside the repo, after every check. The
per-series extracts are cached there too (one file per series, never committed).
