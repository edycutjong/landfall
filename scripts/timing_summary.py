"""Timing card aggregates (docs/SETUPS.md, "What the product shows"): when the abilities on the league card are used, MEASURED
from the feed, never from a model's flight time.

    uv run python -m scripts.timing_summary

- cast time after the plant (post-plant) or after round start (pre-plant): quartiles, pooled per ability and per
  (map, side) scope with >= 30 casts;
- first attributed enemy damage after the cast (method-B attribution, the calibration's evidence class:
  gate-conditional, so it describes casts whose damage could be attributed, not every cast).

Reads ``$LANDFALL_DERIVED_DIR/landfall.duckdb`` read-only; writes ``evidence/timing.json`` (aggregates only: counts and
quantiles in seconds; no coordinates, no team or player ids). Prints aggregates only.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from typing import Any

import duckdb
import numpy as np

from ingest.config import ConfigError, evidence_dir, load_paths
from ingest.store import store_path
from scripts import setups as run

EVIDENCE = evidence_dir() / "timing.json"
MIN_SCOPE_CASTS = 30


def quartiles(values: np.ndarray, series: np.ndarray) -> dict[str, Any] | None:
    """q1 / median / q3 (seconds, 2 dp) with cast and series counts; None when there is nothing to summarise."""
    v = np.asarray(values, dtype=float)
    ok = np.isfinite(v) & (v >= 0)
    if not ok.any():
        return None
    q1, med, q3 = np.percentile(v[ok], [25, 50, 75])
    return {"n_casts": int(ok.sum()), "n_series": len(set(np.asarray(series)[ok].tolist())),
            "q1_s": round(float(q1), 2), "median_s": round(float(med), 2), "q3_s": round(float(q3), 2)}


def cast_times(d: dict[str, np.ndarray], abilities: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for ab in abilities:
        for ph in run.PHASES:
            post = ph == "post"
            m = (d["ability"] == ab) & (d["post_plant"].astype(bool) == post)
            ref = d["plant_t"] if post else d["t_start_ms"]
            tt = (d["t_ms"] - ref) / 1000.0
            pooled = quartiles(tt[m], d["series_row"][m])
            if pooled is None:
                continue
            scopes = []
            groups: dict[tuple, list[int]] = defaultdict(list)
            for i in np.flatnonzero(m):
                groups[(d["map"][i], d["side"][i])].append(i)
            for (mp, sd), ix in sorted(groups.items()):
                q = quartiles(tt[ix], d["series_row"][ix])
                if q and q["n_casts"] >= MIN_SCOPE_CASTS:
                    scopes.append({"map": mp, "side": sd, **q})
            out.setdefault(ab, {})[ph] = {"reference": "plant" if post else "round start", **pooled,
                                          "scopes": scopes}
    return out


def main(argv: list[str] | None = None) -> int:
    try:
        paths = load_paths()
    except ConfigError as e:
        print(f"config: {e}", file=sys.stderr)
        return 2
    db = store_path(paths)
    if not db.exists():
        print(f"no derived store at {db.parent}/ (run `make store` first)", file=sys.stderr)
        return 2
    con = duckdb.connect(str(db), read_only=True)
    d = run.load(con)
    abilities = run.VERDICT_ABILITIES   # damage timing: only these have an attribution gate
    res: dict[str, Any] = {"protocol": "docs/SETUPS.md (timing card: measured, not modelled)",
                           "cast_time": cast_times(d, abilities + run.PLACEABLE_ABILITIES)}
    dmg = run.first_damage(con, abilities)
    ab_of = {}
    for i in range(len(d["ability"])):
        ab_of[(int(d["series_row"][i]), d["game_id"][i], int(d["t_ms"][i]), d["player_id"][i])] = d["ability"][i]
    first: dict[str, dict[str, list]] = {ab: {"dt": [], "ser": []} for ab in abilities}
    for k, dt in dmg.items():
        ab = ab_of.get((int(k[0]), k[1], int(k[2]), k[3]))
        if ab in first:
            first[ab]["dt"].append(dt)
            first[ab]["ser"].append(k[0])
    res["first_damage_after_cast"] = {
        ab: {"evidence_class": "gate-conditional (method-B attribution)",
             **(quartiles(np.array(v["dt"]), np.array(v["ser"])) or {"n_casts": 0})}
        for ab, v in first.items()}
    EVIDENCE.write_text(json.dumps(res, indent=1) + "\n")
    for ab, v in res["cast_time"].items():
        for ph, s in v.items():
            print(ab, ph, {k: s[k] for k in ("reference", "n_casts", "n_series", "q1_s", "median_s", "q3_s")})
    print("first damage", {ab: {k: v.get(k) for k in ("n_casts", "median_s")}
                           for ab, v in res["first_damage_after_cast"].items()})
    print(f"wrote {EVIDENCE.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
