"""POST-HOC attempt v2 (docs/CALIBRATION.md): isotonic pitch -> range curve, scored like the pre-registered model.

Never gates the project; writes ``evidence/calibration_v2_posthoc.json`` (aggregates only, no fitted curve).

    uv run python -m scripts.calibrate_v2_posthoc
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

from ingest.config import ConfigError, load_paths
from ingest.store import store_path
from model import baselines, scoring
from model.calibrate import (
    ERROR_BAR_M,
    EYE_HEIGHT_CM,
    N_BOOT,
    N_FOLDS,
    _plane,
    _summ,
    fold_map,
    folds_of,
    scoring_by_range,
    unpaired_diff_bootstrap,
)
from model.evidence import CALIBRATED, attribute, load_casts, load_damage
from model.footprint import Footprint
from model.rangecurve import RangeCurve

OUT = Path(__file__).resolve().parent.parent / "evidence" / "calibration_v2_posthoc.json"


def score(con, name: str, dmg: dict, fp: Footprint, n_boot: int = N_BOOT) -> dict:
    ac = load_casts(con, name)
    ev = attribute(ac, dmg, method="B")
    ev_j = attribute(ac, dmg, method="B", placebo="jitter")
    j_groups = np.array([str(s) for s in ev_j.series], dtype=object)
    fmap = fold_map(ac)
    j_folds = folds_of(ev_j, fmap)
    pj = np.full((len(ev_j), 2), np.nan)
    groups = np.array([str(s) for s in ev.series], dtype=object)
    folds = folds_of(ev, fmap)
    v2, mr = np.full((len(ev), 2), np.nan), np.full((len(ev), 2), np.nan)
    plane = _plane(fp, ev, np.ones(len(ev), dtype=bool))
    aim = baselines.aimray_landing(ev.origin, ev.view, plane, ac.gate.corridor_max_m * 100.0, EYE_HEIGHT_CM)
    aim2 = baselines.aimray_landing(ev.origin, ev.view, plane, ac.gate.corridor_max_m * 100.0, 200.0)  # sensitivity ray
    for k in range(N_FOLDS):
        tr, te = folds != k, folds == k
        rc = RangeCurve().fit(ev.view[tr], ev.origin[tr, :2], ev.proxy[tr])
        v2[te] = rc.landing(ev.origin[te, :2], ev.bearing[te], ev.view[te])
        jt = j_folds == k
        if jt.any():
            pj[jt] = rc.landing(ev_j.origin[jt, :2], ev_j.bearing[jt], ev_j.view[jt])
        mr[te] = baselines.along_bearing_landing(ev.origin[te, :2], ev.bearing[te],
                                                 baselines.median_range_fit(ev.origin[tr, :2], ev.proxy[tr]))
    e_v2, e_mr, e_aim = scoring.errors_m(v2, ev.proxy), scoring.errors_m(mr, ev.proxy), scoring.errors_m(aim, ev.proxy)
    e_pj = scoring.errors_m(pj, ev_j.proxy)
    d_aim = scoring.paired_diff_bootstrap(e_v2, e_aim, groups, n_boot=n_boot)
    e_aim2 = scoring.errors_m(aim2, ev.proxy)
    d_aim2 = scoring.paired_diff_bootstrap(e_v2, e_aim2, groups, n_boot=n_boot)
    rng_m = np.hypot(*((v2 - ev.origin[:, :2]) / 100.0).T)
    d = scoring.paired_diff_bootstrap(e_v2, e_mr, groups, n_boot=n_boot)
    m = float(np.median(e_v2))
    return {
        "ability": ac.gate.ability,
        "evidenced_B": len(ev),
        "v2_range_curve": scoring_by_range(e_v2, rng_m, groups, n_boot),
        "median_range_baseline": _summ(e_mr, groups, n_boot),
        "aimray_baseline": _summ(e_aim, groups, n_boot),
        "v2_minus_aimray_m": round(d_aim["point"], 2), "v2_minus_aimray_ci": [round(d_aim["lo"], 2), round(d_aim["hi"], 2)],
        "aimray_eye200_sensitivity": _summ(e_aim2, groups, n_boot),
        "v2_minus_aimray_eye200_m": round(d_aim2["point"], 2),
        "v2_minus_aimray_eye200_ci": [round(d_aim2["lo"], 2), round(d_aim2["hi"], 2)],
        "v2_placebo_reference": _summ(e_pj, j_groups, n_boot),
        "v2_real_minus_placebo": unpaired_diff_bootstrap(e_v2, groups, e_pj, j_groups, n_boot),
        "v2_minus_median_range_m": round(d["point"], 2), "diff_ci": [round(d["lo"], 2), round(d["hi"], 2)],
        "posthoc_bar": "would pass (post hoc)" if m <= ERROR_BAR_M and m < float(np.median(e_aim)) and m < float(np.median(e_mr))
        else "would not pass (post hoc)",
    }


def main() -> int:
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    import duckdb

    con = duckdb.connect(str(store_path(paths)), read_only=True)
    acs = {n: load_casts(con, n) for n in CALIBRATED}
    dmg = load_damage(con, {i for ac in acs.values() for i in ac.by_series})
    fp = Footprint.from_store(con)
    res = {"label": "POST HOC: written after the pre-registered gate failed; never changes the P1b verdict",
           "abilities": {n: score(con, n, dmg, fp) for n in CALIBRATED}, "ran_at": time.strftime("%Y-%m-%d %H:%M")}
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
