"""Run the pre-plant setup-utility stability check (docs/PREPLANT.md) on the derived store.

    uv run python -m scripts.preplant            # date-ordered test + 50% cut sensitivity + timing

Reads ``$LANDFALL_DERIVED_DIR/landfall.duckdb`` read-only and the starter's ``val/series.csv`` (dates only). Writes
``evidence/preplant.json``: aggregates only (counts, rates, intervals, the cut date). No coordinates, no team or player
ids. Prints aggregates only.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess  # noqa: S404
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

from ingest.config import ConfigError, evidence_dir, load_paths
from ingest.store import store_path
from model import setups as S
from scripts import setups as T
from scripts.day0.probes import read_series_index

# docs/PREPLANT.md "Abilities": the persistent-device rule applied to the 79 context abilities by name.
SCOPE_ABILITIES = ("alarmbot", "arc-rose", "cyber-cage", "nanoswarm", "poison-cloud", "razorvine", "rendezvous",
                   "shear", "sonic-sensor", "spycam", "toxic-screen", "trademark", "trapwire", "turret")
PHASE = "pre"
CUT_Q = 0.70
SENSITIVITY_CUT_Q = 0.50
BONF_LEVEL = 1 - 0.05 / len(SCOPE_ABILITIES)
SERVE_MIN_TEST_ROUNDS = 100
SERVE_MIN_TEST_SERIES = 20
EVIDENCE = evidence_dir() / "preplant.json"


def parse_date(raw: str) -> datetime:
    s = (raw or "").strip()
    if not s:
        raise ValueError("empty scheduled_start")
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def date_split(series_dates: dict[int, datetime], q: float) -> tuple[datetime, dict[int, int]]:
    """Cut = the date of the series at quantile ``q`` by count (sorted by date, then row). Series dated at or before
    the cut -> 0 (train, earlier); after it -> 1 (test, later)."""
    if not series_dates:
        raise ValueError("no series")
    order = sorted(series_dates, key=lambda s: (series_dates[s], s))
    pos = max(0, int(np.ceil(q * len(order))) - 1)
    cut = series_dates[order[pos]]
    return cut, {s: (0 if series_dates[s] <= cut else 1) for s in series_dates}


def evaluate(d: dict[str, np.ndarray], scopes: dict[tuple, np.ndarray],
             folds: np.ndarray) -> tuple[dict[str, list[tuple]], dict[str, int]]:
    """Test rows and evaluated team scopes per ability (docs/SETUPS.md rules, learning on fold 0 = earlier series,
    testing on fold 1). Casts with fold -1 (undated series) are dropped, never used to learn."""
    rows: dict[str, list[tuple]] = {ab: [] for ab in SCOPE_ABILITIES}
    scopes_n: dict[str, int] = dict.fromkeys(SCOPE_ABILITIES, 0)
    for key, idx in sorted(scopes.items()):
        idx = idx[folds[idx] >= 0]
        if not len(idx):
            continue
        part = T.evaluate_scope(d, idx, folds, r_cm=S.SPOT_RADIUS_CM, target=S.COVER_TARGET, seed=T.SEED,
                                test_folds=(1,))
        rows[key[0]].extend((*r[:1], f"{key}|{r[1]}", *r[2:]) for r in part)
        scopes_n[key[0]] += len({r[1] for r in part})
    return {ab: rows[ab] for ab in SCOPE_ABILITIES}, scopes_n


def bonferroni(rows: list[tuple], n_boot: int, seed: int = T.SEED) -> dict[str, Any] | None:
    if not rows:
        return None
    ser = np.array([r[0] for r in rows])
    m = np.array([[r[2], r[3], r[4]] for r in rows], dtype=float)
    bt = T.series_bootstrap(m[:, :2], ser, n_boot=n_boot, seed=seed, diffs=((0, 1),), level=BONF_LEVEL)
    has = ~np.isnan(m[:, 2])
    bn = (T.series_bootstrap(m[has][:, [0, 2]], ser[has], n_boot=n_boot, seed=seed, diffs=((0, 1),), level=BONF_LEVEL)
          if has.any() else None)
    vl, vn = bt["diff"][0], (bn["diff"][0] if bn else None)
    return {"level": round(BONF_LEVEL, 5),
            "team_minus_league": {k: T._r(v) for k, v in vl.items()},
            "team_minus_null": ({k: T._r(v) for k, v in vn.items()} if vn else None),
            "both_above_zero": bool(vl["lo"] > 0 and vn is not None and vn["lo"] > 0)}


def run_split(d, scopes, series_dates: dict[int, datetime], q: float, n_boot: int, *, per_ability: bool) -> dict[str, Any]:
    cut, fold_of = date_split(series_dates, q)
    folds = np.array([fold_of.get(int(s), -1) for s in d["series_row"]], dtype=int)
    by_ab, scopes_n = evaluate(d, scopes, folds)
    pooled = [r for ab in SCOPE_ABILITIES for r in by_ab[ab]]
    primary = T.summarise(pooled, sum(scopes_n.values()), n_boot)
    out: dict[str, Any] = {
        "cut_quantile": q, "cut_date": cut.date().isoformat(),
        "train_series": sum(1 for v in fold_of.values() if v == 0),
        "test_series": sum(1 for v in fold_of.values() if v == 1),
        "primary": primary, "holds": bool(primary.get("supported")),
    }
    if per_ability:
        pa: dict[str, Any] = {}
        for ab in SCOPE_ABILITIES:
            s95 = T.summarise(by_ab[ab], scopes_n[ab], n_boot)
            bf = bonferroni(by_ab[ab], n_boot)
            enough = (s95.get("n_test_rounds", 0) >= SERVE_MIN_TEST_ROUNDS
                      and s95.get("n_test_series", 0) >= SERVE_MIN_TEST_SERIES)
            pa[ab] = {**s95, "bonferroni": bf, "enough_evidence": enough,
                      "passes": bool(out["holds"] and enough and bf and bf["both_above_zero"])}
        out["per_ability"] = pa
    return out


POSTHOC_BOOT = 100_000
POSTHOC_SEEDS = (T.SEED, 1, 2)


def posthoc(d, scopes, series_dates: dict[int, datetime], served: list[str], n_boot: int) -> dict[str, Any]:
    """Checks asked for AFTER the result (QA round 1, docs/PREPLANT.md 'Post-hoc checks'). They never change the
    verdict or what ships: (1) the served abilities' corrected interval with 100,000 draws and three seeds (Monte Carlo
    noise of a 0.18th percentile at 2,000 draws); (2) the served abilities on their own at the 50% cut."""
    out: dict[str, Any] = {"boot_draws": POSTHOC_BOOT, "seeds": list(POSTHOC_SEEDS), "abilities": {}}
    _, f70 = date_split(series_dates, CUT_Q)
    by70, _ = evaluate(d, scopes, np.array([f70.get(int(s), -1) for s in d["series_row"]], dtype=int))
    cut50, f50 = date_split(series_dates, SENSITIVITY_CUT_Q)
    by50, n50 = evaluate(d, scopes, np.array([f50.get(int(s), -1) for s in d["series_row"]], dtype=int))
    for ab in served:
        draws = [bonferroni(by70[ab], POSTHOC_BOOT, seed=sd) for sd in POSTHOC_SEEDS]
        s50 = T.summarise(by50[ab], n50[ab], n_boot)
        b50 = bonferroni(by50[ab], n_boot)
        out["abilities"][ab] = {
            "cut70_corrected_100k": [{"seed": sd, "team_minus_league": b["team_minus_league"],
                                      "team_minus_null": b["team_minus_null"], "both_above_zero": b["both_above_zero"]}
                                     for sd, b in zip(POSTHOC_SEEDS, draws, strict=True)],
            "cut50": {"cut_date": cut50.date().isoformat(), **{k: s50.get(k) for k in (
                "n_team_scopes", "n_test_rounds", "n_test_series", "hit_team", "hit_league", "team_minus_league",
                "team_minus_null", "supported")}, "corrected": b50},
        }
    return out


def timing(d: dict[str, np.ndarray], scopes: dict[tuple, np.ndarray]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for ab in SCOPE_ABILITIES:
        idx = np.concatenate([v for k, v in scopes.items() if k[0] == ab] or [np.array([], dtype=int)])
        dt = (d["t_ms"][idx].astype(float) - d["t_start_ms"][idx].astype(float)) / 1000.0
        dt = dt[np.isfinite(dt)]
        out[ab] = {"casts": int(len(idx)), "with_round_start": int(len(dt)),
                   "s_after_round_start_q1_med_q3": ([round(float(x), 1) for x in np.percentile(dt, [25, 50, 75])]
                                                     if len(dt) else None)}
    return out


def context_gaps() -> dict[str, Any]:
    p = evidence_dir() / "setups.json"
    if not p.exists():
        return {}
    ctx = json.loads(p.read_text()).get("context", {})
    out = {}
    for ab in SCOPE_ABILITIES:
        row = ctx.get(ab, {}).get(PHASE)
        if row and row.get("team_minus_league"):
            out[ab] = {"team_minus_league": row["team_minus_league"], "supported": row.get("supported"),
                       "n_test_rounds": row.get("n_test_rounds")}
    return out


def _commit() -> str:
    git = shutil.which("git")
    if not git:
        return "unknown"
    try:
        r = subprocess.run([git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True,  # noqa: S603
                           cwd=Path(__file__).resolve().parents[1])
        return r.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n-boot", type=int, default=T.N_BOOT)
    ap.add_argument("--posthoc-only", action="store_true",
                    help="add the post-hoc checks to the existing evidence/preplant.json; the pre-registered blocks stay as run")
    a = ap.parse_args(argv)
    try:
        paths = load_paths()
    except ConfigError as e:
        print(f"config: {e}", file=sys.stderr)
        return 2
    db = store_path(paths)
    if not db.exists():
        print(f"no derived store at {db.parent}/ (run `make store` first)", file=sys.stderr)
        return 2
    t0 = time.time()
    con = duckdb.connect(str(db), read_only=True)
    d = T.load(con)
    keep = np.isin(d["ability"], SCOPE_ABILITIES) & ~d["post_plant"].astype(bool)
    d = {k: v[keep] for k, v in d.items()}
    scopes = {k: v for k, v in T.scope_index(d, set(SCOPE_ABILITIES)).items() if k[1] == PHASE}
    index = read_series_index(paths)
    in_scope = {int(s) for s in d["series_row"]}
    series_dates: dict[int, datetime] = {}
    undated = 0
    for s in in_scope:
        try:
            series_dates[s] = parse_date(index[s].get("scheduled_start", ""))
        except (ValueError, IndexError):
            undated += 1
    if a.posthoc_only:
        res = json.loads(EVIDENCE.read_text())
        t1 = time.time()
        res["posthoc"] = {"commit": _commit(), "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                          "note": "asked for after the result; never changes the verdict or what ships",
                          **posthoc(d, scopes, series_dates, res.get("served", []), a.n_boot)}
        res["posthoc"]["runtime_s"] = round(time.time() - t1, 1)
        EVIDENCE.write_text(json.dumps(res, indent=1) + "\n")
        for ab, v in res["posthoc"]["abilities"].items():
            print(ab, [(x["seed"], x["team_minus_league"]) for x in v["cut70_corrected_100k"]],
                  "cut50", v["cut50"]["team_minus_league"], v["cut50"]["n_test_rounds"], v["cut50"]["supported"])
        return 0
    res: dict[str, Any] = {
        "protocol": "docs/PREPLANT.md (committed in 3731e1b before any code or run)",
        "commit": _commit(), "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "abilities": list(SCOPE_ABILITIES), "phase": PHASE,
        "params": {"spot_radius_m": S.SPOT_RADIUS_CM / 100, "min_spot_casts": S.MIN_SPOT_CASTS,
                   "min_spot_rounds": S.MIN_SPOT_ROUNDS, "cover_target": S.COVER_TARGET, "k_max": S.K_MAX,
                   "min_train_rounds": T.MIN_TRAIN_ROUNDS, "min_train_series": T.MIN_TRAIN_SERIES,
                   "null_draws": T.N_NULL, "n_boot": a.n_boot, "seed": T.SEED, "bonferroni_level": round(BONF_LEVEL, 5),
                   "serve_min_test_rounds": SERVE_MIN_TEST_ROUNDS, "serve_min_test_series": SERVE_MIN_TEST_SERIES},
        "population": {"casts": int(keep.sum()), "series": len(in_scope), "undated_series": undated,
                       "scopes": len(scopes), "teams": len(set(d["team_id"].tolist()))},
    }
    res["main"] = run_split(d, scopes, series_dates, CUT_Q, a.n_boot, per_ability=True)
    res["sensitivity_cut50"] = run_split(d, scopes, series_dates, SENSITIVITY_CUT_Q, a.n_boot, per_ability=False)
    res["timing"] = timing(d, scopes)
    res["context_gaps_random_folds"] = context_gaps()
    res["served"] = [ab for ab, v in res["main"].get("per_ability", {}).items() if v["passes"]]
    res["runtime_s"] = round(time.time() - t0, 1)
    EVIDENCE.write_text(json.dumps(res, indent=1) + "\n")
    m = res["main"]
    p = m["primary"]
    print(f"cut {m['cut_date']} train {m['train_series']} / test {m['test_series']} series; "
          f"test rounds {p.get('n_test_rounds')} ({p.get('n_test_series')} series, {p.get('n_team_scopes')} team scopes)")
    if p.get("n_test_rounds"):
        print(f"primary: team {p['hit_team']['rate']} league {p['hit_league']['rate']} "
              f"team-league {p['team_minus_league']} team-null {p['team_minus_null']} -> holds={m['holds']}")
    print(f"served: {res['served']}; wrote {EVIDENCE.name}; {res['runtime_s']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
