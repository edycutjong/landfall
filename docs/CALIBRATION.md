# Calibration: how wrong is the throw model?

GRID records where an ability was cast from and which way the caster was looking, but not where it landed. landfall
infers the landing with a small physical throw model and checks it against the only ground truth the data has: the
positions of enemies the caster damaged right after the cast. This page fixes, **before the first fit**, how that
check is scored, then reports what it measured.

Everything on this page is an aggregate (counts, rates, distances in metres). No rows, coordinates or identifiers.

## Status: RUN on the full GRID data (25 Dec 2026) — the pre-registered gate FAILS

The protocol below was committed (`3730add`) before any model was fitted or scored on GRID data. The first real
numbers: on series the model never saw, the ballistic model misses the damage-evidenced proxy by a median of
**8.05 m** for Sova shock bolt and **7.54 m** for Viper snake bite. That is worse than the plain baseline "the
training median distance along the aim" (7.10 m and 6.69 m), so **neither ability passes** (bar: <= 6 m and better
than both baselines). As pre-registered, the project does not switch on its own: the keep-degraded / fallback call
goes to the human. All figures: [`evidence/calibration.json`](../evidence/calibration.json).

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

## Results (pre-registered run, 25 Dec 2026)

Errors are horizontal distances to the damage-evidenced proxy, in metres, on method-B evidence of held-out series
(every evidenced cast scored once, by a model fitted without its series). Brackets: 95% series-bootstrap interval.

| | Sova shock bolt | Viper snake bite |
|---|---|---|
| Casts in scope / series | 26,256 / 605 | 13,704 / 547 |
| Method-B evidenced casts (yield) / series | 3,786 (14.4%) / 578 | 3,274 (23.9%) / 535 |
| Contamination c (time-shift placebo) | 0.221, partly contaminated | 0.265, partly contaminated |
| Random-bearing placebo ratio | 0.173 | 0.183 |
| Proxy noise floor on B (split half) | 2.2 m | 0.26 m |
| **Model, median [95%]** | **8.05 m [7.72, 8.33]** | **7.54 m [7.35, 7.69]** |
| Model p80 / within 6 m | 15.18 m / 35.4% | 11.45 m / 35.3% |
| Baseline (a) aim-ray, median | 18.19 m | 6.53 m |
| Baseline (b) median range, median | 7.10 m | 6.69 m |
| Prior (nominal range), median | 6.80 m | 6.93 m |
| Model minus aim-ray [95%] | -10.15 m [-10.70, -9.64] | +1.01 m [0.76, 1.25] |
| Model minus median range [95%] | +0.95 m [0.61, 1.29] | +0.84 m [0.61, 1.08] |
| Placebo reference (model vs time-shifted proxies) | 9.38 m | 8.37 m |
| 68% ellipse coverage (provisional) | 0.599 [0.580, 0.618] | 0.472 [0.453, 0.489] |
| 90% ellipse coverage (provisional) | 0.789 [0.774, 0.805] | 0.771 [0.755, 0.786] |
| **Gate** | **FAIL** (not below median range) | **FAIL** (not below either baseline) |

By predicted range (model median): shock bolt 6.58 m under 10 m (n 514), 8.07 m at 10-20 m (2,494), 7.37 m at
20-30 m (485), 15.37 m at 30 m or more (293); snake bite 5.76 m (778), 7.91 m (1,735), 7.52 m (570), 14.06 m (191).
The ellipses under-cover at both levels: the residuals are heavier-tailed than a Gaussian.

Method A (truncated, within r of the prior by construction): the prior scores 3.04 m (shock bolt) and 2.23 m
(snake bite) there, the model 6.73 m and 5.18 m, which is what truncation predicts. Widening the disc to 1.5r and 2r
moves the prior to 4.22 / 5.26 m and 3.29 / 4.28 m while the model stays near 6.7-7.0 m and 5.5-5.9 m.

Sensitivities (never gate): a fit on method-A evidence scores 6.83 m and 6.72 m on the B held-out casts (closer to
the prior's range, as expected); g0 at 2x scores 6.79 m and 6.92 m, at 0.5x 8.19 m and 8.40 m; aim-ray eye height
1.0 / 2.0 m scores 16.89 / 18.71 m (shock bolt) and 9.27 / 5.80 m (snake bite). No fold's fit hit a parameter bound.

### What the failure means (exploratory, after the gate; [`evidence/calibration_diagnostics.json`](../evidence/calibration_diagnostics.json))

- **Aim pitch does carry range information.** Spearman correlation of pitch with proxy distance: 0.418 for shock bolt
  (0.155 on time-shifted placebo evidence) and 0.492 for snake bite (0.343 placebo). The median proxy distance rises
  with pitch from about 14 m (lowest pitch decile) to about 25-27 m and then **levels off**: above a few degrees of
  pitch, throws stop at about 25 m whatever the angle.
- **The arc does not level off.** A ballistic arc keeps going further as pitch rises, so the model overshoots exactly
  where real throws are cut short (walls and ceilings stop them; the data has no map geometry beyond positions, and
  the corridor ends at 45 m / 35 m). Its error at a predicted 30 m or more is 14-15 m.
- **The error is along the throw, not sideways.** Median absolute along-range error 7.10 m (shock bolt) and 6.42 m
  (snake bite) vs cross-range 2.44 m and 2.36 m; the baseline has the same cross-range error (2.35 m, 2.26 m).
- **Contamination matters for shock bolt.** On the half of casts whose first hit comes within 1.5 s, the model scores
  5.95 m vs the baseline's 6.05 m; on the later half 10.48 m vs 8.07 m. For snake bite the model loses in both halves
  (6.79 vs 5.51 m; 8.35 vs 7.77 m).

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

### Post-hoc v2 result (25 Dec 2026; [`evidence/calibration_v2_posthoc.json`](../evidence/calibration_v2_posthoc.json))

| Post hoc, method-B held-out | Sova shock bolt | Viper snake bite |
|---|---|---|
| v2 range curve, median [95%] | 6.41 m [6.23, 6.55] | **5.67 m [5.51, 5.86]** |
| v2 p80 / within 6 m | 10.69 m / 46.3% | 9.04 m / 53.5% |
| v2 minus median range [95%] | -0.68 m [-0.83, -0.50] | -1.02 m [-1.17, -0.85] |
| Aim-ray / median range (same casts) | 18.19 m / 7.10 m | 6.53 m / 6.69 m |
| v2 against time-shifted placebo proxies | 8.10 m [7.55, 8.54] | 6.89 m [6.62, 7.15] |
| Bar (<= 6 m, below both baselines) | would not pass (post hoc) | would pass (post hoc) |

The curve respects the levelling-off and beats the constant range for both abilities, with intervals that exclude 0.
It also beats its own placebo reference, so it is not only learning where enemies stand relative to the aim. For snake
bite it would clear the bar, but **post hoc**: it was chosen after the pre-registered model failed, on series the
first scoring had already used. Contamination (c = 0.265) and the proxy (centroid of victims, not a landing) still
apply, and it has no ellipse yet. The P1b verdict stays FAIL; this is input to the human's call.

