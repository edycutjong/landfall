# Error ellipses: protocol (written before any run)

landfall never sees where an ability landed. It estimates the landing, and the error ellipse says how far off that
estimate usually is. An ellipse is only worth drawing if it is honest: a "68% ellipse" should contain the evidence
about 68% of the time on series the model never saw. This file fixes how that is measured **before** the first run;
results are appended below the line, and nothing above it changes after the run (corrections go in a dated
"Deviations" section).

It replaces the provisional coverage of `docs/CALIBRATION.md` (Block 1), which under-covered for both abilities
(68%: 0.637 shock bolt, 0.469 snake bite) and had two known faults: the covariance came from the model's own
training residuals (in-sample, so too small), and it was taken about the residuals' mean while the ellipse is centred
on the prediction (so systematic bias was left out).

## What is scored

- **Abilities:** the two calibrated abilities, Sova shock bolt and Viper snake bite (`model/evidence.py` `CALIBRATED`).
- **Evidence:** method-B corridor evidence (`docs/CALIBRATION.md`), the same casts, folds and damage-evidenced proxy
  as the P1b calibration. The ellipse is scored against the **damage-evidenced proxy**, not the true landing (which
  is never observed). The proxy has its own noise (split-half floor 2.2 m shock bolt) and contamination
  (c = 0.221 / 0.265), so coverage here means "contains where the damage evidence puts it".
- **Estimators (three, each scored separately):**
  1. the pre-registered ballistic throw model (`model/throw.py`), the spec's model, whose point gate FAILED in P1b;
  2. the median-range baseline (`model/baselines.py`), pre-registered as a comparator in P1b;
  3. the isotonic pitch -> range curve (`model/rangecurve.py`), **post hoc** (written after the P1b gate failed;
     labelled post hoc wherever it is reported).

## How an ellipse is built (nested, so the scored series never shape it)

Folds: the P1b series fold map (5 folds, one seeded hash over every series with an in-scope cast).
For each outer fold k (the held-out series):

1. **Inner out-of-fold residuals.** For each other fold j != k, fit the estimator on the training folds minus j and
   predict fold j. Every training cast thus gets a residual from a fit that did not see its series.
   Residual = estimate minus proxy, in metres, rotated into the **throw frame** (along the aim bearing, left of it).
2. **Shape.** Per predicted-range bin (< 10, 10-20, 20-30, >= 30 m, the P1b bins), the 2x2 **second-moment matrix
   about zero** of those inner residuals (so a systematic bias widens the ellipse instead of being dropped). A bin
   with fewer than 20 inner residuals uses the ability-wide matrix.
3. **Radius**, two rules, both scored:
   - **Gaussian:** squared Mahalanobis radius = chi-square(2 dof) quantile (2.279 for 68%, 4.605 for 90%).
   - **Conformal:** squared radius = the finite-sample p-quantile (rank ceil((n + 1) p) of n) of the inner residuals'
     squared Mahalanobis distances under their own bin's matrix. Makes no Gaussian assumption; error tails here are
     heavy (P1b: shock-bolt p80 14.2 m against a 7.2 m median).
4. **Score.** The estimator fitted on all training folds predicts the held-out fold k; a held-out cast is "inside"
   when its throw-frame residual's squared Mahalanobis distance (fold k's matrix for its predicted-range bin) is at
   most the radius.

Known asymmetry, accepted: the inner fits use 3 of the 4 training folds and the scored fit uses all 4, so inner
residuals are slightly larger than the scored ones (this errs toward over-coverage).

## Metrics and the pass rule

- **Coverage** at 68% and 90% nominal, per ability, estimator and radius rule, with a 95% series-cluster bootstrap
  interval (2,000 resamples of series, seeded; fold map held fixed).
- **Pass (spec.md success metric, unchanged):** for an ability, the nominal level lies inside the interval of
  observed coverage, at **both** 68% and 90%.
- **Size**, so an honest-but-useless ellipse is visible: on held-out casts, the median along-range and cross-range
  semi-axes (m) and the median area (m^2) of the 68% and 90% ellipses.
- **Descriptive only (no pass rule):** coverage per predicted-range bin.

## What the product may draw

- An ellipse is drawn as **calibrated** only for an (ability, estimator, radius rule) that passes. If both radius
  rules pass, the one with the smaller median 90% area. A rule that fails at either level is drawn, if at all, only
  labelled "uncalibrated" (spec.md: anything without calibration is labelled, never hidden).
- Passing coverage does not rescue a point estimate that failed its gate: the ballistic model's P1b verdict stays
  FAIL. Which estimator the product uses for landings is the human's call (decision page `p1b-verdict`), not this file's.
- The post-hoc range curve's coverage is reported, labelled post hoc, and never changes either verdict.

## Implementation fixed before the run

- `model/ellipse.py` (pure functions, tested on synthetic data): throw-frame rotation and its inverse, per-bin second
  moment, squared Mahalanobis distance, Gaussian and conformal radii, semi-axes and area, nested out-of-fold residuals
  for any fit/predict pair, coverage, and an ellipse outline polygon in map coordinates (for the UI).
- `scripts/ellipse.py` -> `evidence/ellipse.json`: aggregates only (coverage, intervals, sizes, counts); no fitted
  parameters, no matrices, no per-cast rows (licence 3(d), as for `evidence/calibration.json`).
- `make ellipse` runs it against the derived store.

---

## Results (25 Dec 2026; first run 22:37 WIB at 84b0a42, re-runs at a0e1eb5 and c20d821 with the same figures)

Figures from [`evidence/ellipse.json`](../evidence/ellipse.json). Held-out casts scored against the damage-evidenced
proxy; brackets are 95% series-bootstrap intervals (2,000 resamples). Sova shock bolt: 3,786 casts in 578 series;
Viper snake bite: 3,274 casts in 535 series (the P1b method-B sets). Each estimator's held-out median point error
matches `evidence/calibration*.json` (7.22 / 7.07 / 6.44 m and 7.70 / 6.70 / 5.66 m), so the folds and fits are the
P1b ones.

**Read every figure below as conditional on the evidence.** Only casts with corridor-gated damage are scored: an
enemy hit within 25 degrees of the aim, 2-45 m away (shock bolt) or 2-35 m (snake bite), inside the damage time window.
That is 14.4% of in-scope shock bolts (3,786 of 26,256) and 23.9% of snake bites (3,274 of 13,704), and about a
quarter of that evidence is estimated to be unrelated hits (time-shift placebo c = 0.221 / 0.265). The corridor caps
the sideways error by construction (at most distance x sin 25 degrees: about 8.5 m at 20 m), so the across-the-aim
sizes below are not a measure of how well direction is known. For a cast without such damage the ellipse is an
untested extrapolation.

**Coverage, conformal radius (passes at both levels for every row):**

| Ability · estimator | 68% observed | 90% observed | 68% ellipse, half-length along x across the aim | 90% ellipse | 90% area |
|---|---|---|---|---|---|
| shock bolt · ballistic | 0.686 [0.668, 0.704] | 0.900 [0.889, 0.912] | 14.4 m x 5.5 m | 22.6 m x 8.6 m | 607 m² |
| shock bolt · median range | 0.680 [0.662, 0.697] | 0.900 [0.888, 0.911] | 11.9 m x 5.6 m | 17.7 m x 8.4 m | 469 m² |
| shock bolt · range curve (post hoc) | 0.681 [0.665, 0.697] | 0.901 [0.891, 0.911] | 11.7 m x 6.3 m | 16.6 m x 8.9 m | 466 m² |
| snake bite · ballistic | 0.666 [0.648, 0.684] | 0.888 [0.875, 0.902] | 12.2 m x 4.8 m | 16.7 m x 6.6 m | 379 m² |
| snake bite · median range | 0.679 [0.661, 0.696] | 0.900 [0.889, 0.910] | 10.9 m x 5.4 m | 14.4 m x 7.0 m | 317 m² |
| snake bite · range curve (post hoc) | 0.680 [0.664, 0.696] | 0.899 [0.888, 0.909] | 9.3 m x 5.9 m | 13.1 m x 8.3 m | 342 m² |

Sizes are medians over held-out casts: half-extent along the aim and across it (the major axis lies along the aim in
every row: median semi-major and median along half-extent agree within 0.1 m).

**Coverage, Gaussian radius (fails in 5 of 6 rows; a row passes only when both its 68% and 90% intervals hold the
claim. Counted per check, as the app's calibration page counts them, 5 of 12 hold: 2 of 6 for shock bolt, 3 of 6 for
snake bite):** shock bolt ballistic 0.719 [0.702, 0.736] at 68% and
0.887 [0.875, 0.899] at 90%; median range 0.716 / 0.902; range curve 0.692 / 0.910; snake bite ballistic 0.679 / 0.913;
median range 0.663 / 0.929. Only the post-hoc range curve for snake bite passes (0.677 [0.662, 0.694] / 0.904
[0.893, 0.915]). The chi-square radius misses in both directions (whether from non-Gaussian errors or from the bias
kept in the zero-centred shape was not separated): it over-covers at 68% for
shock bolt (ballistic 0.719, median range 0.716) and at 90% for the shock-bolt range curve (0.910 [0.9001, 0.9194])
and snake bite (ballistic 0.913, median range 0.929); it under-covers at 90% for the shock-bolt ballistic model
(0.887) and at 68% for the snake-bite median range (0.663 [0.6444, 0.6799]).

**Per predicted-range bin (descriptive):** the conformal radius is one per fold, so bins differ. Ballistic rows run
0.62-0.75 at 68% (lowest: snake bite 20-30 m, 0.620, n = 540) and 0.87-0.95 at 90%; e.g. shock bolt ballistic at 90%: 0.902 under 10 m (317), 0.890 at 10-20 m (2,517), 0.914 at 20-30 m (615), 0.947 at 30 m or more
(337); snake bite ballistic 0.869 under 10 m (823). The median-range baseline puts every cast in the 20-30 m bin (one
range per fold). The range curve's under-10 m bins are tiny (14 and 7 casts, all inside).

### What this means

- **The ellipses are the right size on average, but large.** Built without the series they are scored on, the
  conformal 68% and 90% ellipses contain the corridor-gated damage evidence at their nominal rates for both abilities
  and all three estimators. This is the spec's ellipse metric (nominal inside the interval at both levels): **PASS**
  for shock bolt and snake bite. A conformal radius with random series folds is expected to reach nominal coverage for
  almost any estimator, the failed ballistic model included, so the pass shows the sizing procedure works; it says
  nothing about how well the landing is located. Size is what separates the estimators.
- **They are long and thin.** Across the aim the 68% ellipse reaches 4.8-6.3 m either side, along it 9.3-14.4 m
  (19-29 m end to end). The across figure is capped by the corridor (above), so this does not show that direction is
  known better than distance. A 68% ellipse 19-29 m long reads as "somewhere down this lane", not a spot.
- **Passing coverage does not rescue the point estimate.** The ballistic model's ellipse is the largest of the three
  for both abilities; the P1b verdict stays FAIL. Which estimator the product draws landings with is the human's call.
- Per the protocol, the product may draw the conformal ellipse as calibrated for every row above (the post-hoc range
  curve labelled post hoc), with the evidence condition beside it; the Gaussian rule is not used.

### Caveats

- Scored against the damage-evidenced proxy, which carries its own noise and contamination (c = 0.221 / 0.265), not
  the true landing. Proxy noise in the residuals would make the ellipses wider than the true landing error
  requires, while the corridor drops off-aim cases and would make them narrower; the net direction is not measured.
- The shape and the conformal radius are estimated on the same inner residuals, so the exact finite-sample
  split-conformal guarantee does not strictly apply (pointed out by Junie in J4; with 2,500+ inner residuals per fold
  and 3 numbers per bin shape the effect is expected to be small, not measured).
- Exchangeability is assumed at the series level with random folds (not date order): this is carry-over between
  series, not a forecast for future matches.
- Coverage is marginal over casts; a single cast's ellipse can be wrong in a way the average hides (ballistic rows
  per bin: 0.62-0.75 at 68%, 0.87-0.95 at 90%).

### Deviations and notes (written after the run)

- The protocol lists "coverage" among the `model/ellipse.py` functions; Junie's module has `inside`, and coverage and
  its interval are computed in `scripts/ellipse.py`. The protocol promises median areas at 68% and 90%; the table shows
  the 90% area, and the 68% medians are in `evidence/ellipse.json` (ballistic / median range / range curve: shock bolt
  246 / 210 / 231 m², snake bite 202 / 185 / 174 m²).
- The protocol expected heavy tails ("error tails here are heavy"). They do not show in the 90% radius: the conformal
  squared radius exceeds the chi-square 4.605 only for shock bolt ballistic (median over held-out casts of their fold radius 5.00; the others
  4.09-4.57; from `evidence/ellipse.json` as committed in 7bc21cf, before that field was dropped).
- "Inner residuals are slightly larger than the scored ones" (protocol) was not measured.
- The first run's figures (84b0a42) were printed to the console and not committed; a0e1eb5 changed only the printed
  precision (4 decimals) and c20d821 only dropped an unused `radius_sq_median` field (QA round 3); each re-run gave
  the same coverage, intervals and sizes.
- QA round 3 added leak spy tests for `scripts/ellipse.py` (exact training masks per outer fold; corrupting the scored
  fold's evidence leaves its radius unchanged), both mutation-checked. The map's landing-plane heights
  (`model/footprint.py`, caster positions only, no damage evidence) are pooled over all series, as in P1b.
