# Setups: do a team's throw spots carry over between series?

A scouting report is only useful if what a team did in past series is what it will do in the next one. Day 0
([`DAY0.md`](DAY0.md), check 3) found that a clustering method finds "spots" in random data almost as often as in real
data, so finding a cluster proves nothing. This page fixes, **before any run on GRID data**, the test the setups step
must pass before landfall calls anything a team's setup. Then it reports the result.

Everything on this page is an aggregate (counts, rates). No rows, coordinates, team names or identifiers.

## Status: RUN (protocol written 2026-12-25 before the first run; results below; errata at the end)

**Result: team-specific setups are NOT supported** for Sova shock bolt or Viper snake bite, in either phase. On series
held out from learning (folds are random, not in date order), a team's own spots from its other series were **not
measurably better than the league's usual spots on that map and side**. Post-plant team histories are small (about 8
and 6 test rounds per team scope), so this test found no usable team habit for these two abilities; it does not show
that teams have none. By the rule fixed below, the card the app will show for these two abilities is the league plan with its own
held-out hit rate, naming no team.

## Results (25 Dec 2026)

Commits, in order: protocol b448aac -> code 97a0d42 (first run, context step skipped; its output file was written at
19:02 WIB, local file time) -> addendum A 988c3b0 -> first run's results committed c01f2f3 -> addendum code 7f1abf0 ->
second run f9dde9d (verdict re-run identical; context, league card, product tables) -> QA fixes 5b21dfd (errata 2 and
5) -> third run (verdict, sensitivity, context, league card at 5b21dfd). Each part's commit and time are under `runs`
in [`../evidence/setups.json`](../evidence/setups.json) as the run's start time; the third run's parts also record their
commit (5b21dfd). The product tables come from the second run (started 19:23:36 WIB, just after 7f1abf0 was committed
at 19:23:27; its record predates the commit field); the fixes do not touch them. `runs[*].abilities` lists the verdict
abilities passed with `--abilities`, not the abilities a part covered. Timing: [`../evidence/timing.json`](../evidence/timing.json). Population: 1,160,087 casts with a known
side, 723 series, 157 teams, 13 maps. Intervals: 95%, 2,000 whole-series bootstrap draws.

### The verdict (pre-registered)

Hit = a held-out round, among the rounds in which the team threw the ability in that phase and side, in which it threw
it from a spot of the plan.

| Ability, phase | Held-out rounds (series) | Team plan | League plan | Other-team null | Team minus league | Team minus null | Supported |
|---|---|---|---|---|---|---|---|
| Shock bolt, post-plant | 1,472 (374) | 15.4% | 16.5% | 13.2% | -1.1 pp [-3.0, +0.9] | +2.6 pp [+1.0, +4.2] | no |
| Shock bolt, pre-plant | 10,114 (512) | 32.8% | 33.3% | 22.1% | -0.5 pp [-1.4, +0.5] | +10.7 pp [+9.7, +11.7] | no |
| Snake bite, post-plant | 979 (309) | 7.7% | 7.5% | 8.1% | +0.2 pp [-1.8, +2.1] | +0.6 pp [-1.1, +2.3] | no |
| Snake bite, pre-plant | 7,266 (446) | 23.4% | 23.1% | 16.0% | +0.2 pp [-0.8, +1.3] | +7.6 pp [+6.7, +8.6] | no |

Evaluable team scopes: 175 / 394 / 155 / 343. The null and the team-minus-null difference use only the rounds that
have a null (1,432 / 10,095 / 868 / 7,208), where the team plan hit 15.9% / 32.9% / 8.6% / 23.6%. The league plan here
is every OTHER team's cover, cut to the team's own K, so it differs from the league card below.

**Sensitivity** (reported beside the verdict, which it does not change): with r = 4 m and with cover targets 70% /
90%, no row is supported. With r = 1.5 m, pre-plant passes for both abilities by about 1 pp (shock bolt +1.1 pp
[+0.3, +1.9], snake bite +1.2 pp [+0.2, +2.2]); post-plant still fails (shock bolt -2.6 pp [-4.2, -1.1], the league
plan is better).

### League card, held out (addendum A)

What the card can honestly say for these abilities: how often the league's usual spots (at most 3, from all teams)
were the origin in rounds the plan never saw. Unit = one team's round in which it threw the ability (that phase and
side).

| Ability, phase | Held-out units (series) | League plan hit | Cover of its own training units (pooled) | Scopes >= 30 units | Scope quartiles | Scope max |
|---|---|---|---|---|---|---|
| Shock bolt, post-plant | 3,297 (569) | 18.1% [16.8, 19.4] | 24.4% | 15 | 13.5 / 15.6 / 23.2% | 28.9% |
| Shock bolt, pre-plant | 14,771 (603) | 30.9% [29.7, 32.1] | 34.8% | 18 | 18.1 / 21.3 / 25.0% | 48.5% |
| Snake bite, post-plant | 2,555 (515) | 12.3% [11.0, 13.5] | 18.0% | 14 | 9.2 / 11.6 / 15.6% | 18.1% |
| Snake bite, pre-plant | 10,861 (546) | 22.1% [21.0, 23.2] | 26.4% | 16 | 16.3 / 19.9 / 24.8% | 30.6% |

In no scope with >= 30 held-out units does the plan reach the 80% cover target, even on the units it was learned from
(highest: 51.1%). At the 2.5 m spot radius, three spots cover about a quarter of post-plant shock-bolt team-rounds and
under a fifth of post-plant snake-bite ones even in training. **These post-plant throws come from many places**, so a "clear
these spots" sentence for them covers a minority of rounds, and the card must show that share, not hide it. The
maximum scope (shock bolt pre-plant, 48.5% [44.5, 52.1], 1,497 units, 150 series) is named here only as the largest
of 18; it was picked after the fact. Per-scope rows (map, side, n, interval) are in the evidence file.

### Context: every other ability (pre-registered as context, no verdict)

Same test, every ability with >= 30 evaluable team scopes in at least one phase: 79 abilities, 158 ability-phase rows
(5 with no held-out rounds, some with very few). **38 rows are supported, 36 of them pre-plant**; counting only phases with >= 30 evaluable
team scopes, 37 of 120 (36 pre-plant). Post-plant, team plans are often significantly *worse* than the league plan
(e.g. dark cover -2.0 pp [-2.8, -1.2], recon bolt -2.5 pp [-3.5, -1.5]). The largest pre-plant gaps are on setup
utility, for example Viper poison cloud 68.8% vs 52.6% (+16.2 pp [+14.5, +17.8], 14,071 rounds, 448 series), sonic
sensor +14.7 pp [+11.2, +18.2], trapwire +11.7 pp [+10.3, +13.1], turret +11.6 pp [+9.6, +13.4], Viper toxic screen
84.6% vs 76.8% (+7.8 pp [+6.4, +9.3]). Read with care: 153 of the 158 rows had held-out rounds, so a few small gaps are
expected by chance (the large ones above are far outside sampling noise even after a Bonferroni correction, by a normal
approximation from the 95% intervals); these abilities were
not the pre-registered verdict abilities; folds are not in date order; and for placed utility the cast origin is where
the player stood, not where the device was placed.

### Timing (measured from the feed, not modelled)

| Ability | Thrown after the plant (post-plant) | Thrown after round start (pre-plant) | First attributed damage after the cast |
|---|---|---|---|
| Shock bolt | q1 5.6 s, median 12.6 s, q3 20.7 s (4,309 casts, 570 series) | 32.2 / 50.5 / 87.4 s (21,947, 604) | median 1.5 s (3,786 casts) |
| Snake bite | 8.4 / 14.8 / 21.1 s (2,565, 515) | 39.0 / 60.7 / 92.6 s (11,139, 547) | median 1.3 s (3,274 casts) |

"Round start" is the time of the feed's `game-started-round` event (whether that includes the buy phase was not
checked). First damage is gate-conditional (method-B attribution, the calibration's evidence): it covers only casts
whose damage could be attributed, and the gate requires a cast's first attributed damage within 3 s (shock bolt) or 4 s (snake
bite) of the cast, so the median is bounded by that window.

### Product tables and the lineup fix

Built from all series into the derived store (outside the repo): 54,698 team scopes (123,202 plan spots) and 2,080
league scopes (5,334 plan spots) over every ability. After addendum A's fix, 34 of 985 post-plant shock-bolt team-plan
spots are "lineups" (aim spread <= 5 degrees; only 62 have casts from >= 3 rounds); before it, 851 were, almost all
from fewer than 3 rounds. Across both verdict abilities and phases, 4,693 of 6,161 team-plan spots have casts from
fewer than 3 distinct rounds and so carry no aim spread. Of the 1,123,425 casts checked (team scopes with >= 3 rounds,
in rounds with a winner side), 100.00% have the side the round's winner events imply (rounded to 4 decimals).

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

### Addendum A (committed 2026-12-25 19:21 WIB in 988c3b0, after the first run finished (local file time, see Results), before any of the runs below)

(This header first said "19:45", a mistake made when it was written; the commit time is the record.)

The verdict run (`make setups` at 97a0d42, run with the context step skipped) finished; its result is reported below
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
   6,161 plan spots of the two verdict abilities had fewer than 3 casts [added after the runs, 8eac0db: 4,481 is a derived-store
   query; the later committed evidence gives 4,693 of 6,161 with casts from fewer than 3 distinct rounds] and most were labelled "lineup" for free. Fix:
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

## Errata (found by QA after the runs, 25 Dec 2026)

1. **Not a forecast.** Folds are a seeded hash of the series, not date order, so a team's "other series" can be later
   ones. The test measures whether a team's spots carry over between its series, not whether past series predict the
   next one (the wording at the top of this page, in the second bullet of "What could make this test look better than
   it is", and the page title, which read "repeat from one series to the next" until this erratum). A date-ordered
   split would test forecasting; it was not run.
2. **The other-team null (and the league plan) were not always "forced to the same K".** Padding drew only from spots
   the comparator's own training rounds used, so a one-spot comparator gave a 1-spot plan against a 3-spot team plan,
   which made it too weak. Fixed in 5b21dfd: the null and the league plan now both pad from the scope's spot list,
   ranked by training cast count (which includes the tested team's casts, so a padded spot can follow that team's own
   habit; this favours the comparator, i.e. it is conservative for the verdict). Third run. First run's null hit rates
   were 11.7% / 21.9% / 5.9% / 15.1% (team minus null +4.2 / +11.0 / +2.8 / +8.5 pp; git c01f2f3); after the fix 13.2%
   / 22.1% / 8.1% / 16.0%. Snake bite post-plant no longer beats the null. The verdict rows' league figures did not
   move; in the context run 9 league rates moved (by at most 1.0 pp) and 8 team-minus-league differences, and no
   supported flag changed.
3. **"Each round is tested exactly once"** should read "at most once": a team's round is tested only in folds where
   the team is evaluable. A team whose plan has K = 0 scores 0 for both team and league plans and has no null.
4. **Eligible rounds N** (product tables only, not in any result above) count games in which the team cast *this*
   ability, not any of the agent's abilities as the protocol text says; N can be too small. Open: an agent map.
5. **The league card's training cover** was first printed as an unweighted mean of per-scope means (24.9 / 29.2 /
   17.7 / 24.3%); it is now pooled over units (5b21dfd).
6. League-card held-out rates exist only for the two verdict abilities; the league product rows of other abilities
   carry none, and the app must not show a league card without one.
7. Open: plants in rolled-back rounds are still in the store, so a few post-plant N values may count a false plant
   round; first-damage timing is matched to casts without an ability key (its counts equal the calibration's evidence
   counts in this data, which is not guaranteed by construction).
8. **Addendum A's own wording:** it says the verdict run was "`make setups` at 97a0d42"; it was `scripts.setups` at
   97a0d42 with the context step skipped (the Makefile target cannot pass that flag). Its "reported below" now means
   above, under Results.

## Addendum B: league cards for placeable utility (committed 27 Dec 2026, before its code commit and its run)

**Why.** The Category 1 brief gives "Placeable" utility priority, and on 17 Dec 2026 a Cloud9 organiser repeated it in
the hackathon Discord, naming "Cypher trapwires, Killjoy alarm bots, Vyse walls, Chamber trips". The app's league card served only two thrown
abilities. This addendum gives those four the same card.

**Abilities, fixed by that message, not by any result:** `trapwire` (Cypher), `alarmbot` (Killjoy), `shear` (Vyse's
trap wall), `trademark` (Chamber's trip). All four are among the 14 of `docs/PREPLANT.md`.

**What was already known when this was written.** The per-ability rows of `docs/PREPLANT.md` (a league plan cut to each
team's own K hit 39.8% / 43.5% / 33.8% / 44.0% of later rounds) and the context run above. So this is **not blind**, and it
has no pass or fail: it measures one descriptive number for a card that ships whatever the number is.

**Method.** Addendum A's league card, unchanged: same code (`evaluate_league_scope`), 5 folds, seed, 2.5 m radius, cover
target, at most 3 spots and whole-series bootstrap; pooled per ability and per map and side. **Pre-plant only**: that is
when devices are set up, and the phase `docs/PREPLANT.md` tested. Post-plant casts of the four are not served.

**What the card may say.** The spots are where players **stood** when they placed the device, not where the device is.
The team-versus-league line comes from `docs/PREPLANT.md`'s date-ordered check with its corrected interval. None of the
four passed it, so no card for them may claim a team habit; the league's usual spots are shown, with one opponent's own
round counts beside them. An opponent's share is a count from all its series, never a held-out figure.

**Default view.** The app opens on a placeable scope because placeables have priority (see Why), and on the one with the most
rounds, never the best rate.

*Wording corrected after the run, 27 Dec 2026: the first version said coaches had asked for placeables. The sources are
the brief and an organiser; no rule, ability or method changed.*

### Addendum B results (run 27 Dec 2026, rules committed in cc7b816 before the code in the next commit and this run)

Share of held-out team-rounds with that device set up from the league's usual spots (at most 3 per map and side),
before the plant. Figures: `league` in [`../evidence/setups.json`](../evidence/setups.json).

| Ability | Held-out team-rounds (series) | League plan hit | Cover of its own training rounds | Scopes >= 30 rounds | Scope quartiles | Scope max |
|---|---|---|---|---|---|---|
| Cypher trapwire | 21,113 (521) | 45.0% [43.9, 46.2] | 54.4% | 22 | 32.7 / 43.8 / 63.5% | 83.1% |
| Chamber trademark | 7,045 (258) | 39.4% [37.4, 41.5] | 50.4% | 24 | 32.5 / 38.4 / 47.8% | 64.4% |
| Killjoy alarmbot | 10,160 (375) | 37.8% [35.8, 39.7] | 45.3% | 10 | 25.5 / 30.0 / 48.1% | 58.1% |
| Vyse shear | 14,051 (444) | 37.1% [35.9, 38.5] | 47.1% | 21 | 31.1 / 36.0 / 43.2% | 76.7% |

The app opens on Haven attack trapwire, the scope with the most held-out rounds: 65.5% [63.1, 67.9] of 4,784, above the
75th percentile of trapwire scopes, so it is not a typical one. The scope maxima were picked after the fact. Shock bolt and snake bite came out identical to the earlier
run. None of this says a team repeats its own spots: `docs/PREPLANT.md` tested that and none of the four passed.
