"""Held-out calibration of the throw model, exactly as pre-registered in docs/CALIBRATION.md ("Protocol").

Per calibrated ability: method-B evidence -> 5 series-grouped outer folds -> fit on 4, score on the 5th (model, aim-ray
baseline (a), median-range baseline (b), nominal-range prior, placebo reference) -> series-bootstrap intervals ->
provisional ellipse coverage -> gate. Sensitivities (g0, method-A fit, eye height, method-A scoring at r/1.5r/2r) are
reported and never gate. Returns aggregates only; fitted parameters stay in the derived store (licence 3(d): no model
trained on the data leaves the project), never in the repo.
"""

from __future__ import annotations

import dataclasses
import time
from typing import Any

import numpy as np
from scipy.stats import chi2

from model import baselines, scoring
from model.evidence import CALIBRATED, AbilityCasts, Evidence, attribute, load_casts, load_damage, nominal_range_cm
from model.footprint import Footprint
from model.throw import G0, ThrowParams, fit, landing, start_params
from scripts.day0.checks import _noise_and_cloud

EYE_HEIGHT_CM = 160.0
EYE_SENSITIVITY_CM = (100.0, 200.0)
G_SENSITIVITY = (0.5, 2.0)
RADIUS_SENSITIVITY = (1.0, 1.5, 2.0)
N_FOLDS = 5
N_BOOT = 2000
RANGE_LABELS = ("<10", "10-20", "20-30", ">=30")
MIN_BIN_RESIDUALS = 20
CONTAMINATION_MAX = 0.50
ERROR_BAR_M = 6.0


def _r(x: float | None, nd: int = 3) -> float | None:
    return None if x is None else round(float(x), nd)


def _ci(ci: tuple[float, float] | None, nd: int = 2) -> list[float] | None:
    if ci is None or not np.all(np.isfinite(ci)):
        return None
    return [round(float(ci[0]), nd), round(float(ci[1]), nd)]


def _summ(err: np.ndarray, groups: np.ndarray, n_boot: int) -> dict[str, Any]:
    out = dict(scoring.summarize(err))
    out["median_ci"] = _ci(scoring.cluster_bootstrap(err, groups, n_boot=n_boot)) if len(err) else None
    return out


def fold_map(ac: AbilityCasts) -> dict[int, int]:
    """ONE series -> fold map from every series with an in-scope cast, shared by every evidence set (B, A, placebos,
    radius sensitivity), so a held-out series is held out for all of them. (Round-1 QA: assigning folds per evidence
    set gave a series different folds in different sets.)"""
    series = sorted(ac.by_series)
    return dict(zip(series, scoring.fold_of([str(s) for s in series], k=N_FOLDS).tolist(), strict=True))


def folds_of(ev: Evidence, fmap: dict[int, int]) -> np.ndarray:
    return np.array([fmap[int(s)] for s in ev.series], dtype=int)


def unpaired_diff_bootstrap(err_a: np.ndarray, g_a: np.ndarray, err_b: np.ndarray, g_b: np.ndarray,
                            n_boot: int, seed: int = scoring.SEED) -> dict[str, Any]:
    """median(a) - median(b) for two cast sets sharing series: resample series (the union), take both sets' casts."""
    if not len(err_a) or not len(err_b):
        return {"point": None, "ci": None}
    ua = {}
    for k, g in enumerate(g_a):
        ua.setdefault(g, ([], []))[0].append(k)
    for k, g in enumerate(g_b):
        ua.setdefault(g, ([], []))[1].append(k)
    keys = sorted(ua)
    rows = [(np.array(ua[k][0], dtype=int), np.array(ua[k][1], dtype=int)) for k in keys]
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_boot):
        pick = rng.choice(len(rows), len(rows), replace=True)
        ia = np.concatenate([rows[j][0] for j in pick])
        ib = np.concatenate([rows[j][1] for j in pick])
        if len(ia) and len(ib):
            out.append(np.median(err_a[ia]) - np.median(err_b[ib]))
    lo, hi = np.percentile(out, [2.5, 97.5])
    return {"point": _r(np.median(err_a) - np.median(err_b), 2), "ci": _ci((lo, hi))}


def _plane(fp: Footprint, ev: Evidence, mask: np.ndarray):
    return fp.plane_for(fp.map_codes([m for m, k in zip(ev.maps, mask, strict=True) if k]))


def _sub(ev: Evidence, mask: np.ndarray) -> dict[str, np.ndarray]:
    return {"origin": ev.origin[mask], "view": ev.view[mask], "vel": ev.vel[mask]}


def _fit(ev: Evidence, mask: np.ndarray, fp: Footprint, start: ThrowParams, g: float = G0):
    return fit(**_sub(ev, mask), proxy_xy=ev.proxy[mask], plane=_plane(fp, ev, mask), start=start, g=g)


def _predict(ev: Evidence, mask: np.ndarray, fp: Footprint, p: ThrowParams, g: float = G0) -> np.ndarray:
    return landing(**_sub(ev, mask), p=p, plane=_plane(fp, ev, mask), g=g)


def _err_m(pred_cm: np.ndarray, proxy_cm: np.ndarray) -> np.ndarray:
    return scoring.errors_m(pred_cm, proxy_cm)


def throw_frame(res_m: np.ndarray, bearing: np.ndarray) -> np.ndarray:
    """Residuals (n, 2) rotated into (along the aim bearing, left of it)."""
    return np.c_[np.einsum("ij,ij->i", res_m, bearing), bearing[:, 0] * res_m[:, 1] - bearing[:, 1] * res_m[:, 0]]


def bin_covariances(res_tf: np.ndarray, range_m: np.ndarray) -> np.ndarray:
    """(4, 2, 2) throw-frame covariance per range bin; a bin with < MIN_BIN_RESIDUALS uses the ability-wide one."""
    lab = scoring.range_bin_labels(range_m)
    wide = np.cov(res_tf, rowvar=False)
    return np.array([np.cov(res_tf[lab == b], rowvar=False) if (lab == b).sum() >= MIN_BIN_RESIDUALS else wide
                     for b in RANGE_LABELS])


def coverage(res_tf: np.ndarray, range_m: np.ndarray, groups: np.ndarray, covs: np.ndarray, n_boot: int) -> dict:
    """Share of held-out residuals inside the 68% / 90% Gaussian ellipse of their own fold's bin covariance."""
    idx = np.searchsorted([10, 20, 30], range_m, side="right")
    sel = covs[np.arange(len(res_tf)), idx]
    d2 = np.einsum("ni,ni->n", res_tf, np.linalg.solve(sel, res_tf[..., None])[..., 0])
    out = {}
    for lvl in (68, 90):
        inside = (d2 <= chi2.ppf(lvl / 100, 2)).astype(float)
        out[str(lvl)] = {"nominal": lvl / 100, "observed": _r(inside.mean()), "n": len(inside),
                         "ci": _ci(scoring.cluster_bootstrap(inside, groups, stat=np.mean, n_boot=n_boot), 3)}
    return out


def gate_verdict(median_m: float, aimray_m: float, medrange_m: float, c: float | None) -> str:
    if c is None or c > CONTAMINATION_MAX:
        return "FAIL"
    return "PASS" if median_m <= ERROR_BAR_M and median_m < aimray_m and median_m < medrange_m else "FAIL"


def _yield(ev: Evidence, ac: AbilityCasts) -> float:
    return len(ev) / ac.n_casts if ac.n_casts else 0.0


def calibrate_ability(con, fp: Footprint, ac: AbilityCasts, dmg: dict, *, n_boot: int = N_BOOT,
                      sensitivities: bool = True) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns (aggregates for evidence/calibration.json, private fitted parameters for the derived store)."""
    gate = ac.gate
    start = start_params(gate.range_m)
    cap_cm = gate.corridor_max_m * 100.0
    ev = attribute(ac, dmg, method="B")
    ev_a = attribute(ac, dmg, method="A")
    ev_j = attribute(ac, dmg, method="B", placebo="jitter")
    ev_r = attribute(ac, dmg, method="B", placebo="rotate")
    y_b = _yield(ev, ac)
    contamination = _yield(ev_j, ac) / y_b if y_b else None
    rotate_ratio = _yield(ev_r, ac) / y_b if y_b else None
    if len(ev) < 3 * N_FOLDS:
        return {"casts": ac.n_casts, "evidenced_B": len(ev), "verdict": "INCONCLUSIVE (too little evidence)"}, {}

    groups = np.array([str(s) for s in ev.series], dtype=object)
    fmap = fold_map(ac)
    folds = folds_of(ev, fmap)
    n = len(ev)
    pred = {k: np.full((n, 2), np.nan) for k in ("model", "aimray", "medrange", "prior", "model_fitA",
                                                  "aimray_eye100", "aimray_eye200", "model_g0.5", "model_g2.0")}
    cov_per_cast = np.full((n, 4, 2, 2), np.nan)
    fold_params: list[dict[str, float]] = []
    at_bound: list[list[str]] = []
    medrange_m: list[float] = []
    j_groups = np.array([str(s) for s in ev_j.series], dtype=object)
    j_folds = folds_of(ev_j, fmap)
    pred_j = np.full((len(ev_j), 2), np.nan)
    a_groups = np.array([str(s) for s in ev_a.series], dtype=object)
    a_folds = folds_of(ev_a, fmap)
    pred_a = np.full((len(ev_a), 2), np.nan)
    params_by_fold: dict[int, ThrowParams] = {}

    for k in range(N_FOLDS):
        tr, te = folds != k, folds == k
        if not te.any() or tr.sum() < 3:
            continue
        r = _fit(ev, tr, fp, start)
        params_by_fold[k] = r.params
        fold_params.append(r.params.as_dict())
        at_bound.append(r.at_bound)
        pred["model"][te] = _predict(ev, te, fp, r.params)
        # provisional coverage: training residuals in the throw frame, per predicted-range bin
        tr_pred = _predict(ev, tr, fp, r.params)
        tr_res = throw_frame((tr_pred - ev.proxy[tr]) / 100.0, ev.bearing[tr])
        tr_rng = np.hypot(*((tr_pred - ev.origin[tr, :2]) / 100.0).T)
        cov_per_cast[te] = bin_covariances(tr_res, tr_rng)
        # comparators on the same held-out casts
        plane_te = _plane(fp, ev, te)
        pred["aimray"][te] = baselines.aimray_landing(ev.origin[te], ev.view[te], plane_te, cap_cm, EYE_HEIGHT_CM)
        mr = baselines.median_range_fit(ev.origin[tr, :2], ev.proxy[tr])
        medrange_m.append(mr / 100.0)
        pred["medrange"][te] = baselines.along_bearing_landing(ev.origin[te, :2], ev.bearing[te], mr)
        pred["prior"][te] = baselines.along_bearing_landing(ev.origin[te, :2], ev.bearing[te], nominal_range_cm(gate))
        # placebo reference + method-A scoring with this fold's model (casts of held-out series only)
        if len(ev_j) and (j_folds == k).any():
            pred_j[j_folds == k] = _predict(ev_j, j_folds == k, fp, r.params)
        if len(ev_a) and (a_folds == k).any():
            pred_a[a_folds == k] = _predict(ev_a, a_folds == k, fp, r.params)
        if sensitivities:
            for eye in EYE_SENSITIVITY_CM:
                pred[f"aimray_eye{int(eye)}"][te] = baselines.aimray_landing(ev.origin[te], ev.view[te], plane_te,
                                                                              cap_cm, eye)
            for gm in G_SENSITIVITY:
                rg = _fit(ev, tr, fp, start, g=G0 * gm)
                pred[f"model_g{gm}"][te] = _predict(ev, te, fp, rg.params, g=G0 * gm)
            a_tr = a_folds != k
            if a_tr.sum() >= 3:
                ra = _fit(ev_a, a_tr, fp, start)
                pred["model_fitA"][te] = _predict(ev, te, fp, ra.params)

    scored = ~np.isnan(pred["model"][:, 0])
    g_s = groups[scored]
    err = {k: _err_m(v[scored], ev.proxy[scored]) for k, v in pred.items() if not np.isnan(v[scored]).any()}
    model_rng = np.hypot(*((pred["model"][scored] - ev.origin[scored, :2]) / 100.0).T)
    res_te = throw_frame((pred["model"][scored] - ev.proxy[scored]) / 100.0, ev.bearing[scored])

    out: dict[str, Any] = {
        "ability": gate.ability,
        "casts_in_scope": ac.n_casts,
        "series_with_casts": len(ac.by_series),
        "evidence": {
            "method_B": {"evidenced": len(ev), "yield": _r(y_b, 4), "series": int(len(set(ev.series))),
                         "events_per_cast_median": _r(np.median(ev.n_events), 1)},
            "method_A": {"evidenced": len(ev_a), "yield": _r(_yield(ev_a, ac), 4)},
            "placebo_B_time_shift": {"evidenced": len(ev_j), "ratio_c": _r(contamination)},
            "placebo_B_random_bearing": {"evidenced": len(ev_r), "ratio": _r(rotate_ratio)},
            "contamination_label": ("clean" if contamination is not None and contamination <= 0.20 else
                                    "partly contaminated" if contamination is not None and contamination <= 0.50 else
                                    "contaminated"),
            "noise_floor_B": _noise_and_cloud(dict(enumerate(ev.events))),
            "truncation_B": f"cross-range <= distance x sin 25 deg; range 2..{gate.corridor_max_m:g} m; "
                            f"damage {gate.dt_min_s:g}..{gate.dt_max_s:g} s after the cast",
        },
        "heldout_B": {"model": scoring_by_range(err["model"], model_rng, g_s, n_boot)},
        "folds": {"n_folds": N_FOLDS, "scored_casts": int(scored.sum()),
                  "fold_assignment": "one seeded-hash series map over every series with an in-scope cast",
                  "params_at_bound_per_fold": at_bound},
    }
    comps = {}
    for name in ("aimray", "medrange", "prior"):
        d = scoring.paired_diff_bootstrap(err["model"], err[name], g_s, n_boot=n_boot)
        comps[name] = {**_summ(err[name], g_s, n_boot), "model_minus_this_m": _r(d["point"], 2),
                       "diff_ci": _ci((d["lo"], d["hi"])), "model_beats_with_ci": bool(d["hi"] < 0)}
    out["heldout_B"]["comparators"] = comps
    if len(ev_j):
        ok = ~np.isnan(pred_j[:, 0])
        e_j = _err_m(pred_j[ok], ev_j.proxy[ok])
        out["heldout_B"]["placebo_reference"] = {
            **_summ(e_j, j_groups[ok], n_boot),
            "model_real_minus_placebo": unpaired_diff_bootstrap(err["model"], g_s, e_j, j_groups[ok], n_boot)}
    try:
        out["heldout_B"]["coverage_provisional"] = coverage(res_te, model_rng, g_s, cov_per_cast[scored], n_boot)
    except np.linalg.LinAlgError:  # singular covariance in a sparse bin: reported, not hidden
        out["heldout_B"]["coverage_provisional"] = {"error": "singular covariance"}
    if len(ev_a):
        ok = ~np.isnan(pred_a[:, 0])
        out["heldout_A_truncated"] = {
            "note": "method-A evidence lies within r of the nominal-range prior by construction",
            "model": _summ(_err_m(pred_a[ok], ev_a.proxy[ok]), a_groups[ok], n_boot),
            "prior": _summ(_err_m(baselines.along_bearing_landing(ev_a.origin[ok, :2], ev_a.bearing[ok],
                                                                  nominal_range_cm(gate)), ev_a.proxy[ok]),
                           a_groups[ok], n_boot),
        }
    if sensitivities:
        out["sensitivity"] = {k: _summ(err[k], g_s, n_boot) for k in ("model_fitA", "aimray_eye100", "aimray_eye200",
                                                                       "model_g0.5", "model_g2.0") if k in err}
        out["sensitivity"]["method_A_radius"] = _radius_sensitivity(ac, dmg, fp, params_by_fold, n_boot)

    m = out["heldout_B"]["model"]["overall"]["median_m"]
    out["gate"] = {
        "verdict": gate_verdict(m, comps["aimray"]["median_m"], comps["medrange"]["median_m"], contamination),
        "rule": "median <= 6.0 m AND below aim-ray AND below median-range (point estimates, same casts) AND c <= 0.50",
    }
    full = _fit(ev, np.ones(n, dtype=bool), fp, start)
    private = {"ability": gate.ability, "params": full.params.as_dict(), "n_fit": full.n, "at_bound": full.at_bound,
               "fold_params": fold_params, "median_range_baseline_m_per_fold": [round(m, 2) for m in medrange_m]}
    return out, private


def scoring_by_range(err: np.ndarray, rng_m: np.ndarray, groups: np.ndarray, n_boot: int) -> dict[str, Any]:
    lab = scoring.range_bin_labels(rng_m)
    out = {"overall": _summ(err, groups, n_boot)}
    for b in RANGE_LABELS:
        m = lab == b
        out[b] = _summ(err[m], groups[m], n_boot) if m.any() else {"n": 0}
    return out


def _radius_sensitivity(ac: AbilityCasts, dmg: dict, fp: Footprint, params_by_fold: dict[int, ThrowParams],
                        n_boot: int) -> dict[str, Any]:
    out = {}
    for mult in RADIUS_SENSITIVITY:
        g = dataclasses.replace(ac.gate, radius_m=ac.gate.radius_m * mult)
        acm = dataclasses.replace(ac, gate=g)
        ev = attribute(acm, dmg, method="A")
        if not len(ev):
            continue
        groups = np.array([str(s) for s in ev.series], dtype=object)
        folds = folds_of(ev, fold_map(ac))
        pred = np.full((len(ev), 2), np.nan)
        for k, p in params_by_fold.items():
            te = folds == k
            if te.any():
                pred[te] = _predict(ev, te, fp, p)
        ok = ~np.isnan(pred[:, 0])
        e = _err_m(pred[ok], ev.proxy[ok])
        prior = _err_m(baselines.along_bearing_landing(ev.origin[ok, :2], ev.bearing[ok], nominal_range_cm(ac.gate)),
                       ev.proxy[ok])
        out[f"{mult:g}r"] = {"radius_m": round(g.radius_m, 2), "evidenced": len(ev),
                             "model": _summ(e, groups[ok], n_boot), "prior": _summ(prior, groups[ok], n_boot)}
    return out


def run(con, *, abilities: tuple[str, ...] = CALIBRATED, n_boot: int = N_BOOT,
        sensitivities: bool = True) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    t0 = time.perf_counter()
    fp = Footprint.from_store(con)
    acs = {name: load_casts(con, name) for name in abilities}
    dmg = load_damage(con, {i for ac in acs.values() for i in ac.by_series})
    results, private = {}, []
    for name, ac in acs.items():
        res, priv = calibrate_ability(con, fp, ac, dmg, n_boot=n_boot, sensitivities=sensitivities)
        results[name] = res
        if priv:
            private.append(priv)
    passed = [k for k, v in results.items() if v.get("gate", {}).get("verdict") == "PASS"]
    return {
        "protocol": "docs/CALIBRATION.md (Protocol, committed before the first fit)",
        "error_reference": "damage-evidenced proxy (centroid of attributed victims), not a true landing",
        "evidence_class": "gate-conditional (no ability id on damage events)",
        "footprint_cells": int(fp.keys.size),
        "abilities": results,
        "p1b_gate": {"passed": passed, "verdict": "PASS" if passed else "FAIL"},
        "fitted_parameters": "kept in the derived store only (licence 3(d)); not published",
        "seconds": round(time.perf_counter() - t0, 1),
    }, private
