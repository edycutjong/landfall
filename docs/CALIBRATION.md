# Calibration: how wrong is the throw model?

GRID records where an ability was cast from and which way the caster was looking, but not where it landed. landfall
infers the landing with a small physical throw model and checks it against the only ground truth the data has: the
positions of enemies the caster damaged right after the cast. This page fixes, **before the first fit**, how that
check is scored, then reports what it measured.

Everything on this page is an aggregate (counts, rates, distances in metres). No rows, coordinates or identifiers.

## Status: protocol committed, NOT yet fitted

Results land below the protocol in a later commit. Git history shows this protocol was committed before any model
was fitted or scored on GRID data.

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

## Results

Not yet run.
