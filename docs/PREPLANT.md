# Pre-plant setup utility: does a team's habit hold on later series?

## Status: RUN (protocol committed in 3731e1b before any code; code in 93ac61c before the first run). Results are at the end of this page; the protocol sections are unchanged since 3731e1b (only this status block changed).

## Why this test exists, and what it can and cannot show

The setups test (`docs/SETUPS.md`) found no team-specific habit for the two abilities it was pre-registered on (Sova shock
bolt, Viper snake bite). Its **context run** over 79 other abilities, which was pre-registered as context with no verdict,
found team-specific spots almost only before the plant, and its largest gaps were on setup utility (for example Viper poison
cloud). The README quotes that look as a lead, while the app can only show the two verdict abilities.

This test checks whether that pre-plant habit is **stable over time**: spots and plans are learned on earlier series and
scored on later ones. Read it with three limits, which hold whatever comes out:

1. **It is a stability check, not a confirmation.** The context run already saw every one of these series, and its
   results (including which abilities had the largest gaps) were known when this page was written. A confirmation needs
   series nobody has looked at, and this dataset has none. A pass says "the habit found by a look at all the data also
   holds when the plan only knows the past". A fail says it does not.
2. **The origin is where the player stood, not where the device went.** No feed records where an ability lands or where a
   device was placed. For abilities placed at the player's feet this is close; for thrown ones (poison cloud) it is not.
   The card says "set up from here", never "placed here".
3. **Pre-plant mixes setup with early fights.** A pre-plant cast is any cast in a round before that round's plant
   (or in a round with no plant). It is not limited to the buy phase.

## Abilities: chosen by a written rule, not by their effect

An ability is in scope when **all** of these hold, judged from the game's public ability descriptions:

- **(a) Not an ultimate.**
- **(b) It leaves a persistent device**: after the cast an object stays on the map until an enemy triggers it, the owner
  activates, recalls or picks it up, it is destroyed, or the round ends. An effect with a fixed short life (a smoke, a
  wall that fades on a timer, a molly, a flash, a scan that pulses and ends) does not count.
- **(c) It is cast from the player's own position**, placed by hand or thrown. Devices placed from a map view are out,
  because the origin then says nothing about the device.
- **(d) The classifier can name its function.** An ability that cannot be classified with confidence is out.

The rule was applied to the alphabetical list of the 79 context abilities **by name only, with the effect sizes hidden**
for this step. The author had already seen the context run's headline gaps (poison cloud, sonic sensor, trapwire, turret,
toxic screen, barrier orb, shear) in `docs/SETUPS.md`, so this step cannot be called blind for those seven. The rule
excludes barrier orb (a wall on a timer) even though its context gap was large, and includes abilities whose gaps were
not looked at.

**In scope (14):** `alarmbot`, `arc-rose`, `cyber-cage`, `nanoswarm`, `poison-cloud`, `razorvine`, `rendezvous`, `shear`,
`sonic-sensor`, `spycam`, `toxic-screen`, `trademark`, `trapwire`, `turret`.

**Out (65), by the first rule that fails:**

- (a) ultimate: `armageddon`, `dimensional-drift`, `from-the-shadows`, `hunter's-fury`, `lockdown`, `neural-theft`,
  `nightfall`, `null-cmd`, `rolling-thunder`, `seekers`, `showstopper`, `steel-garden`.
- (b) no persistent device (fixed short life, a projectile, a self effect, a controlled drone or a movement skill):
  `aftershock`, `barrier-mesh`, `barrier-orb`, `blast-pack`, `blaze`, `blindside`, `boom-bot`, `cloudburst`,
  `contingency`, `curveball`, `dark-cover`, `double-tap`, `fakeout`, `fast-lane`, `fault-line`, `flash-drive`,
  `flashpoint`, `frag-ment`, `gatecrash`, `gravnet`, `guiding-light`, `haunt`, `headhunter`, `high-gear`, `hot-hands`,
  `incendiary`, `light-speed`, `owl-drone`, `paint-shells`, `paranoia`, `prowler`, `recon-bolt`, `refract`, `regrowth`,
  `relay-bolt`, `saturate`, `seize`, `shrouded-step`, `slow-orb`, `special-delivery`, `stealth-drone`, `stim-beacon`,
  `tailwind`, `trailblazer`, `undercut`, `updraft`, `zero-point`.
- (c) placed from a map view: `gravity-well`, `guided-salvo`, `nebula-dissipate`, `nova-pulse`, `sky-smoke`, `stars`.

`rendezvous` (a teleport anchor) passes (a)-(d) literally and stays in, although it acts on no enemy. The verdict
abilities `shock-bolt` and `snake-bite` are not part of the 79 and are not in scope.

## Population, phase, rounds

Exactly the casts the setups test uses (`scripts/setups.py` `LOAD_SQL`: the store's day-0 casts with a known side, map,
team and round), restricted to the 14 abilities and to **pre-plant** casts (`post_plant` false). A **scope** is
(map, ability, side); a **team scope** is (team, map, ability, side). A **round** is (series, game, round number); a team
scope's rounds are the rounds in which that team cast the ability pre-plant on that side at least once.

## The split: by date, one cut

- Each series' date is its `scheduled_start` in the starter's `val/series.csv`.
- The series with at least one in-scope cast are sorted by date; the **cut** is the date of the series at the 70th
  percentile (by count). Series dated at or before the cut are **train** (earlier), series after it are **test** (later).
  The cut date and both counts are printed.
- Nothing about a test series is used to learn anything: spots, plans and the evaluable set all come from train only.

## Spots, plans, hits (the setups test's rules, unchanged)

- **Spots**, per scope, team-blind, from all teams' **train** casts: `model.setups.find_spots` with r = 2.5 m, a spot needs
  >= 5 casts from >= `MIN_SPOT_ROUNDS` = 3 distinct rounds. Test casts join the nearest spot centre within r, or none.
- **Evaluable team scope:** >= 4 train rounds from >= 2 train series, and >= 1 test round.
- **Team plan:** greedy round cover of the team's train rounds (80% target, at most 3 spots); its length is K.
- **League plan:** the same cover over every other team's train rounds in the scope, forced to K.
- **Other-team null:** the plan of a randomly drawn other evaluable team in the scope, forced to K, 20 seeded draws.
- **Hit:** a test round is a hit for a plan when at least one of the team's in-scope casts in that round came from a plan
  spot. **Hit rate** = hits / test rounds, pooled over evaluated team scopes.
- **Interval:** whole-series bootstrap over test series, 2,000 draws, seed 20261225 (`scripts.setups.series_bootstrap`).

Code reuses `scripts/setups.py` `evaluate_scope` with the date split passed in as a two-fold assignment (train = 0,
test = 1), evaluated on the test fold only.

## The verdict (fixed now)

**Primary (one test):** pooled over all 14 abilities' pre-plant team scopes, the habit **holds** when on the later series

1. team plan minus league plan has a 95% interval entirely above 0, **and**
2. team plan minus other-team null has a 95% interval entirely above 0.

**Per ability (shown in the app only if the primary holds):** the same two conditions with a Bonferroni-corrected
interval (level 1 - 0.05/14, i.e. the 0.18th to 99.82nd percentiles), and at least 100 test rounds from at least 20 test
series. An ability that misses any of these is reported, not served.

**Stability beside the context run:** for each ability the date-split team-minus-league gap is printed next to the
context run's random-fold gap (`evidence/setups.json` `context`). This is description, not a criterion.

## Reported, never changing the verdict

- The same test with a 50% cut.
- Test rounds, test series and evaluated team scopes per ability; abilities with no evaluable team scope.
- Pre-plant cast time after round start (quartiles) per ability, so a reader can see how much is setup and how much is
  early fighting.

## What ships, decided now

- **If the primary holds:** a "habit view: team vs league" card for each ability that passes its own test. Per opponent
  team scope it draws the team's plan from **all** series (the existing product tables, `make setups`), spots with fewer
  than 3 rounds hidden (the evidence floor), with the team's cover share and n rounds, the league's spots beside it, and
  one held-out line from this test: "On later series, this team's own spots were the origin in X% of rounds vs the
  league's Y% (n rounds, n series)." No "validated", no "confirmed"; the stability-check limit is printed on the card.
- **If it fails:** nothing ships for it. The poison-cloud sentences leave the README, and the result stays on this page.

## Data boundary

The script prints and writes aggregates only (counts, rates, intervals, the cut date), into `evidence/preplant.json`.
No coordinates, rosters or rows. No outside model sees any number from this test.

## Results (26 Dec 2026, `make preplant` at 93ac61c, 17.8 s; `evidence/preplant.json`)

**Result in one line:** pooled over the 14 abilities the habit holds on later series, but barely (+1.9 pp) and not at a
50% cut; every context gap shrinks; only **Viper toxic screen** passes its own corrected test, so it is the only ability
the habit view shows.

Population: 254,161 pre-plant casts of the 14 abilities, 723 series (0 without a date), 157 teams, 318 scopes. Cut
**2026-04-03**: 507 earlier series learn, 216 later series test. 16,262 later rounds from 142 series had an evaluable
team scope (713 team scopes).

### Primary (pre-registered): holds, narrowly

| On later series | Team plan | League plan | Other-team null | Team minus league | Team minus null |
|---|---|---|---|---|---|
| 14 abilities pooled | 45.0% [42.8, 47.4] | 43.2% [41.3, 45.1] | 36.4% [34.8, 38.1] | **+1.9 pp [+0.3, +3.6]** | +8.7 pp [+7.2, +10.2] |

Both intervals are above 0, so by the rule fixed above the habit **holds**. Two things weaken it; the app's habit card
prints both, and so do the README's Honest limits item 4 and the 26 Dec entry in `docs/RESULTS.md`:

- **50% cut (sensitivity, does not change the verdict):** cut 2025-08-31, 362 / 361 series, 21,600 later rounds from
  210 series: team 41.8% vs league 41.4%, **+0.4 pp [-0.9, +1.5]**, which would not hold. The team still beats another
  team's history (+7.0 pp [+5.9, +8.1]).
- **Every context gap shrinks.** All 14 date-split team-minus-league gaps are smaller than the same ability's gap in the
  random-fold context run. The random folds mix series of the same event across learn and test; the single date cut
  splits only the events that run across the cut date (how many do was not counted), and it also learns from fewer
  series.
  Some of the context gap may have been carry-over inside a period; that was not tested separately.

What survives pooled, at both cuts, is the weaker statement the setups test already made: a team's own past spots
predict it better than **another team's** spots do (+8.7 pp; +7.0 pp at the 50% cut). Per ability this holds (95%
interval above 0, at the main cut) for 11 of the 14, not for arc rose, rendezvous or trademark. It is usually not better than the
league's usual spots.

### Per ability (Bonferroni level 99.64%; served only if both corrected intervals are above 0 and >= 100 rounds / 20 series)

| Ability | Team scopes | Later rounds (series) | Team | League | Team minus league, 95% | Corrected interval vs league | vs null (corrected) | Context gap | Served |
|---|---|---|---|---|---|---|---|---|---|
| toxic screen | 108 | 3,143 (99) | 72.8% | 68.0% | +4.8 [+1.7, +7.8] | [+0.4, +8.8] | [+6.3, +14.3] | +7.8 | **yes** |
| poison cloud | 107 | 2,398 (99) | 57.8% | 52.9% | +4.9 [-0.0, +9.9] | [-1.7, +12.8] | [+9.5, +22.2] | +16.2 | no |
| trapwire | 62 | 1,785 (63) | 45.2% | 39.8% | +5.4 [+0.5, +10.5] | [-2.0, +12.8] | [+5.8, +16.4] | +11.7 | no |
| razorvine | 46 | 809 (45) | 33.4% | 28.8% | +4.6 [-0.7, +9.9] | [-2.8, +13.0] | [+2.9, +18.7] | +7.5 | no |
| alarmbot | 39 | 795 (38) | 44.9% | 43.5% | +1.4 [-5.0, +6.9] | [-7.8, +9.6] | [+3.2, +15.3] | +9.1 | no |
| turret | 40 | 923 (38) | 42.0% | 41.6% | +0.4 [-4.5, +5.3] | [-6.6, +7.4] | [-0.4, +12.0] | +11.6 | no |
| spycam | 62 | 1,779 (63) | 33.4% | 33.2% | +0.2 [-2.7, +2.9] | [-4.2, +4.4] | [+3.3, +11.8] | +5.1 | no |
| rendezvous | 26 | 336 (16) | 9.2% | 9.2% | 0.0 [-1.8, +2.0] | [-2.8, +2.8] | [-2.7, +5.6] | +0.8 | no |
| nanoswarm | 38 | 632 (38) | 28.6% | 29.3% | -0.6 [-6.0, +4.3] | [-8.3, +6.7] | [+1.6, +15.1] | +4.9 | no |
| cyber cage | 61 | 1,555 (63) | 30.3% | 31.6% | -1.4 [-4.5, +1.9] | [-5.7, +2.9] | [+1.3, +9.3] | +5.9 | no |
| trademark | 25 | 384 (16) | 41.1% | 44.0% | -2.9 [-12.8, +6.3] | [-19.2, +10.5] | [-16.4, +15.8] | +7.8 | no |
| shear | 47 | 1,036 (45) | 29.2% | 33.8% | -4.5 [-8.3, -0.4] | [-9.5, +1.9] | [-1.0, +7.6] | +9.6 | no |
| arc rose | 46 | 640 (45) | 11.4% | 17.3% | -5.9 [-9.3, -3.0] | [-11.0, -1.6] | [-3.7, +2.9] | +0.9 | no |
| sonic sensor | 6 | 47 (4) | 34.0% | 23.4% | +10.6 [0.0, +25.7] | [0.0, +33.3] | [+2.5, +36.1] | +14.7 | no (too few rounds) |

Gaps in percentage points. For arc rose (and, uncorrected, shear) a team's own earlier spots did **worse** than the
league's on later series.

**Viper poison cloud, the README's earlier example, does not pass:** its gap falls from +16.2 pp in the context run to
+4.9 pp on later series, and the corrected interval includes 0. It is not served. `docs/RESULTS.md` keeps the 25 Dec context figure, with a note that it shrank on later series.

**Toxic screen** is cast early (median 12.8 s after round start, quartiles 9.5-20.4 s). The feed records where Viper
stood at the cast; whether a cast is the first placement or a later re-activation is not separated here.

### Cast timing (seconds after round start, q1 / median / q3)

toxic screen 9.5 / 12.8 / 20.4 · shear 10.8 / 17.2 / 30.4 · trademark 10.8 / 16.9 / 33.0 · trapwire 11.7 / 19.3 / 33.8 ·
turret 13.0 / 21.6 / 36.1 · alarmbot 13.7 / 25.6 / 57.0 · sonic sensor 15.2 / 27.7 / 67.5 · razorvine 18.2 / 28.9 / 74.7 ·
nanoswarm 20.3 / 29.1 / 73.1 · spycam 22.7 / 29.2 / 60.0 · cyber cage 23.7 / 31.7 / 73.8 · poison cloud 24.2 / 28.9 / 50.0 ·
rendezvous 38.9 / 56.8 / 91.1 · arc rose 37.3 / 60.2 / 93.9.

### What ships

By the rule fixed above: a habit view for **toxic screen** only, with this test's held-out line and both limits (the
stability-check caveat and the 50% cut) on the card. Nothing for the other 13. The card's held-out figure is pooled over
every team's toxic-screen scopes ("all teams together"), never a figure for the opponent on screen, and its "rounds" are
rounds in which the team cast toxic screen before the plant.

`make demo` (a rule-picked subset of your GRID clone) does not run this check; its habit tab shows the committed
full-data result and says so. `make demo-synthetic` shows no habit tab content: this check was run on GRID data only, and
real GRID figures are never shown on the synthetic scope.

### Post-hoc checks (26 Dec 2026, asked for by QA after the result; they never change the verdict or what ships)

Run with `uv run python -m scripts.preplant --posthoc-only` at 5b6983e (10.9 s), stored under `posthoc` in
`evidence/preplant.json`; the pre-registered blocks were left exactly as run (checked byte for byte).

- **Monte Carlo noise of the corrected bound.** The 0.18th percentile of 2,000 draws rests on about 4 draws. With
  100,000 draws and three seeds (20261225, 1, 2) toxic screen's corrected interval vs the league is +0.3 / +0.4 / +0.3 to
  +9.2 pp: still above 0, by a hair.
- **Toxic screen alone at the 50% cut** (2025-08-31): 74.7% vs 73.1%, **+1.6 pp [+0.2, +3.2]**, 2,817 later rounds from
  103 series (84 team scopes); team minus null +4.9 pp [+3.3, +6.5]. Both 95% conditions hold, but the corrected
  interval vs the league (-0.2 to +4.1 pp) includes 0. The card prints this line from `evidence/preplant.json`;
  `make preplant` runs the pre-registered check and then these post-hoc checks, so a rerun keeps it.

