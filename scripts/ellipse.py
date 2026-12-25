"""Nested error-ellipse coverage (docs/ELLIPSE.md, protocol bc7e970 written before this code ran).

For each calibrated ability and each estimator (ballistic model, median-range baseline, post-hoc range curve), builds the
68% / 90% ellipses from inner out-of-fold residuals of the training series only and scores them on the held-out series.
Writes ``evidence/ellipse.json``: aggregates only (coverage, intervals, sizes, counts); no matrices, no parameters, no rows.

    uv run python -m scripts.ellipse        # or: make ellipse
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from ingest.config import ConfigError, load_paths
from ingest.store import store_path
from model import baselines, scoring
from model.calibrate import N_BOOT, N_FOLDS, RANGE_LABELS, _fit, _predict, fold_map, folds_of
from model.ellipse import (
    area,
    conformal_radius_sq,
    gaussian_radius_sq,
    mahalanobis_sq,
    nested_oof_residuals,
    range_bin_index,
    second_moment_by_bin,
    semi_axes,
    to_throw_frame,
)
from model.evidence import CALIBRATED, Evidence, attribute, load_casts, load_damage
from model.footprint import Footprint
from model.rangecurve import RangeCurve
from model.throw import start_params

OUT = Path(__file__).resolve().parent.parent / "evidence" / "ellipse.json"
PROTOCOL_COMMIT = "bc7e970"
LEVELS = (0.68, 0.90)
RULES = ("gaussian", "conformal")
ESTIMATORS = {
    "ballistic": "pre-registered ballistic throw model (P1b point gate FAILED)",
    "median_range": "median-range baseline (pre-registered comparator)",
    "range_curve": "POST HOC isotonic pitch -> range curve (written after the P1b gate failed)",
}

# fit(ev, train_mask) -> predict(ev, test_mask) -> (n_test, 2) landing in cm
Predictor = Callable[[Evidence, np.ndarray], np.ndarray]


def make_fitter(name: str, fp: Footprint, gate) -> Callable[[Evidence, np.ndarray], Predictor]:
    if name == "ballistic":
        start = start_params(gate.range_m)

        def fit_b(ev: Evidence, tr: np.ndarray) -> Predictor:
            params = _fit(ev, tr, fp, start).params
            return lambda e, te: _predict(e, te, fp, params)

        return fit_b
    if name == "median_range":

        def fit_m(ev: Evidence, tr: np.ndarray) -> Predictor:
            mr = baselines.median_range_fit(ev.origin[tr, :2], ev.proxy[tr])
            return lambda e, te: baselines.along_bearing_landing(e.origin[te, :2], e.bearing[te], mr)

        return fit_m
    if name == "range_curve":

        def fit_r(ev: Evidence, tr: np.ndarray) -> Predictor:
            rc = RangeCurve().fit(ev.view[tr], ev.origin[tr, :2], ev.proxy[tr])
            return lambda e, te: rc.landing(e.origin[te, :2], e.bearing[te], e.view[te])

        return fit_r
    raise ValueError(name)


def _r(x: float, nd: int = 3) -> float:
    return round(float(x), nd)


def _ci(lo_hi, nd: int = 3) -> list[float]:
    return [round(float(lo_hi[0]), nd), round(float(lo_hi[1]), nd)]


def score_estimator(ev: Evidence, folds: np.ndarray, groups: np.ndarray, fitter, n_boot: int) -> dict[str, Any]:
    n = len(ev)
    pred_te = np.full((n, 2), np.nan)  # outer held-out landings (cm)
    d2_te = np.full(n, np.nan)
    r2 = {(rule, p): np.full(n, np.nan) for rule in RULES for p in LEVELS}
    mat_te = np.full((n, 2, 2), np.nan)
    inner_counts: list[int] = []

    for k in range(N_FOLDS):
        tr, te = folds != k, folds == k
        if not te.any() or tr.sum() < 3:
            continue
        inner_land = np.full((n, 2), np.nan)

        def fit_predict(train_mask: np.ndarray, test_mask: np.ndarray, _land=inner_land) -> np.ndarray:
            land = fitter(ev, train_mask)(ev, test_mask)
            _land[test_mask] = land
            return to_throw_frame((land - ev.proxy[test_mask]) / 100.0, ev.bearing[test_mask])

        res_in = nested_oof_residuals(folds, k, fit_predict)
        ok = tr & ~np.isnan(res_in[:, 0])
        rng_in = np.hypot(*((inner_land[ok] - ev.origin[ok, :2]) / 100.0).T)
        mats = second_moment_by_bin(res_in[ok], rng_in)
        d2_in = mahalanobis_sq(res_in[ok], rng_in, mats)
        inner_counts.append(int(ok.sum()))

        land = fitter(ev, tr)(ev, te)
        pred_te[te] = land
        res = to_throw_frame((land - ev.proxy[te]) / 100.0, ev.bearing[te])
        rng = np.hypot(*((land - ev.origin[te, :2]) / 100.0).T)
        d2_te[te] = mahalanobis_sq(res, rng, mats)
        mat_te[te] = mats[range_bin_index(rng)]
        for p in LEVELS:
            r2[("gaussian", p)][te] = gaussian_radius_sq(p)
            r2[("conformal", p)][te] = conformal_radius_sq(d2_in, p)

    scored = ~np.isnan(d2_te)
    g = groups[scored]
    err = scoring.errors_m(pred_te[scored], ev.proxy[scored])
    rng_s = np.hypot(*((pred_te[scored] - ev.origin[scored, :2]) / 100.0).T)
    bins = range_bin_index(rng_s)
    out: dict[str, Any] = {
        "scored_casts": int(scored.sum()),
        "series": int(len(set(g))),
        "inner_residuals_per_outer_fold": inner_counts,
        "point_median_error_m": _r(np.median(err), 2),  # consistency check against evidence/calibration*.json
        "rules": {},
    }
    for rule in RULES:
        lv: dict[str, Any] = {}
        passes = True
        for p in LEVELS:
            rr = r2[(rule, p)][scored]
            ins = (d2_te[scored] <= rr).astype(float)
            lo, hi = scoring.cluster_bootstrap(ins, g, stat=np.mean, n_boot=n_boot)
            ok_lvl = bool(lo <= p <= hi)
            passes &= ok_lvl
            mats = mat_te[scored]
            along = np.sqrt(rr * mats[:, 0, 0])  # half-extent along the aim (bounding-box half-width)
            cross = np.sqrt(rr * mats[:, 1, 1])  # half-extent across the aim
            ax = np.array([semi_axes(m, r) for m, r in zip(mats, rr, strict=True)])
            ar = np.array([area(m, r) for m, r in zip(mats, rr, strict=True)])
            lv[str(int(round(p * 100)))] = {
                "nominal": p,
                "observed": _r(ins.mean(), 4),
                "ci": _ci((lo, hi), 4),
                "nominal_inside_ci": ok_lvl,
                "radius_sq_median": _r(np.median(rr), 2),
                "half_extent_along_m_median": _r(np.median(along), 1),
                "half_extent_cross_m_median": _r(np.median(cross), 1),
                "semi_major_m_median": _r(np.median(ax[:, 0]), 1),
                "semi_minor_m_median": _r(np.median(ax[:, 1]), 1),
                "area_m2_median": _r(np.median(ar), 0),
                "by_predicted_range": {
                    RANGE_LABELS[b]: {"n": int((bins == b).sum()), "observed": _r(ins[bins == b].mean())}
                    for b in range(4)
                    if (bins == b).any()
                },
            }
        out["rules"][rule] = {"levels": lv, "passes_both_levels": passes}
    return out


def score_ability(con, name: str, dmg: dict, fp: Footprint, n_boot: int) -> dict[str, Any]:
    ac = load_casts(con, name)
    ev = attribute(ac, dmg, method="B")
    groups = np.array([str(s) for s in ev.series], dtype=object)
    folds = folds_of(ev, fold_map(ac))
    res: dict[str, Any] = {"ability": ac.gate.ability, "evidenced_B": len(ev), "estimators": {}}
    for est, label in ESTIMATORS.items():
        t0 = time.time()
        r = score_estimator(ev, folds, groups, make_fitter(est, fp, ac.gate), n_boot)
        r["label"] = label
        r["seconds"] = round(time.time() - t0, 1)
        res["estimators"][est] = r
    # what the product may draw (docs/ELLIPSE.md "What the product may draw")
    draw: dict[str, Any] = {}
    for est, r in res["estimators"].items():
        ok = [rule for rule in RULES if r["rules"][rule]["passes_both_levels"]]
        if not ok:
            draw[est] = "uncalibrated (no radius rule passes at both levels)"
        else:
            best = min(ok, key=lambda rule: r["rules"][rule]["levels"]["90"]["area_m2_median"])
            draw[est] = f"calibrated: {best} radius" + (" (post hoc estimator)" if est == "range_curve" else "")
    res["may_draw"] = draw
    return res


def _commit() -> str:
    try:
        return subprocess.run(  # noqa: S603
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).resolve().parent.parent,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    n_boot = int(argv[argv.index("--n-boot") + 1]) if "--n-boot" in argv else N_BOOT
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    import duckdb

    t0 = time.time()
    con = duckdb.connect(str(store_path(paths)), read_only=True)
    acs = {n: load_casts(con, n) for n in CALIBRATED}
    dmg = load_damage(con, {i for ac in acs.values() for i in ac.by_series})
    fp = Footprint.from_store(con)
    res = {
        "protocol": f"docs/ELLIPSE.md ({PROTOCOL_COMMIT}, before any run)",
        "scored_against": "damage-evidenced proxy (method B), held-out series; not the unobserved true landing",
        "code_commit": _commit(),
        "n_boot": n_boot,
        "abilities": {n: score_ability(con, n, dmg, fp, n_boot) for n in CALIBRATED},
        "seconds": round(time.time() - t0, 1),
        "ran_at": time.strftime("%Y-%m-%d %H:%M"),
    }
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    for n, a in res["abilities"].items():
        for est, r in a["estimators"].items():
            for rule, rr in r["rules"].items():
                lv = rr["levels"]
                print(
                    f"{n:12s} {est:12s} {rule:9s} 68%: {lv['68']['observed']} {lv['68']['ci']}  "
                    f"90%: {lv['90']['observed']} {lv['90']['ci']}  pass={rr['passes_both_levels']}  "
                    f"90% area {lv['90']['area_m2_median']} m2  (n={r['scored_casts']}, median err {r['point_median_error_m']} m)"
                )
        print(n, "may draw:", a["may_draw"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
