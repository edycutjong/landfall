# Setups: do a team's throw spots repeat from one series to the next?

A scouting report is only useful if what a team did in past series is what it will do in the next one. Day 0
([`DAY0.md`](DAY0.md), check 3) found that a clustering method finds "spots" in random data almost as often as in real
data, so finding a cluster proves nothing. This page fixes, **before any run on GRID data**, the test the setups step
must pass before landfall calls anything a team's setup. Then it reports the result.

Everything on this page is an aggregate (counts, rates). No rows, coordinates, team names or identifiers.

## Status: PROTOCOL ONLY (written 2026-12-25, before the first run)

## What this page does not depend on

This test uses only **where the caster stood** (the cast origin, which GRID records). It does not use the throw model
or any inferred landing, so it holds whatever the calibration decision is ([`CALIBRATION.md`](CALIBRATION.md): the
pre-registered throw model failed its gate). "Covers" below always means **"was the origin of the cast in"**: a spot
covers a round if the team threw the ability from that spot in that round. It never means "clearing it would have
stopped the round". No causal claim is made.

## Protocol (pre-registered)

### Abilities and phases

- **Verdict abilities:** Sova shock bolt (`shock-bolt`) and Viper snake bite (`snake-bite`), the two day-0 qualifiers.
- **Verdict phase:** post-plant (thrown after the spike is planted), the phase of landfall's main card. Pre-plant is
  reported beside it with the same method, and counts toward the verdict only as a second phase.
- **Context only (no verdict):** the same test for every other ability with at least 30 evaluable team scopes
  (definition below). This shows whether the result is specific to the two abilities or general.

Casts in scope: the store's casts (the day-0 rule: 5 Hz, session-valid, `quality == ok` with full numeric state,
outside rolled-back rounds) with a known side (`attacker` / `defender`).

### Scope, rounds and folds

- A **scope** is (map, ability, side, phase). A **team scope** is (team, map, ability, side, phase).
- A **round** is (series, game, round number). A team scope's rounds are the rounds in which that team cast the
  ability in that phase on that side, at least once.
- **Folds:** every series with an in-scope cast goes to one of 5 folds by the same seeded series hash the calibration
  uses (`model.scoring.fold_of`, seed 20261225). Everything below is computed 5 times, each time **learning from 4
  folds and testing on the 5th**, so a test round's series was never used to learn anything about it.

### Spots (team-blind, learned on the training folds)

Per scope, from **all teams'** training casts: repeatedly take the cast whose disc of radius **r = 2.5 m** holds the
most unassigned casts, make that disc a spot (centre = that cast's origin), remove its casts, and stop when the best
disc holds fewer than 5 casts from fewer than 3 distinct rounds. Casts outside every spot are "unspotted". A test cast
belongs to the nearest spot centre within r, or to none. Spots never see team labels, so a team's habits cannot shape
them.

### The three plans compared

For a team scope and a fold, each plan is a list of spots chosen by the same **greedy round cover**: take the spot
that covers the most not-yet-covered rounds (ties: the spot with more casts, then the lower index), stop when 80% of
the rounds are covered or 3 spots are chosen.

1. **Team plan:** greedy cover over **this team's** training rounds in the scope. Its length is K (1 to 3).
2. **League plan:** the same greedy cover over **every other team's** training rounds in the scope, forced to the same
   K. This is "general map knowledge": where this ability is usually thrown from on this map and side.
3. **Other-team null:** the team plan of a randomly drawn **other** team that has an evaluable training set in the same
   scope, forced to the same K. Drawn 20 times (seeded); its hit rate is the mean over the draws. This asks whether
   *this* team's history predicts *this* team better than some other team's history does.

### Evaluable team scopes

A (team scope, fold) is evaluated when the team has, in the training folds, **>= 4 rounds from >= 2 series**, and at
least 1 round in the test fold. Every team scope's test rounds are counted once per fold, so each round is tested
exactly once.

### What is measured

- **Hit:** a test round is a hit for a plan if at least one of the team's casts of the ability in that round (phase,
  side) came from a spot of the plan.
- **Hit rate:** hits divided by test rounds, pooled over all evaluated (team scope, fold) pairs of an ability and phase.
- **Interval:** 95% percentile interval from 2,000 bootstrap draws of whole **test series** (`model.scoring
  .cluster_bootstrap`), for each hit rate and for the paired differences team minus league and team minus null.

### The verdict (fixed now)

For an ability and phase, **team-specific setups are supported** when, on the test folds:

1. the team plan's hit rate minus the league plan's hit rate has a 95% interval entirely above 0, **and**
2. the team plan's hit rate minus the other-team null has a 95% interval entirely above 0.

If both verdict abilities fail in both phases, landfall does **not** present a spot as a team's habit: the card says
where the ability is usually thrown from on that map and side (the league plan), with its own hit rate, and names no
team. If the team plan beats the null but not the league plan, the honest reading is "the team throws where everyone
throws", and the card says so.

### What the product shows (whatever the verdict)

Per team scope, built from **all** series (the test above validates the method; the app uses everything), stored in the
derived store outside this repo, never committed:

- the plan's K spots, M = rounds covered, the team scope's rounds, and **N = eligible rounds**: rounds of games in which
  the team cast this ability at least once (the store has no roster field, so "the team fielded the agent" is read as
  "the team cast one of the agent's abilities in that game"; a stated deviation from the spec), on that side, and for
  post-plant only rounds with a plant. Cover share = M over the team scope's rounds;
- n series, and the per-series range of the cover share (series bootstrap only when n series >= 5, as the spec says);
- per spot: the measured cast time after the plant (post-plant) or after round start (pre-plant), first and third
  quartile; the spot's spread (root mean square distance of its casts from the centre) and its distance to the nearest
  other plan spot; its horizontal aim spread (circular standard deviation of the aim bearing).
- **Naming ladder (from the spec):** "lineup" only when a spot's aim spread is <= 5 degrees, else "origin spot"; the
  "clear these K spots" sentence only when K is 1-3 and the spots are separated by more than twice their own spread,
  else "thrown from one area" plus the timing.

### Implementation details fixed before the run (written with the code, still before any run on GRID data)

- A disc with >= 5 casts but fewer than 3 distinct rounds is skipped as a seed; its casts stay available to other
  discs. Spot finding stops at the first best disc with fewer than 5 casts.
- If no other team in the scope has an evaluable training set, that test round has no null value; the team-minus-null
  difference is computed on the rounds that have one (their count is published).
- The bootstrap gives every test series a multinomial weight per draw (whole series drawn with replacement, the same
  scheme as `model.scoring.cluster_bootstrap`, vectorised for speed; a unit test checks the two agree).
- Code: `model/setups.py` (spots, cover, ladder), `scripts/setups.py` (test, sensitivity, product tables),
  `make setups`. Seed 20261225 everywhere.

### Addendum A (written 2026-12-25 19:45 WIB, after the verdict run, before any of the runs below)

The verdict run (`make setups` at 4ee24cb, run with the context step skipped) finished; its result is reported below
and this addendum does not change it. Three additions, fixed here before they run:

1. **League card, held out.** The verdict says what the card shows when team-specific setups are not supported: the
   league plan with its own hit rate. That hit rate is measured the same way as the test above: per scope, spots
   learned team-blind on 4 folds; the plan is the greedy round cover (80%, at most 3 spots) over **all teams'**
   training rounds, where a unit is one team's round (team, series, game, round); the hit rate is the share of the
   held-out fold's units with at least one cast from a plan spot; 95% interval from 2,000 whole-series bootstrap draws.
   Reported per ability and phase (pooled over scopes), and per scope (map, side) for scopes with >= 30 held-out
   units: the distribution over scopes (count, quartiles, maximum) and each scope's rate with its interval. The
   training-fold cover share is printed beside it, so the gap between "covers 80% of the rounds it learned from" and
   "covers x% of new rounds" is visible. A scope picked for having the highest rate is reported as picked after the
   fact; its interval does not account for that choice.
2. **Context run** (pre-registered above, skipped in the verdict run): the same team / league / null test for every
   other ability with >= 30 evaluable team scopes, 2,000 draws. Context only.
3. **Aim spread needs >= 3 distinct rounds.** The verdict run's product tables computed a spot's aim spread from
   however many casts the team threw from it; for a spot with one cast the spread is 0 by definition, so 4,481 of
   6,161 plan spots of the two verdict abilities had fewer than 3 casts and most were labelled "lineup" for free. Fix:
   aim spread (and so "lineup") is computed only for a spot with casts from >= 3 distinct rounds (the spot rule's own
   minimum); below that the spot is an "origin spot". This only removes labels. Rounding noise in the circular
   spread of identical bearings (found by Junie task J3) is clamped to 0.

### Sensitivity (reported, never changes the verdict)

Spot radius r = 1.5 m and 4 m; cover target 70% and 90%. Verdict abilities only.

### What could make this test look better than it is

- Rounds of one series are not independent (same teams, same day); the interval resamples whole series for that reason.
- A team that plays the same opponent often may repeat a setup *because of the opponent*. The test does not separate
  that; it measures whether history predicts the next series, which is what a scouting report needs.
- Spots are learned from all teams, so a very common spot gives the league plan a high hit rate too; that is the point
  of comparing against it.
