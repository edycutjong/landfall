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
