# Calibration: how wrong is the throw model?

GRID records where an ability was cast from and which way the caster was looking, but not where it landed (the
supplement README: "Landing locations are not provided"). landfall infers the landing with a small physical throw
model and checks it against the only landing evidence the data has, a proxy: the positions of enemies the caster
damaged right after the cast. This page fixes, **before the first fit**, how that check is scored, then reports what
it measured.

Everything on this page is an aggregate (counts, rates, distances in metres). No rows, coordinates or identifiers.

## Status: RUN on the full GRID data (25 Dec 2026) — the pre-registered gate FAILS

The protocol below was committed (`3730add`) before any model was fitted or scored on GRID data. The first real
numbers: on series the model never saw, the ballistic model misses the damage-evidenced proxy by a median of
**7.22 m** for Sova shock bolt and **7.70 m** for Viper snake bite. Neither is within 6 m, and neither is below
the plain baseline "the training median distance along the aim" (7.07 m and 6.70 m), so **neither ability passes**.
The first run (`0f6f806`) gave 8.05 m and 7.54 m with the same verdict; a fold-assignment bug was fixed since (see
"Deviations and corrections"). As pre-registered, the project does not switch on its own: the team decides between
the timing-only card and the fallback. All figures: [`evidence/calibration.json`](../evidence/calibration.json).

## Protocol (pre-registered 2026-12-25, before any fit)

### Why a second evidence set is needed (the truncation problem)

The day-0 gate (method A, [`DAY0.md`](DAY0.md)) admits a cast only if a damaged enemy stands within r (3.5 m for
snake bite, 4.5 m for shock bolt) of a **prior** landing: the cast origin plus a nominal range along the aim. On that
evidence the prior scores at most r by construction, so a "6 m" bar would be met by anything and say nothing. The
model is therefore fitted and scored on **method-B corridor evidence**, which does not use the nominal range at all.

### Abilities

Sova shock bolt (`shock-bolt`) and Viper snake bite (`snake-bite`): the only two day-0 candidates that passed every
placebo. Brimstone incendiary, KAY/O frag and Raze paint shells failed a day-0 placebo and are not calibrated. No
ability is added after seeing errors; both results are published whatever they show.

### Casts in scope

The day-0 rule (`casts_in_scope`): 5 Hz series, session-valid games, `quality == ok` with a numeric interpolated
position, view **and velocity**, a defined horizontal aim, outside rolled-back rounds. All 856 series with a
supplement are read; 1 Hz series contribute nothing (excluded from fit and score).

### Evidence and the landing proxy

- **Method B (fit and score):** the day-0 corridor, unchanged: an enemy damaged by the caster between `dt_min` and
  `dt_max` after the cast, 2 m to `corridor_max` from the cast origin, within 25 degrees of the horizontal aim
  bearing; a cast's first attributed damage within `first_max`; a damage event shared by several casts of the same
  player goes to the latest one. Constants per ability are those in `scripts/day0/checks.py` (`GATES`), unchanged.
- **Proxy landing** = the centroid of the cast's attributed victim x,y. Every error on this page is measured
  **against this damage-evidenced proxy**, not against a true landing (none exists in the data).
- **What B still truncates:** the corridor bounds the cross-range error at distance x sin 25 degrees and the range at
  2 m .. `corridor_max`; the time window bounds the flight. This is stated beside every B number.
- **Method A** (the day-0 disc) is scored too, as a second table labelled "truncated: within r of the prior by
  construction", with radius sensitivity at r, 1.5r and 2r.
- **Contamination of B:** damage has no weapon field, so a rifle hit in the aim corridor within the time window is
  indistinguishable from a shock-bolt hit. Two placebos estimate it on the B gate, defined exactly as day-0's: (i) the
  same casts with the cast time shifted by +-U(3, 8) s, (ii) the aim bearing rotated to a random direction. The
  **contamination estimate c = time-placebo yield / real yield** is published per ability.
  - c <= 0.20: B is "clean".
  - 0.20 < c <= 0.50: B is "partly contaminated (c = ...)"; the score stands, labelled with c.
  - c > 0.50: B is "contaminated"; that ability's gate verdict is **FAIL** (not decidable), whatever its error.

### The model (one per ability, `model/throw.py`)

A point projectile: launch point = cast position + (0, 0, `h_launch`); launch velocity = `s` x unit view +
`kappa` x caster velocity; constant gravity g0 = 980 cm/s^2 (held fixed; `s` is only meaningful relative to g0).
The landing is the first descending crossing of the **landing plane**: the median z of observed caster positions
(every in-scope ability cast, all series) in the 1 m footprint cell under the current landing estimate, iterated
3 times, starting from and falling back to the caster's own z when the cell is unobserved or lies above the apex.
Three parameters per ability, bounds `s` 200..10,000 cm/s, `kappa` 0..1.5, `h_launch` 0..250 cm; start values
`s` = sqrt(nominal range x g0), `kappa` 0.5, `h_launch` 150 cm. Fit: `scipy.optimize.least_squares`, residual =
2D horizontal vector predicted landing minus proxy in metres, robust loss `soft_l1`, `f_scale` 2 m. No map
geometry beyond the footprint, so bounces off walls are not modelled (they show up as error).

**Primary fit = method-B training evidence.** A fit on method-A evidence is reported as a sensitivity only, because
A's evidence sits within r of the nominal range by construction and can only re-learn the prior's range.

### Comparators (scored on exactly the same held-out casts)

- **Baseline (a), aim-ray:** a straight ray from the cast position + 1.6 m (eye height, an assumption; 1.0 and
  2.0 m reported as sensitivity) along the view direction to the same landing plane. A ray that never descends to
  the plane, or crosses it beyond `corridor_max`, lands at `corridor_max` along the bearing.
- **Baseline (b), median range:** origin + the median origin-to-proxy horizontal distance of the TRAINING folds'
  B evidence, along the aim bearing.
- **Prior:** origin + the day-0 nominal range along the bearing (20 m shock bolt, 15 m snake bite). Not a gate
  condition; reported because the truncation rule asks for it.
- **Placebo reference:** the fitted model scored against proxies built from the time-shifted placebo attribution.
  If the model scores no better on real evidence than on placebo evidence, it has no usable signal.

### Held-out scoring

- **Outer folds:** 5 folds grouped by series (series assigned by a seeded hash, `SEED = 20261225`); the model and
  baseline (b) are fitted on 4 folds and scored on the 5th, so every evidenced cast is scored exactly once, by a
  model that never saw its series.
- **Error** = horizontal distance from the predicted landing to the proxy, metres. Reported: median, p80, share
  within 3 m and 6 m, per ability and per predicted-range bin (< 10, 10-20, 20-30, >= 30 m).
- **Intervals:** 95% series-cluster bootstrap (2,000 resamples of series, seeded) for every median and for the paired
  difference model minus comparator. Prose says "beats" only when that difference's interval excludes 0.
- **Coverage (provisional, Block 1):** per outer fold, the covariance of the fitted model's training residuals in the
  throw frame (along-range, cross-range) per range bin (a bin with < 20 training residuals uses the ability-wide
  covariance); the 68% and 90% Gaussian ellipses are scored on the held-out casts, with the series-bootstrap
  interval of observed coverage. The nested version (covariance from inner folds) replaces it in Block 2.
- **Noise floor** on the B population: day-0's split-half definition, recomputed on B evidence.

### Gate (spec.md, unchanged)

An ability passes P1b when, on method-B held-out evidence: median error <= 6.0 m **and** median error below both
baseline (a) and baseline (b) (point estimates, same casts) **and** c <= 0.50. If neither ability passes,
`specs/p1b-verdict.md` goes to the human (keep-degraded timing card vs the fallback) within 24 h; the chain does not
switch on its own.

### Sensitivities (reported, never gate)

g0 at 0.5x and 2x; the method-A fit; the aim-ray eye height at 1.0 and 2.0 m; method-A scoring at r, 1.5r, 2r.

## Results (corrected run, 25 Dec 2026)

Errors are horizontal distances to the damage-evidenced proxy, in metres, on method-B (corridor) evidence of held-out
series: every evidenced cast is scored once, by a model fitted without its series. Brackets: 95% series-bootstrap
interval (2,000 resamples). The intervals resample series with the fold map held fixed; they do not include refit
variation across fold partitions, which for shock bolt (8.05 to 7.22 m) was larger than the interval width (see
"Deviations and corrections").

| | Sova shock bolt | Viper snake bite |
|---|---|---|
| Casts in scope / series | 26,256 / 605 | 13,704 / 547 |
| Method-B evidenced casts (yield) / series | 3,786 (14.4%) / 578 | 3,274 (23.9%) / 535 |
| Contamination c (time-shift placebo) | 0.221, partly contaminated | 0.265, partly contaminated |
| Random-bearing placebo ratio | 0.173 | 0.183 |
| Proxy noise floor on B (split half) | 2.2 m | 0.26 m (repeated ticks on one spot; not a precision measure) |
| **Model, median [95%]** | **7.22 m [6.97, 7.49]** | **7.70 m [7.51, 7.91]** |
| Model p80 / within 6 m | 14.22 m / 40.9% | 11.87 m / 34.2% |
| Baseline (a) aim-ray, median | 18.19 m | 6.53 m |
| Baseline (b) median range, median | 7.07 m | 6.70 m |
| Prior (nominal range), median | 6.80 m | 6.93 m |
| Model minus aim-ray [95%] | -10.97 m [-11.51, -10.49] | +1.17 m [0.92, 1.45] |
| Model minus median range [95%] | +0.15 m [-0.11, 0.44] (not distinguishable) | +1.00 m [0.75, 1.28] |
| Model minus prior [95%] | +0.42 m [0.14, 0.66] | +0.76 m [0.49, 1.02] |
| Placebo reference (model vs time-shifted proxies) | 8.86 m [8.16, 9.66] | 8.33 m [7.91, 8.71] |
| Model real minus placebo [95%] | -1.64 m [-2.46, -0.92] | -0.63 m [-1.03, -0.19] |
| 68% ellipse coverage (provisional) | 0.637 [0.619, 0.656] | 0.469 [0.449, 0.489] |
| 90% ellipse coverage (provisional) | 0.807 [0.792, 0.823] | 0.756 [0.739, 0.774] |
| **Gate** | **FAIL** (above 6 m; not below median range) | **FAIL** (above 6 m; not below either baseline) |

By predicted range (model median, n): shock bolt 4.75 m under 10 m (317), 7.12 m at 10-20 m (2,517), 6.94 m at
20-30 m (615), 14.15 m at 30 m or more (337); snake bite 6.14 m (823), 8.11 m (1,726), 7.57 m (540), 13.99 m (185).
The model beats the placebo reference for both abilities (intervals exclude 0), so it carries some signal, but not
enough to beat a constant range. The ellipses under-cover at both levels; the cause was not tested (their covariance
is taken about the residuals' mean while they are centred on the prediction, so systematic bias is left out).
*Update (25 Dec 2026, P1c):* replaced by the nested ellipses of [`ELLIPSE.md`](ELLIPSE.md), which fix both faults
and pass coverage at 68% and 90% for both abilities with a conformal radius.

Method A (truncated: within r of the prior by construction): the prior scores 3.04 m (shock bolt) and 2.23 m (snake
bite) there, as truncation predicts; the model scores 5.67 m [5.48, 5.92] and 5.42 m [5.11, 5.65]. At 1.5r and 2r
the prior moves to 4.22 / 5.26 m and 3.30 / 4.28 m, the model to 5.85 / 6.16 m and 5.64 / 5.99 m.

Sensitivities (never gate; medians [95%]): a fit on method-A evidence scores 7.25 m [7.01, 7.46] and 6.54 m [6.33,
6.73] on the B held-out casts; g0 at 2x 7.53 m [7.28, 7.80] and 7.10 m [6.85, 7.28], at 0.5x 7.63 m [7.38, 7.94] and
8.17 m [7.92, 8.39]; aim-ray eye height 1.0 / 2.0 m 16.89 / 18.71 m (shock bolt) and 9.27 / 5.80 m (snake bite).
One of the ten primary fold fits (snake bite) ended with `h_launch` at a bound; the others did not.

### What the failure suggests (exploratory, after the gate; [`evidence/calibration_diagnostics.json`](../evidence/calibration_diagnostics.json))

- **Aim pitch correlates with the distance to the damaged enemy**: Spearman 0.418 for shock bolt and 0.492 for snake
  bite, against 0.155 and 0.343 on time-shifted placebo evidence. The median distance rises from about 14 m (lowest
  pitch decile) to 23-25.5 m (shock bolt) and 21-26.6 m (snake bite) in the upper half of pitches, then stays there.
  **Placebo evidence plateaus at about the same distance** (21.4-24.8 m and 20.9-26.3 m), so the plateau may partly
  be where enemies stand relative to the aim, not where throws stop. Walls and ceilings are one possible cause, not
  tested: the data has no map geometry beyond positions.
- **Signed along-range residuals** (model minus proxy, binned by the model's predicted range): at predicted ranges
  under 30 m the model falls short of the proxy (medians -4.02, -5.78, -2.20 m for shock bolt; -5.70, -7.29, -2.81 m
  for snake bite), at 30 m or more it goes past it (+13.84 m and +11.81 m). Binning by the prediction can produce part
  of this pattern from over-spread predictions alone, and the proxy may reflect where enemies stand, so this is not a
  measured trajectory shape.
- **Within the corridor, which caps sideways error by construction, most of the error is along the throw**: median
  absolute along-range error 6.17 m (shock bolt) and 6.67 m (snake bite) vs cross-range 2.44 m and 2.34 m; the
  baseline's cross-range error is the same (2.35 m, 2.26 m).
- **Early vs late first hit** (a post-hoc split at the median delay; point estimates only, no intervals, so no
  difference is claimed either way): shock bolt, first hit within 1.5 s, model 5.36 m vs baseline 6.04 m, later half
  9.56 vs 8.08 m; snake bite 6.95 vs 5.52 m and 8.60 vs 7.78 m. Contamination and flight length are both confounded
  with the split.

These observations come after the result and do not change the verdict.

## Post-gate attempt v2 (written 25 Dec 2026 AFTER the gate failed, BEFORE running it; post hoc)

This attempt is labelled post hoc everywhere. It cannot turn the P1b verdict into a pass; it only tells the human
whether a model that respects the levelling-off is worth keeping. Every series was already used in the scoring above,
so no untouched hold-out exists; the attempt is scored by the same series-held-out folds.

- **Model v2 (range curve):** range = isotonic (non-decreasing) regression of the proxy distance on the aim pitch,
  fitted on the training folds' method-B evidence (scikit-learn `IsotonicRegression(increasing=True,
  out_of_bounds="clip")`); landing = origin + range along the aim bearing. No other variant is run, nothing is tuned.
- **Scored** on the same held-out casts against the same baselines with the same intervals; the bar (<= 6 m and
  below both baselines, point estimates) is reported as "would pass (post hoc)" or "would not pass (post hoc)".
- Written to `evidence/calibration_v2_posthoc.json`.

### Post-hoc v2 result (corrected run, 25 Dec 2026; [`evidence/calibration_v2_posthoc.json`](../evidence/calibration_v2_posthoc.json))

| Post hoc, method-B held-out | Sova shock bolt | Viper snake bite |
|---|---|---|
| v2 range curve, median [95%] | 6.44 m [6.24, 6.59] | **5.66 m [5.47, 5.83]** |
| v2 p80 / within 6 m | 10.74 m / 46.1% | 9.04 m / 53.5% |
| v2 minus median range [95%] | -0.63 m [-0.80, -0.48] | -1.03 m [-1.20, -0.89] |
| v2 minus aim-ray [95%] | -11.76 m [-12.27, -11.32] | -0.86 m [-1.14, -0.60] |
| Aim-ray at 2.0 m eye height (sensitivity), median [95%] | 18.71 m [18.25, 19.16] | **5.80 m [5.59, 6.03]** |
| v2 minus the 2.0 m aim-ray [95%] | -12.27 m [-12.78, -11.79] | **-0.13 m [-0.42, 0.10] (not distinguishable)** |
| v2 by predicted range: 10-20 m / 20-30 m (n) | 5.02 m (1,032) / 7.09 m (2,740) | 5.28 m (1,585) / 6.11 m [5.91, 6.34] (1,682) |
| v2 against time-shifted placebo proxies | 8.13 m [7.51, 8.52] | 6.95 m [6.66, 7.25] |
| v2 real minus placebo [95%] | -1.69 m [-2.11, -1.12] | -1.28 m [-1.63, -0.98] |
| Bar (<= 6 m, below both baselines) | would not pass (post hoc) | would pass (post hoc) |

The curve beats both pre-registered baselines for both abilities, and it scores better on real evidence than on
time-shifted placebo evidence, all with intervals that exclude 0. But for snake bite **a straight aim-ray from 2.0 m
eye height, with no fitted parameter, does about as well** (5.80 m; difference -0.13 m [-0.42, 0.10]); choosing that
height would be just as post hoc. Half of snake bite's casts sit in the 20-30 m bin, where v2 scores 6.11 m [5.91, 6.34]
(point estimate above the bar). The placebo pitch-distance curve is similar to the real one, so the range curve may partly learn where
enemies stand relative to the aim. For snake bite the overall median would clear the bar, by 0.34 m, but **post
hoc**: it was chosen after the pre-registered model failed, and every series had already been used in the first
scoring, so no untouched hold-out exists. Contamination (c = 0.265) and the proxy (centroid of damaged enemies, not a
landing) still apply, and it had no ellipse when this section was written (added in P1c: [`ELLIPSE.md`](ELLIPSE.md)). The P1b verdict stays FAIL.

## Deviations and corrections (after the first run)

- **Fold assignment (fixed, re-run).** The first run (`0f6f806`) assigned folds separately for each evidence set
  (method B, method A, placebos, radius sensitivity), so a series could sit in different folds in different sets: the
  placebo reference, the method-A scores and the method-A fit were not series-held-out. The corrected code uses one
  seeded-hash series-to-fold map over every series with an in-scope cast, for every set. The primary B scoring was
  held out in both runs, but its folds changed with the map, which moved its medians from 8.05 / 7.54 m to 7.22 /
  7.70 m. That a re-partition alone moves the fit by up to 0.8 m is itself a sign that the ballistic fit is fragile on
  this evidence. One comparison changed with it: shock bolt's model minus median range went from +0.95 m [0.61, 1.29]
  (worse) to +0.15 m [-0.11, 0.44] (not distinguishable). The verdict is FAIL in both runs.
- **Intervals added.** Sensitivity, radius and placebo medians now carry series-bootstrap intervals, as the protocol
  asks; v2 now has paired intervals against the aim-ray (1.6 m and the 2.0 m sensitivity) and an interval against its
  placebo reference.
- **Wording in the protocol, corrected here instead of edited there:** "a 6 m bar would be met by anything" means the
  prior would meet it by construction; the gate's 6 m and two-baseline bar come from the project plan, and the
  contamination condition (c <= 0.50) was added by this protocol, not by the plan.
- **Robust loss detail:** `soft_l1` with `f_scale` 2 m is applied to the x and y residual components separately, not to
  the 2D error length; kept as run.
- **Published aggregates:** throw-model parameters, the median-range baseline's fitted ranges and the pitch-to-distance
  table stay in the derived store (licence 3(d): no model trained on the data leaves the project); `evidence/` holds
  error metrics and a coarse pitch summary only.
