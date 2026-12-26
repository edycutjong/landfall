"""Run the setups test (docs/SETUPS.md) on the derived store and build the setup tables the app reads.

    uv run python -m scripts.setups              # held-out test + sensitivity + product tables
    uv run python -m scripts.setups --abilities shock-bolt,snake-bite --no-context

Reads ``$LANDFALL_DERIVED_DIR/landfall.duckdb`` read-only. Writes:
- ``evidence/setups.json``: aggregates only (counts, rates, intervals). No coordinates, no team or player ids.
- ``$LANDFALL_DERIVED_DIR/setups.duckdb``: per-team plans with spot coordinates (derived data: outside the repo, never
  committed, never uploaded).
Prints aggregates only.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess  # noqa: S404
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

from ingest.config import ConfigError, evidence_dir, load_paths
from ingest.store import store_path
from model import scoring
from model import setups as S

VERDICT_ABILITIES = ("shock-bolt", "snake-bite")
# docs/SETUPS.md addendum B: the placeables Cloud9 named first. League card only, before the plant only, no verdict here.
PLACEABLE_ABILITIES = ("trapwire", "alarmbot", "shear", "trademark")
PLACEABLE_PHASES = ("pre",)
PHASES = ("post", "pre")
N_FOLDS = 5
N_NULL = 20
N_BOOT = 2000
MIN_TRAIN_ROUNDS = 4
MIN_TRAIN_SERIES = 2
CONTEXT_MIN_SCOPES = 30
PRODUCT_MIN_ROUNDS = 3
PARTS = ("verdict", "sensitivity", "context", "league", "product")
SEED = scoring.SEED
EVIDENCE = evidence_dir() / "setups.json"

LOAD_SQL = """
WITH pr AS (
  SELECT p.game_id, r.round_seq, min(p.t_ms) AS plant_t
  FROM plants p ASOF JOIN rounds r ON p.game_id = r.game_id AND p.t_ms >= r.t_start_ms
  GROUP BY 1, 2)
SELECT c.series_row, c.game_id, c.round_seq, c.team_id, c.side, c.ability, c.post_plant, c.ox, c.oy, c.t_ms,
       c.bear_x, c.bear_y, c.player_id, g.map, r.t_start_ms, pr.plant_t
FROM casts c JOIN games g USING (game_id)
LEFT JOIN rounds r ON r.game_id = c.game_id AND r.round_seq = c.round_seq
LEFT JOIN pr ON pr.game_id = c.game_id AND pr.round_seq = c.round_seq
WHERE c.side IN ('attacker', 'defender') AND g.map IS NOT NULL AND c.team_id IS NOT NULL AND c.round_seq IS NOT NULL
ORDER BY c.cast_id
"""


# ---------------------------------------------------------------- statistics

def series_bootstrap(cols: np.ndarray, series: np.ndarray, *, n_boot: int = N_BOOT, seed: int = SEED,
                     diffs: tuple[tuple[int, int], ...] = (), level: float = 0.95) -> dict[str, Any]:
    """Whole-series bootstrap of column means (rows = test rounds). Vectorised: each draw gives every series a
    multinomial weight (n draws with replacement over the series), the same resampling as
    ``scoring.cluster_bootstrap``. Returns point means, ``level`` intervals (95% by default), and paired mean
    differences."""
    cols = np.asarray(cols, dtype=float).reshape(len(series), -1)
    uniq, inv = np.unique(series, return_inverse=True)
    ns = len(uniq)
    sums = np.zeros((ns, cols.shape[1]))
    np.add.at(sums, inv, cols)
    cnt = np.bincount(inv, minlength=ns).astype(float)
    rng = np.random.default_rng(seed)
    w = rng.multinomial(ns, np.full(ns, 1.0 / ns), size=n_boot).astype(float)
    den = w @ cnt
    means = (w @ sums) / den[:, None]
    point = sums.sum(0) / cnt.sum()
    q = [50 * (1 - level), 50 * (1 + level)]
    out: dict[str, Any] = {"point": point.tolist(),
                           "ci": np.percentile(means, q, axis=0).T.tolist()}
    out["diff"] = []
    for a, b in diffs:
        d = means[:, a] - means[:, b]
        lo, hi = np.percentile(d, q)
        out["diff"].append({"point": float(point[a] - point[b]), "lo": float(lo), "hi": float(hi)})
    return out


def _r(x: float, nd: int = 3) -> float | None:
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


# ---------------------------------------------------------------- data

def load(con) -> dict[str, np.ndarray]:
    d = con.execute(LOAD_SQL).fetchnumpy()
    return {k: _unmask(v) for k, v in d.items()}


def _unmask(v):
    """NULL numbers -> NaN (never a sentinel such as 1e20), NULL strings -> None."""
    if not hasattr(v, "filled"):
        return v
    if v.dtype.kind in "iuf":
        return np.ma.asarray(v, dtype=float).filled(np.nan)
    if v.dtype.kind == "b":
        return v.filled(False)
    out = np.array(v.data, dtype=object)
    out[np.ma.getmaskarray(v)] = None
    return out


def fold_map(series: np.ndarray) -> dict[int, int]:
    s = sorted({int(x) for x in series})
    return dict(zip(s, scoring.fold_of([str(x) for x in s], k=N_FOLDS).tolist(), strict=True))


def scope_index(d: dict[str, np.ndarray], abilities: set[str] | None) -> dict[tuple, np.ndarray]:
    groups: dict[tuple, list[int]] = defaultdict(list)
    ab, mp, sd, pp = d["ability"], d["map"], d["side"], d["post_plant"]
    for i in range(len(ab)):
        if abilities is not None and ab[i] not in abilities:
            continue
        groups[(ab[i], "post" if pp[i] else "pre", mp[i], sd[i])].append(i)
    return {k: np.array(v, dtype=int) for k, v in groups.items()}


# ---------------------------------------------------------------- held-out test

def evaluate_scope(d, idx: np.ndarray, folds: np.ndarray, *, r_cm: float, target: float, seed: int,
                   test_folds: tuple[int, ...] | None = None) -> list[tuple]:
    """Test rows for one scope: (series, team_scope, hit_team, hit_league, hit_null or nan).

    ``test_folds`` limits which folds are tested (default: every fold in turn). A date split passes folds 0 = earlier,
    1 = later and ``test_folds=(1,)``, so learning sees only the earlier series (docs/PREPLANT.md)."""
    xy = np.column_stack((d["ox"][idx], d["oy"][idx]))
    ser = d["series_row"][idx].astype(int)
    team = d["team_id"][idx]
    rk = list(zip(ser.tolist(), d["game_id"][idx].tolist(), d["round_seq"][idx].tolist(), strict=True))
    f = folds[idx]
    rows: list[tuple] = []
    for k in (range(N_FOLDS) if test_folds is None else test_folds):
        tr, te = f != k, f == k
        if not te.any() or not tr.any():
            continue
        tri = np.flatnonzero(tr)
        centres, lab_tr = S.find_spots(xy[tri], [rk[i] for i in tri], r_cm=r_cm)
        if len(centres) == 0:
            lab_tr = np.full(len(tri), -1)
        weight = {int(s): int(c) for s, c in zip(*np.unique(lab_tr[lab_tr >= 0], return_counts=True), strict=True)}
        tei = np.flatnonzero(te)
        lab_te = S.assign_spots(xy[tei], centres, r_cm=r_cm)
        train_sets: dict[str, dict] = defaultdict(dict)
        train_series: dict[str, set] = defaultdict(set)
        for j, i in enumerate(tri):
            s = train_sets[team[i]].setdefault(rk[i], set())
            if lab_tr[j] >= 0:
                s.add(int(lab_tr[j]))
            train_series[team[i]].add(ser[i])
        evaluable = sorted(t for t in train_sets
                           if len(train_sets[t]) >= MIN_TRAIN_ROUNDS and len(train_series[t]) >= MIN_TRAIN_SERIES)
        test_sets: dict[str, dict] = defaultdict(dict)
        for j, i in enumerate(tei):
            s = test_sets[team[i]].setdefault(rk[i], set())
            if lab_te[j] >= 0:
                s.add(int(lab_te[j]))
        rng = np.random.default_rng([seed, k, len(idx)])
        plan_cache: dict[tuple[str, int], list[int]] = {}
        for t in evaluable:
            if t not in test_sets:
                continue
            plan_t = S.greedy_cover(train_sets[t], target=target, spot_weight=weight)
            kk = len(plan_t)
            league_sets = {(r, o): s for o in train_sets if o != t for r, s in train_sets[o].items()}
            plan_l = S.greedy_cover(league_sets, k_fixed=kk, spot_weight=weight, pad_from=weight) if kk else []
            others = [o for o in evaluable if o != t]
            null_plans = []
            if others and kk:
                for o in rng.choice(len(others), N_NULL, replace=True):
                    key = (others[o], kk)
                    if key not in plan_cache:
                        plan_cache[key] = S.greedy_cover(train_sets[others[o]], k_fixed=kk, spot_weight=weight,
                                                         pad_from=weight)
                    null_plans.append(set(plan_cache[key]))
            pt, pl = set(plan_t), set(plan_l)
            for r, s in test_sets[t].items():
                hn = float(np.mean([bool(s & p) for p in null_plans])) if null_plans else float("nan")
                rows.append((r[0], f"{t}|{k}", float(bool(s & pt)), float(bool(s & pl)), hn))
    return rows


def run_test(d, scopes: dict[tuple, np.ndarray], folds: np.ndarray, abilities: list[str], *, r_cm: float = S.SPOT_RADIUS_CM,
             target: float = S.COVER_TARGET, n_boot: int = N_BOOT) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for ab in abilities:
        for ph in PHASES:
            rows: list[tuple] = []
            n_scopes = 0
            for key, idx in scopes.items():
                if key[0] != ab or key[1] != ph:
                    continue
                part = evaluate_scope(d, idx, folds, r_cm=r_cm, target=target, seed=SEED)
                n_scopes += len({(key, r[1].split("|")[0]) for r in part})
                rows.extend(part)
            out.setdefault(ab, {})[ph] = summarise(rows, n_scopes, n_boot)
    return out


def summarise(rows: list[tuple], n_scopes: int, n_boot: int) -> dict[str, Any]:
    if not rows:
        return {"n_team_scopes": n_scopes, "n_test_rounds": 0, "supported": None}
    ser = np.array([r[0] for r in rows])
    m = np.array([[r[2], r[3], r[4]] for r in rows], dtype=float)
    bt = series_bootstrap(m[:, :2], ser, n_boot=n_boot, diffs=((0, 1),))
    has_null = ~np.isnan(m[:, 2])
    bn = series_bootstrap(m[has_null][:, [0, 2]], ser[has_null], n_boot=n_boot, diffs=((0, 1),)) if has_null.any() else None
    vs_league = bt["diff"][0]
    vs_null = bn["diff"][0] if bn else None
    supported = bool(vs_league["lo"] > 0 and vs_null is not None and vs_null["lo"] > 0)
    return {
        "n_team_scopes": n_scopes,
        "n_test_rounds": len(rows),
        "n_test_series": len(set(ser.tolist())),
        "n_test_rounds_with_null": int(has_null.sum()),
        "hit_team": {"rate": _r(bt["point"][0]), "ci": [_r(x) for x in bt["ci"][0]]},
        "hit_league": {"rate": _r(bt["point"][1]), "ci": [_r(x) for x in bt["ci"][1]]},
        "hit_null": ({"rate": _r(bn["point"][1]), "ci": [_r(x) for x in bn["ci"][1]]} if bn else None),
        "hit_team_on_null_rows": _r(bn["point"][0]) if bn else None,
        "team_minus_league": {k: _r(v) for k, v in vs_league.items()},
        "team_minus_null": ({k: _r(v) for k, v in vs_null.items()} if vs_null else None),
        "supported": supported,
    }


# ---------------------------------------------------------------- league card, held out (SETUPS.md addendum A)

LEAGUE_MIN_TEST_UNITS = 30


def _unit_sets(keys: list[tuple], labels: np.ndarray) -> dict[tuple, set[int]]:
    out: dict[tuple, set[int]] = {}
    for k, lab in zip(keys, labels.tolist(), strict=True):
        s = out.setdefault(k, set())
        if lab >= 0:
            s.add(int(lab))
    return out


def evaluate_league_scope(d, idx: np.ndarray, folds: np.ndarray, *, r_cm: float = S.SPOT_RADIUS_CM,
                          target: float = S.COVER_TARGET) -> tuple[list[tuple], list[tuple]]:
    """Held-out league plan for one scope. Returns (test rows (series, hit), fold rows (k, covered train units,
    train units))."""
    xy = np.column_stack((d["ox"][idx], d["oy"][idx]))
    units = list(zip(d["team_id"][idx].tolist(), d["series_row"][idx].astype(int).tolist(),
                     d["game_id"][idx].tolist(), d["round_seq"][idx].tolist(), strict=True))
    rounds = [u[1:] for u in units]
    f = folds[idx]
    rows: list[tuple] = []
    fold_rows: list[tuple] = []
    for k in range(N_FOLDS):
        tr, te = np.flatnonzero(f != k), np.flatnonzero(f == k)
        if len(te) == 0 or len(tr) == 0:
            continue
        centres, lab_tr = S.find_spots(xy[tr], [rounds[i] for i in tr], r_cm=r_cm)
        if len(centres) == 0:
            lab_tr = np.full(len(tr), -1)
        weight = {int(a): int(c) for a, c in zip(*np.unique(lab_tr[lab_tr >= 0], return_counts=True), strict=True)}
        train = _unit_sets([units[i] for i in tr], lab_tr)
        plan = set(S.greedy_cover(train, target=target, spot_weight=weight)) if weight else set()
        fold_rows.append((len(plan), S.covered(train, plan), len(train)))
        lab_te = S.assign_spots(xy[te], centres, r_cm=r_cm)
        for u, sp in _unit_sets([units[i] for i in te], lab_te).items():
            rows.append((u[1], float(bool(sp & plan))))
    return rows, fold_rows


def run_league(d, scopes: dict[tuple, np.ndarray], folds: np.ndarray, abilities: list[str], *,
               n_boot: int = N_BOOT, phases: tuple[str, ...] = PHASES) -> tuple[dict[str, Any], dict[tuple, dict[str, Any]]]:
    """Pooled and per-scope held-out league hit rates. Per-scope dicts are also used by the product tables."""
    out: dict[str, Any] = {}
    per_scope: dict[tuple, dict[str, Any]] = {}
    for ab in abilities:
        for ph in phases:
            pooled: list[tuple] = []
            tr_cov = tr_all = 0
            scope_out = []
            for key, idx in sorted(scopes.items()):
                if key[0] != ab or key[1] != ph:
                    continue
                rows, fr = evaluate_league_scope(d, idx, folds)
                if not rows:
                    continue
                pooled.extend(rows)
                tr_cov += sum(x[1] for x in fr)
                tr_all += sum(x[2] for x in fr)
                ser = np.array([r[0] for r in rows])
                hit = np.array([r[1] for r in rows])
                n_ser = len(set(ser.tolist()))
                rec: dict[str, Any] = {"map": key[2], "side": key[3], "n_test_units": len(rows), "n_test_series": n_ser,
                                       "hit": _r(float(hit.mean())),
                                       "k_median": _r(float(np.median([x[0] for x in fr])), 1),
                                       "train_cover": _r(sum(x[1] for x in fr) / sum(x[2] for x in fr))}
                if n_ser >= 5:
                    bs = series_bootstrap(hit, ser, n_boot=n_boot)
                    rec["ci"] = [_r(x) for x in bs["ci"][0]]
                else:
                    per = defaultdict(list)
                    for sv, h in rows:
                        per[sv].append(h)
                    rates = [float(np.mean(v)) for v in per.values()]
                    rec["per_series_range"] = [_r(min(rates)), _r(max(rates))]
                per_scope[key] = rec
                if len(rows) >= LEAGUE_MIN_TEST_UNITS:
                    scope_out.append(rec)
            if not pooled:
                continue
            ser = np.array([r[0] for r in pooled])
            hit = np.array([r[1] for r in pooled])
            bs = series_bootstrap(hit, ser, n_boot=n_boot)
            rates = np.array([r["hit"] for r in scope_out]) if scope_out else np.array([])
            out.setdefault(ab, {})[ph] = {
                "n_test_units": len(pooled), "n_test_series": len(set(ser.tolist())),
                "hit": {"rate": _r(bs["point"][0]), "ci": [_r(x) for x in bs["ci"][0]]},
                "train_cover": _r(tr_cov / tr_all) if tr_all else None,  # pooled: covered / all training units
                "scopes_ge30": len(scope_out),
                "scope_hit_quartiles": ([_r(float(q)) for q in np.percentile(rates, [25, 50, 75])] if len(rates) else None),
                "scope_hit_max": _r(float(rates.max())) if len(rates) else None,
                "scopes": sorted(scope_out, key=lambda r: (-r["n_test_units"], r["map"], r["side"])),
            }
    return out, per_scope


def build_league_product(d, scopes: dict[tuple, np.ndarray], held: dict[tuple, dict[str, Any]],
                         dmg_dt: dict[tuple, float]) -> tuple[list, list]:
    """League plans from all series (what the card shows) with the held-out hit rate beside each."""
    plans, plan_spots = [], []
    for key, idx in sorted(scopes.items()):
        ab, ph, mp, sd = key
        xy = np.column_stack((d["ox"][idx], d["oy"][idx]))
        units = list(zip(d["team_id"][idx].tolist(), d["series_row"][idx].astype(int).tolist(),
                         d["game_id"][idx].tolist(), d["round_seq"][idx].tolist(), strict=True))
        centres, lab = S.find_spots(xy, [u[1:] for u in units])
        if len(centres) == 0:
            continue
        counts = np.bincount(lab[lab >= 0], minlength=len(centres))
        usets = _unit_sets(units, lab)
        plan = S.greedy_cover(usets, spot_weight={i: int(c) for i, c in enumerate(counts)})
        spreads = []
        for rank, sp in enumerate(plan):
            mem = np.flatnonzero(lab == sp)
            gi = idx[mem]
            ref = d["plant_t"][gi] if ph == "post" else d["t_start_ms"][gi]
            tt = (d["t_ms"][gi] - ref) / 1000.0
            tt = tt[np.isfinite(tt) & (tt >= 0)]
            spread = S.spread_cm(xy[mem], centres[sp])
            spreads.append(spread)
            n_r = len({units[i][1:] for i in mem})
            aim = S.spot_aim_spread(np.column_stack((d["bear_x"][gi], d["bear_y"][gi])), n_r)
            dts = [dmg_dt[k] for k in zip(d["series_row"][gi].tolist(), d["game_id"][gi].tolist(),
                                           d["t_ms"][gi].tolist(), d["player_id"][gi].tolist(), strict=True)
                   if k in dmg_dt]
            plan_spots.append((ab, ph, mp, sd, rank, int(sp), float(centres[sp][0]), float(centres[sp][1]), len(mem),
                               sum(1 for s in usets.values() if sp in s), len({units[i][1] for i in mem}),
                               _r(float(np.percentile(tt, 25)), 2) if len(tt) else None,
                               _r(float(np.percentile(tt, 75)), 2) if len(tt) else None,
                               _r(spread, 1), _r(aim, 2), S.is_lineup(aim),
                               _r(float(np.median(dts)), 2) if dts else None, len(dts)))
        h = held.get(key, {})
        lad = S.ladder(len(plan), centres[plan] if plan else np.empty((0, 2)), spreads)
        ci = h.get("ci") or [None, None]
        plans.append((ab, ph, mp, sd, len(plan), S.covered(usets, plan), len(usets), len({u[1] for u in units}),
                      h.get("hit"), ci[0], ci[1], h.get("n_test_units"), h.get("n_test_series"), lad))
    return plans, plan_spots


# ---------------------------------------------------------------- product tables (all series)

def team_round_sides(con) -> dict[tuple[str, str], dict[int, str]]:
    """(team, game) -> {round: side}, from round winners (the other team gets the other side)."""
    rows = con.execute("SELECT w.game_id, w.round_seq, w.team_id, w.side, g.team1_id, g.team2_id "
                       "FROM wins w JOIN games g USING (game_id)").fetchall()
    out: dict[tuple[str, str], dict[int, str]] = defaultdict(dict)
    other = {"attacker": "defender", "defender": "attacker"}
    for g, r, t, side, t1, t2 in rows:
        if side not in other:
            continue
        out[(t, g)][int(r)] = side
        loser = t2 if t == t1 else t1 if t == t2 else None
        if loser:
            out[(loser, g)][int(r)] = other[side]
    return out


def first_damage(con, abilities: tuple[str, ...]) -> dict[tuple, float]:
    """(series, game, t_ms, player) -> seconds from the cast to its first attributed enemy damage (method B, the
    calibration's evidence; measured from the feed, not modelled). Verdict abilities only."""
    from model.evidence import GATES, load_casts, load_damage
    from scripts.day0.checks import _attribute
    out: dict[tuple, float] = {}
    names = {g.ability: n for n, g in GATES.items()}
    for ab in abilities:
        if ab not in names:
            continue
        ac = load_casts(con, names[ab])
        dmg = load_damage(con, set(ac.by_series))
        for i, cl in ac.by_series.items():
            att = _attribute(cl, dmg.get(i, {}), ac.gate, method="B")
            for ci, evs in att.items():
                c = cl[ci]
                out[(i, c.game, c.t, c.player)] = (min(e[0] for e in evs) - c.t) / 1000.0
    return out


def build_product(con, d, scopes: dict[tuple, np.ndarray], dmg_dt: dict[tuple, float]) -> tuple[list, list, list, dict]:
    sides = team_round_sides(con)
    plant_rounds = {(g, int(r)) for g, r in con.execute(
        "SELECT p.game_id, r.round_seq FROM plants p ASOF JOIN rounds r "
        "ON p.game_id = r.game_id AND p.t_ms >= r.t_start_ms").fetchall()}
    games_cast: dict[tuple[str, str], set[str]] = defaultdict(set)
    for t, ab, g in zip(d["team_id"], d["ability"], d["game_id"], strict=True):
        games_cast[(t, ab)].add(g)
    agree = disagree = 0
    spots_rows, setup_rows, spot_rows = [], [], []
    for (ab, ph, mp, sd), idx in sorted(scopes.items()):
        xy = np.column_stack((d["ox"][idx], d["oy"][idx]))
        rk = list(zip(d["series_row"][idx].tolist(), d["game_id"][idx].tolist(), d["round_seq"][idx].tolist(), strict=True))
        centres, lab = S.find_spots(xy, rk)
        counts = np.bincount(lab[lab >= 0], minlength=len(centres))
        for sid, c in enumerate(centres):
            spots_rows.append((ab, ph, mp, sd, sid, float(c[0]), float(c[1]), int(counts[sid])))
        weight = {i: int(c) for i, c in enumerate(counts)}
        team = d["team_id"][idx]
        for t in sorted(set(team.tolist())):
            sel = np.flatnonzero(team == t)
            rsets = S.round_spot_sets([rk[i] for i in sel], lab[sel])
            if len(rsets) < PRODUCT_MIN_ROUNDS:
                continue
            plan = S.greedy_cover(rsets, spot_weight=weight)
            m_cov = S.covered(rsets, plan)
            n_series = len({r[0] for r in rsets})
            per_series: dict[int, list[int]] = defaultdict(lambda: [0, 0])
            hit = S.hits(rsets, plan)
            for r, h in hit.items():
                per_series[r[0]][0] += int(h)
                per_series[r[0]][1] += 1
            shares = [a / b for a, b in per_series.values()]
            lo = hi = None
            if n_series >= 5:
                ser = np.array([r[0] for r in hit])
                bs = series_bootstrap(np.array([float(h) for h in hit.values()]), ser, n_boot=N_BOOT)
                lo, hi = bs["ci"][0]
            # eligible rounds: games where the team cast this ability, team on this side, post-plant needs a plant
            n_elig = 0
            for g in games_cast[(t, ab)]:
                for r, s in sides.get((t, g), {}).items():
                    if s == sd and (ph == "pre" or (g, r) in plant_rounds):
                        n_elig += 1
            for i in sel:
                s = sides.get((t, d["game_id"][idx][i]), {}).get(int(d["round_seq"][idx][i]))
                if s is not None:
                    agree += s == sd
                    disagree += s != sd
            spreads, aims, rows_here = [], [], []
            for rank, sp in enumerate(plan):
                mem = sel[lab[sel] == sp]
                gi = idx[mem]
                ref = d["plant_t"][gi] if ph == "post" else d["t_start_ms"][gi]
                tt = (d["t_ms"][gi] - ref) / 1000.0
                tt = tt[np.isfinite(tt) & (tt >= 0)]
                spread = S.spread_cm(xy[mem], centres[sp])
                n_rounds_sp = sum(1 for s in rsets.values() if sp in s)
                aim = S.spot_aim_spread(np.column_stack((d["bear_x"][gi], d["bear_y"][gi])), n_rounds_sp)
                dts = [dmg_dt[k] for k in zip(d["series_row"][gi].tolist(), d["game_id"][gi].tolist(),
                                               d["t_ms"][gi].tolist(), d["player_id"][gi].tolist(), strict=True)
                       if k in dmg_dt]
                spreads.append(spread)
                aims.append(aim)
                rows_here.append((ab, ph, mp, sd, t, rank, int(sp), float(centres[sp][0]), float(centres[sp][1]),
                                  len(mem), n_rounds_sp, len({rk[i][0] for i in mem}),
                                  _r(float(np.percentile(tt, 25)), 2) if len(tt) else None,
                                  _r(float(np.percentile(tt, 75)), 2) if len(tt) else None,
                                  _r(spread, 1), _r(aim, 2), S.is_lineup(aim),
                                  _r(float(np.median(dts)), 2) if dts else None, len(dts)))
            spot_rows.extend(rows_here)
            lad = S.ladder(len(plan), centres[plan] if plan else np.empty((0, 2)), spreads)
            setup_rows.append((ab, ph, mp, sd, t, len(plan), m_cov, len(rsets), n_elig, n_series,
                               _r(m_cov / len(rsets)), _r(min(shares)), _r(max(shares)), _r(lo), _r(hi), lad))
    return spots_rows, setup_rows, spot_rows, {"side_agree": agree, "side_disagree": disagree}


def write_product(path: Path, spots_rows, setup_rows, spot_rows, league_plans=(), league_spots=()) -> None:
    tmp = path.with_suffix(".tmp.duckdb")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    con.execute("CREATE TABLE spots (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, spot_id INTEGER, "
                "cx DOUBLE, cy DOUBLE, n_casts INTEGER)")
    con.execute("CREATE TABLE setups (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, team_id VARCHAR, "
                "k INTEGER, m_rounds INTEGER, n_rounds INTEGER, n_eligible INTEGER, n_series INTEGER, "
                "cover_share DOUBLE, cover_min DOUBLE, cover_max DOUBLE, cover_lo DOUBLE, cover_hi DOUBLE, ladder VARCHAR)")
    con.execute("CREATE TABLE setup_spots (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, team_id VARCHAR, "
                "rank INTEGER, spot_id INTEGER, cx DOUBLE, cy DOUBLE, n_casts INTEGER, n_rounds INTEGER, n_series INTEGER, "
                "t_q1 DOUBLE, t_q3 DOUBLE, spread_cm DOUBLE, aim_spread_deg DOUBLE, lineup BOOLEAN, dt_dmg_med DOUBLE, "
                "n_dmg INTEGER)")
    con.executemany("INSERT INTO spots VALUES (?,?,?,?,?,?,?,?)", spots_rows)
    con.executemany("INSERT INTO setups VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", setup_rows)
    con.executemany("INSERT INTO setup_spots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", spot_rows)
    con.execute("CREATE TABLE league_plans (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, k INTEGER, "
                "m_units INTEGER, n_units INTEGER, n_series INTEGER, heldout_hit DOUBLE, heldout_lo DOUBLE, "
                "heldout_hi DOUBLE, heldout_units INTEGER, heldout_series INTEGER, ladder VARCHAR)")
    con.execute("CREATE TABLE league_plan_spots (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, rank INTEGER, "
                "spot_id INTEGER, cx DOUBLE, cy DOUBLE, n_casts INTEGER, n_units INTEGER, n_series INTEGER, "
                "t_q1 DOUBLE, t_q3 DOUBLE, spread_cm DOUBLE, aim_spread_deg DOUBLE, lineup BOOLEAN, dt_dmg_med DOUBLE, "
                "n_dmg INTEGER)")
    if league_plans:
        con.executemany("INSERT INTO league_plans VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", list(league_plans))
    if league_spots:
        con.executemany("INSERT INTO league_plan_spots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", list(league_spots))
    con.close()
    tmp.replace(path)


def product_summary(setup_rows, spot_rows, abilities: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for ab in abilities:
        for ph in PHASES:
            su = [r for r in setup_rows if r[0] == ab and r[1] == ph]
            sp = [r for r in spot_rows if r[0] == ab and r[1] == ph]
            if not su:
                continue
            ks = [r[5] for r in su]
            out.setdefault(ab, {})[ph] = {
                "team_scopes": len(su),
                "team_scopes_ge5_series": sum(1 for r in su if r[9] >= 5),
                "k_counts": {str(k): ks.count(k) for k in sorted(set(ks))},
                "ladder_counts": {lv: sum(1 for r in su if r[15] == lv) for lv in ("spots", "one_area", "none")},
                "cover_share_median": _r(float(np.median([r[10] for r in su]))),
                "plan_spots": len(sp),
                "lineup_spots": sum(1 for r in sp if r[16]),
                "spots_with_aim_spread": sum(1 for r in sp if r[15] is not None),
                "aim_spread_deg_median": (_r(float(np.median([r[15] for r in sp if r[15] is not None])), 2)
                                          if any(r[15] is not None for r in sp) else None),
                "spots_with_damage_timing": sum(1 for r in sp if r[18] > 0),
            }
    return out


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--abilities", default=",".join(VERDICT_ABILITIES))
    ap.add_argument("--no-context", action="store_true", help="skip the every-ability context run")
    ap.add_argument("--no-product", action="store_true")
    ap.add_argument("--parts", default=",".join(PARTS),
                    help=f"subset of {','.join(PARTS)}; a subset is merged into the existing evidence file (each "
                         "part's run is recorded under 'runs'). product needs league.")
    ap.add_argument("--n-boot", type=int, default=N_BOOT)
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
    d = load(con)
    fmap = fold_map(d["series_row"])
    folds = np.array([fmap[int(s)] for s in d["series_row"]], dtype=int)
    verdict_ab = [x for x in a.abilities.split(",") if x]
    parts = [x for x in a.parts.split(",") if x]
    if a.no_context:
        parts = [x for x in parts if x != "context"]
    if a.no_product:
        parts = [x for x in parts if x != "product"]
    if bad := set(parts) - set(PARTS):
        print(f"unknown parts: {sorted(bad)}", file=sys.stderr)
        return 2
    if "product" in parts and "league" not in parts:
        print("product needs league in the same run (held-out rates go into the league tables)", file=sys.stderr)
        return 2
    full = set(parts) == set(PARTS)
    all_scopes = scope_index(d, None if "context" in parts or "product" in parts else set(verdict_ab))
    res: dict[str, Any] = {} if full or not EVIDENCE.exists() else json.loads(EVIDENCE.read_text())
    res.update({
        "protocol": "docs/SETUPS.md (pre-registered in commit b448aac, before any run; addendum A in 988c3b0)",
        "params": {"spot_radius_m": S.SPOT_RADIUS_CM / 100, "min_spot_casts": S.MIN_SPOT_CASTS,
                   "min_spot_rounds": S.MIN_SPOT_ROUNDS, "cover_target": S.COVER_TARGET, "k_max": S.K_MAX,
                   "folds": N_FOLDS, "null_draws": N_NULL, "n_boot": a.n_boot, "seed": SEED,
                   "min_train_rounds": MIN_TRAIN_ROUNDS, "min_train_series": MIN_TRAIN_SERIES,
                   "min_aim_rounds": S.MIN_AIM_ROUNDS, "league_min_test_units": LEAGUE_MIN_TEST_UNITS},
        "population": {"casts": int(len(d["series_row"])), "series": len(fmap),
                       "teams": len(set(d["team_id"].tolist())), "maps": len(set(d["map"].tolist()))},
    })
    runs = res.setdefault("runs", {})
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    commit = "unknown"
    git = shutil.which("git")
    if git:
        out = subprocess.run([git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True,  # noqa: S603
                             cwd=Path(__file__).resolve().parents[1], check=False)
        commit = out.stdout.strip() or "unknown"

    def done(part: str, t_part: float) -> None:
        runs[part] = {"at": stamp, "commit": commit, "runtime_s": round(time.time() - t_part),
                      "n_boot": a.n_boot, "abilities": verdict_ab}
        print(f"{part} {time.time() - t0:.0f}s", flush=True)

    if "verdict" in parts:
        tp = time.time()
        res["verdict"] = run_test(d, all_scopes, folds, verdict_ab, n_boot=a.n_boot)
        done("verdict", tp)
    if "sensitivity" in parts:
        tp = time.time()
        sens: dict[str, Any] = {}
        for label, kw in (("r_1.5m", {"r_cm": 150.0}), ("r_4m", {"r_cm": 400.0}),
                          ("cover_70", {"target": 0.70}), ("cover_90", {"target": 0.90})):
            sens[label] = run_test(d, all_scopes, folds, verdict_ab, n_boot=a.n_boot, **kw)
        res["sensitivity"] = sens
        done("sensitivity", tp)
    if "context" in parts:
        tp = time.time()
        ctx_ab = sorted({k[0] for k in all_scopes} - set(verdict_ab))
        ctx = run_test(d, all_scopes, folds, ctx_ab, n_boot=a.n_boot)
        res["context"] = {ab: v for ab, v in ctx.items()
                          if max(v[ph]["n_team_scopes"] for ph in PHASES) >= CONTEXT_MIN_SCOPES}
        rows_ph = [(ph, v) for c in res["context"].values() for ph, v in c.items()]
        big = [(ph, v) for ph, v in rows_ph if v["n_team_scopes"] >= CONTEXT_MIN_SCOPES]
        res["context_summary"] = {
            "abilities": len(res["context"]), "rows": len(rows_ph),
            "rows_supported": sum(1 for _, v in rows_ph if v.get("supported")),
            "rows_supported_pre": sum(1 for ph, v in rows_ph if v.get("supported") and ph == "pre"),
            "rows_ge30_scopes": len(big),
            "rows_ge30_supported": sum(1 for _, v in big if v.get("supported")),
            "rows_ge30_supported_pre": sum(1 for ph, v in big if v.get("supported") and ph == "pre")}
        done("context", tp)
    held: dict[tuple, dict[str, Any]] = {}
    if "league" in parts:
        tp = time.time()
        res["league"], held = run_league(d, all_scopes, folds, verdict_ab, n_boot=a.n_boot)
        placed = [x for x in PLACEABLE_ABILITIES if x not in verdict_ab]
        lg, hd = run_league(d, scope_index(d, set(placed)), folds, placed, n_boot=a.n_boot, phases=PLACEABLE_PHASES)
        res["league"].update(lg)
        held.update(hd)
        done("league", tp)
    if "product" in parts:
        tp = time.time()
        dmg_dt = first_damage(con, tuple(verdict_ab))
        prod_scopes = scope_index(d, None)
        spots_rows, setup_rows, spot_rows, chk = build_product(con, d, prod_scopes, dmg_dt)
        league_plans, league_spots = build_league_product(d, prod_scopes, held, dmg_dt)
        write_product(db.parent / "setups.duckdb", spots_rows, setup_rows, spot_rows, league_plans, league_spots)
        res["product"] = product_summary(setup_rows, spot_rows, tuple(verdict_ab))
        res["product_all"] = {"team_scopes": len(setup_rows), "plan_spots": len(spot_rows),
                              "ladder_counts": {lv: sum(1 for r in setup_rows if r[15] == lv)
                                                for lv in ("spots", "one_area", "none")},
                              "league_scopes": len(league_plans), "league_plan_spots": len(league_spots),
                              "league_lineup_spots": sum(1 for r in league_spots if r[15]),
                              "league_ladder_counts": {lv: sum(1 for r in league_plans if r[13] == lv)
                                                       for lv in ("spots", "one_area", "none")}}
        tot = chk["side_agree"] + chk["side_disagree"]
        res["checks"] = {"cast_side_matches_round_winner_side": _r(chk["side_agree"] / tot, 4) if tot else None,
                         "casts_checked": tot}
        done("product", tp)
    res["runtime_s"] = round(time.time() - t0)
    EVIDENCE.write_text(json.dumps(res, indent=1) + "\n")
    for ab, v in res.get("verdict", {}).items():
        for ph, s in v.items():
            print(ab, ph, {k: s.get(k) for k in ("n_team_scopes", "n_test_rounds", "n_test_series", "hit_team",
                                                  "hit_league", "hit_null", "team_minus_league", "team_minus_null",
                                                  "supported")})
    print(f"wrote {EVIDENCE.name}; product tables -> setups.duckdb in the derived dir; {res['runtime_s']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
