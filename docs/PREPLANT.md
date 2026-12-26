# Pre-plant setup utility: does a team's habit hold on later series?

## Status: PROTOCOL ONLY (written 2026-12-26 before any code or run for this test; results will be added below it, never above)

This page fixes the test before it runs. Nothing below is a result yet.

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
