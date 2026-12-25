"""EXPLORATORY diagnosis of the P1b calibration, run AFTER the pre-registered gate result. Never gates anything.

Question: why does the 3-parameter ballistic model lose to a constant range along the aim? Writes
``evidence/calibration_diagnostics.json`` (aggregates only):
- does the aim pitch carry range information? Spearman rho of pitch vs proxy distance, real vs time-shifted placebo,
  and the median proxy distance per pitch decile;
- which error component dominates: along-range vs cross-range, held-out, model vs median-range baseline;
- does the gap close on early damage (first hit soon after the cast, fewer rifle hits)?

    uv run python -m scripts.diagnose_calibration
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from ingest.config import ConfigError, load_paths
from ingest.store import store_path
from model import baselines, scoring
from model.calibrate import _fit, _predict, fold_map, folds_of, throw_frame
from model.evidence import CALIBRATED, Evidence, attribute, load_casts, load_damage
from model.footprint import Footprint
from model.throw import start_params

OUT = Path(__file__).resolve().parent.parent / "evidence" / "calibration_diagnostics.json"


def _pitch_deg(ev: Evidence) -> np.ndarray:
    v = ev.view / np.linalg.norm(ev.view, axis=1, keepdims=True)
    return np.degrees(np.arcsin(np.clip(v[:, 2], -1, 1)))


def _dist_m(ev: Evidence) -> np.ndarray:
    return np.hypot(*((ev.proxy - ev.origin[:, :2]) / 100.0).T)


def _pitch_profile(ev: Evidence) -> dict:
    p, d = _pitch_deg(ev), _dist_m(ev)
    edges = np.quantile(p, np.linspace(0, 1, 11))
    med = []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        m = (p >= lo) & (p <= hi)
        med.append(float(np.median(d[m])))
    rho = spearmanr(p, d)
    # a coarse summary only (no full pitch -> distance table: that table would itself be a fitted range curve)
    return {"spearman_rho_pitch_vs_distance": round(float(rho.statistic), 3), "n": len(p),
            "median_distance_lowest_pitch_decile_m": round(med[0], 1),
            "median_distance_top_half_pitch_deciles_m": [round(min(med[5:]), 1), round(max(med[5:]), 1)]}


def diagnose(con, name: str, fp: Footprint, dmg: dict) -> dict:
    ac = load_casts(con, name)
    ev = attribute(ac, dmg, method="B")
    ev_j = attribute(ac, dmg, method="B", placebo="jitter")
    fmap = fold_map(ac)
    folds = folds_of(ev, fmap)
    n_folds = max(fmap.values()) + 1
    pred_m, pred_r = np.full((len(ev), 2), np.nan), np.full((len(ev), 2), np.nan)
    start = start_params(ac.gate.range_m)
    for k in range(n_folds):
        tr, te = folds != k, folds == k
        r = _fit(ev, tr, fp, start)
        pred_m[te] = _predict(ev, te, fp, r.params)
        mr = baselines.median_range_fit(ev.origin[tr, :2], ev.proxy[tr])
        pred_r[te] = baselines.along_bearing_landing(ev.origin[te, :2], ev.bearing[te], mr)
    comp = {}
    for label, pred in (("model", pred_m), ("median_range", pred_r)):
        tf = np.abs(throw_frame((pred - ev.proxy) / 100.0, ev.bearing))
        comp[label] = {"median_abs_along_m": round(float(np.median(tf[:, 0])), 2),
                       "median_abs_cross_m": round(float(np.median(tf[:, 1])), 2)}
    first_dt = np.array([min(e[0] for e in evs) for evs in ev.events]) / 1000.0 - ev.cast_t / 1000.0
    cut = float(np.median(first_dt))
    early_m = first_dt <= cut
    e_model, e_range = scoring.errors_m(pred_m, ev.proxy), scoring.errors_m(pred_r, ev.proxy)
    early = {"early_first_hit": {"cut_s": round(cut, 2), "n": int(early_m.sum()),
                                 "model_median_m": round(float(np.median(e_model[early_m])), 2),
                                 "median_range_median_m": round(float(np.median(e_range[early_m])), 2)},
             "late_first_hit": {"n": int((~early_m).sum()),
                                "model_median_m": round(float(np.median(e_model[~early_m])), 2),
                                "median_range_median_m": round(float(np.median(e_range[~early_m])), 2)}}
    signed = throw_frame((pred_m - ev.proxy) / 100.0, ev.bearing)[:, 0]   # + = model lands beyond the proxy
    lab = scoring.range_bin_labels(np.hypot(*((pred_m - ev.origin[:, :2]) / 100.0).T))
    signed_by_bin = {b: {"n": int((lab == b).sum()),
                         "median_signed_along_m": round(float(np.median(signed[lab == b])), 2) if (lab == b).any() else None}
                     for b in ("<10", "10-20", "20-30", ">=30")}
    model_rng = np.hypot(*((pred_m - ev.origin[:, :2]) / 100.0).T)
    return {
        "pitch_vs_distance_real_B": _pitch_profile(ev),
        "pitch_vs_distance_placebo_B": _pitch_profile(ev_j) if len(ev_j) > 20 else None,
        "error_components_heldout": comp,
        "signed_along_residual_by_model_range_bin": signed_by_bin,
        "spearman_rho_model_range_vs_proxy_distance": round(float(spearmanr(model_rng, _dist_m(ev)).statistic), 3),
        "proxy_distance_quantiles_m": [round(float(q), 1) for q in np.quantile(_dist_m(ev), [0.1, 0.25, 0.5, 0.75, 0.9])],
        **early,
    }


def main() -> int:
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    import duckdb

    con = duckdb.connect(str(store_path(paths)), read_only=True)
    fp = Footprint.from_store(con)
    acs = {n: load_casts(con, n) for n in CALIBRATED}
    dmg = load_damage(con, {i for ac in acs.values() for i in ac.by_series})
    res = {"label": "EXPLORATORY, run after the pre-registered gate result (docs/CALIBRATION.md); never gates",
           "abilities": {n: diagnose(con, n, fp, dmg) for n in CALIBRATED},
           "ran_at": time.strftime("%Y-%m-%d %H:%M")}
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
