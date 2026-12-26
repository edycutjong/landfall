# landfall — results log (dated, newest first)

Each result links the protocol we committed before running it. (Measured on the full GRID data, on matches each
model had not learned from.)

**League cards for four placeables (27 Dec 2026): the usual spots hold up better than for thrown utility.** The Category 1
brief gives placeables priority, so the league card now serves trapwire, alarmbot, shear and trademark before the plant.
Spots re-picked without the tested series were the origin in 45.0%, 37.8%, 37.1% and 39.4% of held-out team-rounds
(21,113 / 10,160 / 14,051 / 7,045). The rules were written before this run but not blind: related results for all four were
already known. It is a league figure, not a team habit, and the origin is where the player stood. Protocol and results:
[`docs/SETUPS.md`](SETUPS.md), addendum B.

**Pre-plant setup utility (26 Dec 2026): the team habit mostly does not last; toxic screen does.** The 25 Dec context
look had found the largest team-vs-league gaps before the plant, on setup utility. We wrote a protocol first
([`3731e1b`](https://github.com/edycutjong/landfall/commit/3731e1b)): 14 abilities that leave a persistent device, picked
by a written rule from the 79 names, learned on the 507 series up to 2026-04-03 and scored on the 216 after it, with the
setups test's spot and hit rules. Pooled, teams' own spots beat the league's by +1.9 pp [+0.3, +3.6] (45.0% vs 43.2%,
16,262 rounds, 142 series), which passes the pre-registered rule, but at a 50% cut it is +0.4 pp [-0.9, +1.5]. All 14
gaps are smaller than in the context look: Viper poison cloud falls from +16.2 to +4.9 pp and does not pass its
corrected test. Only Viper toxic screen passes (72.8% vs 68.0%, +4.8 pp, corrected interval +0.4 to +8.8, 3,143 rounds,
99 series), and the app shows it as the habit view. For arc rose a team's own spots did worse than the league's
(-5.9 pp). The context look had already seen these series, so this is a stability check, not a confirmation.
Protocol, results and caveats: [`docs/PREPLANT.md`](PREPLANT.md); figures in [`evidence/preplant.json`](../evidence/preplant.json).

**Error ellipses (25 Dec 2026): the right size on average, but long and thin.** Each ellipse is built without the
matches it is tested on (nested folds), and its size comes from those other matches' errors rather than from a
bell-curve assumption. On matches it had not seen, the damage evidence fell inside the 68% ellipse about 69 times in
100 for shock bolt with the throw model (0.686 [0.668, 0.704]; 90% ellipse 0.900 [0.889, 0.912]; 3,786 throws, 578
series) and about 67 in 100 for snake bite (0.666 [0.648, 0.684]; 0.888 [0.875, 0.902]; 3,274 throws, 535 series); the
same holds for the two simpler estimators, and a bell-curve radius misses in 5 of 6 estimator rows (5 of its 12
68%/90% checks hold; the app's calibration page counts per check). Two limits: only throws with
a matching enemy hit within 25 degrees of the aim count (14% of shock bolts, 24% of snake bites, about a quarter of
those hits estimated unrelated), and that gate caps the sideways error by construction. The 68% ellipse reaches about
5-6 m either side of the aim and 9-14 m short or long, so it marks a lane 19-29 m long, not a spot. A correctly sized
ellipse is expected from this method for almost any estimator, and it does not make the throw model's point estimate
any better (still FAIL, below). Protocol (committed before the code), results and caveats:
[`docs/ELLIPSE.md`](ELLIPSE.md); figures in [`evidence/ellipse.json`](../evidence/ellipse.json).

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
results, errata and caveats: [`docs/SETUPS.md`](SETUPS.md); figures in [`evidence/setups.json`](../evidence/setups.json)
and [`evidence/timing.json`](../evidence/timing.json).

**First calibration (25 Dec 2026): the pre-registered throw model FAILS its bar.** On series it never saw, the
3-parameter ballistic model misses the damage-evidenced landing proxy by a median of 7.22 m (Sova shock bolt) and
7.70 m (Viper snake bite), scored on corridor-gate evidence (3,786 and 3,274 casts). That is not better than a
constant "median distance along the aim" (7.07 m, 6.70 m); the bar was <= 6 m and better than both baselines. The
distance to the damaged enemy levels off near 25 m as pitch rises, which a simple arc does not (placebo evidence levels
off too, so the cause is not established). One post-hoc range curve that levels off scores 5.66 m for snake bite and
6.44 m for shock bolt, but for snake bite a plain aim-ray from 2.0 m eye height does about as well (5.80 m). Protocol (committed before the fit),
results, a corrected fold bug and caveats: [`docs/CALIBRATION.md`](CALIBRATION.md); figures in
[`evidence/calibration.json`](../evidence/calibration.json).

**Day 0's three kill checks passed on the full GRID data (25 Dec 2026).** The pass rules were committed before any
attribution or clustering result existed ([`docs/DAY0.md`](DAY0.md); figures in
[`evidence/day0.json`](../evidence/day0.json)):

- Sampled damage events carry the victim's position (100.00% of 50,277, from 40 feeds) but no weapon or ability
  field. So a cast counts as damage-evidenced only through a time + radius gate, and three placebo gates check that.
- 2 of the 5 candidate abilities pass every gate: Sova shock bolt (1,098 evidenced casts) and Viper snake bite (787).
- Caveats: origin clusters do not clearly beat a shuffled-position null on most (ability, map) pairs (under 1.5x on
  27 of 43), so no setup is named until a spot is shown to recur across series (tested since: see the setups result above). The gate's own
  evidence cannot score the throw model's error, so that error was measured on corridor evidence the gate did not
  select (above).
