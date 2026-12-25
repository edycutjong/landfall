"""Day-0 checks 1b, 2b (+ placebos), 2c, 3, 3b, 3c and 5 on the per-series extracts (docs/DAY0.md).

Every constant below was fixed in docs/DAY0.md and committed BEFORE the first attribution or clustering run
(git history shows the order). Every function returns aggregates only: counts, shares, distances in metres,
anonymised labels ("opponent A"), validated game terms (ability ids, map names, sides).

    uv run python -m scripts.day0.checks            # extracts every series once (cached outside the repo)
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

import numpy as np

from ingest.config import ConfigError, Paths, load_paths
from scripts.day0.extract import Extract, load_or_extract
from scripts.day0.probes import read_series_index, term

# ---------------------------------------------------------------- pre-registered constants (docs/DAY0.md)
CM_PER_M = 100.0


@dataclass(frozen=True)
class Gate:
    ability: str          # GRID ability id
    range_m: float        # nominal throw range: predicted landing = origin + range * horizontal aim bearing
    radius_m: float       # victim must be within this distance of the predicted landing
    dt_min_s: float       # damage at least this long after the cast (minimum flight)
    dt_max_s: float       # ... and at most this long (maximum flight + effect duration)
    first_max_s: float    # flight-time consistency: a cast's FIRST attributed damage must come within this many s
    corridor_max_m: float  # sensitivity method B: victim 2 m .. corridor_max_m from origin, within 25 deg of bearing
    placebo: tuple[str, ...]  # non-damaging abilities run through the identical gate


GATES: dict[str, Gate] = {
    "viper_snake_bite": Gate("snake-bite", 15.0, 3.5, 0.4, 8.0, 4.0, 35.0, ("poison-cloud",)),
    "brimstone_incendiary": Gate("incendiary", 15.0, 3.5, 0.4, 9.0, 4.0, 35.0, ("sky-smoke",)),
    "kayo_frag": Gate("frag-ment", 10.0, 2.5, 0.4, 4.0, 3.0, 25.0, ("flash-drive",)),
    "raze_paint_shells": Gate("paint-shells", 10.0, 2.5, 0.5, 4.5, 3.5, 25.0,
                              ("poison-cloud", "sky-smoke", "flash-drive", "recon-bolt")),
    "sova_shock_bolt": Gate("shock-bolt", 20.0, 4.5, 0.2, 3.0, 3.0, 45.0, ("recon-bolt",)),
}
# radius / range ~= 0.22 for every candidate, so a random bearing at the same range hits the disc only
# asin(r / R) / pi ~= 7-8% of the time by geometry alone (the rotate placebo's floor), well under the 20% bar
CORRIDOR_MIN_M = 2.0
CORRIDOR_HALF_ANGLE_DEG = 25.0
EVIDENCED_PASS_N = 100          # 2b: >= 100 damage-evidenced casts for >= 1 candidate
PLACEBO_MAX_RATIO = 0.20        # 2b-placebo: each placebo yield <= 20% of the real yield (yield = evidenced share)
JITTER_S = (3.0, 8.0)           # 2b-placebo (ii): cast time shifted by +-U(3, 8) s
NOISE_FLOOR_MAX_M = 3.0         # 2c
BIMODAL_BIC_MARGIN = 10.0       # 2c: bimodal iff BIC(2) < BIC(1) - 10 AND means >= 3 m apart AND minor weight >= 0.2
BIMODAL_MIN_SEP_M = 3.0
BIMODAL_MIN_WEIGHT = 0.20
CLUSTER_MIN_CASTS = 30          # 3
HDBSCAN_MIN_CLUSTER = 5
CLUSTER_MIN_ROUNDS = 5          # 3 (day 0); the product floor is 3
PRODUCT_MIN_ROUNDS = 3
ROUND_MATCH_PASS_SHARE = 0.95   # 1b
EVIDENCE_FLOOR = 5              # ui.md default evidence floor (n >= 5)
DEMO_MAX_SERIES = 12            # seed-data.md default
INGEST_PASS_S = 300.0           # 5
SEED = 20261225


# ---------------------------------------------------------------- loading
def series_rows(paths: Paths) -> list[tuple[int, dict[str, str]]]:
    return [(i, r) for i, r in enumerate(read_series_index(paths)) if (r.get("ability_supplement") or "").strip()]


def _extract_job(args: tuple[Paths, int, dict[str, str]]) -> tuple[int, Extract]:
    paths, i, row = args
    return i, load_or_extract(paths, i, row)


def extract_all(paths: Paths, rows: list[tuple[int, dict[str, str]]], workers: int = 8) -> dict[int, Extract]:
    out: dict[int, Extract] = {}
    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k, (i, ex) in enumerate(pool.map(_extract_job, [(paths, i, r) for i, r in rows], chunksize=4), 1):
            out[i] = ex
            if k % 100 == 0:
                print(f"[day0] extract {k}/{len(rows)} in {time.perf_counter() - t0:.0f}s", file=sys.stderr)
    return out


def load_games(paths: Paths) -> dict[str, dict[str, str]]:
    games: dict[str, dict[str, str]] = {}
    with (paths.meta_dir / "games.csv").open(encoding="utf-8", newline="") as fh:
        for g in csv.DictReader(fh):
            if g.get("title") == "val":
                games.setdefault(g["game_id"], g)  # one row per feed session; the first is enough for map/teams
                if g.get("session_valid") == "False":
                    games[g["game_id"]]["session_valid"] = "False"
    return games


def cloud9_gc_ids(paths: Paths) -> set[str]:
    with (paths.meta_dir / "teams.csv").open(encoding="utf-8", newline="") as fh:
        return {t["team_id"] for t in csv.DictReader(fh) if t.get("title") == "val" and (
            t.get("name") == "Cloud9 GC" or "Cloud9 GC" in (t.get("other_names") or "").split("; "))}


# ---------------------------------------------------------------- shared per-series views
@dataclass
class Cast:
    series: int
    game: str
    t: int
    player: str
    ability: str
    ox: float
    oy: float
    bx: float     # unit horizontal aim bearing
    by: float
    side: str
    team: str
    round_seq: Any
    post_plant: bool
    gid: str = ""  # supplement grid_event_id (added in P1b to join the cast's velocity; unused by the day-0 checks)


def round_of(rounds_by_game: dict[str, list[tuple[int, Any]]], game: str, t: int) -> Any:
    rs = rounds_by_game.get(game)
    if not rs:
        return None
    k = bisect.bisect_right([r[0] for r in rs], t) - 1
    return rs[k][1] if k >= 0 else None


def voided(ex: Extract):
    """Predicate: does (game, t) fall inside a rolled-back round's window (reversed start .. reversal)?"""
    by: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for g, a, b in getattr(ex, "void", []):
        by[g].append((a, b))
    return lambda g, t: any(a <= t <= b for a, b in by.get(g, ()))


def casts_in_scope(i: int, ex: Extract, games: dict[str, dict[str, str]], abilities: set[str]) -> list[Cast]:
    """5 Hz series, session-valid games, quality ok + full state, the given abilities, horizontal aim defined,
    outside rolled-back rounds."""
    if ex.rate != "5hz":
        return []
    in_void = voided(ex)
    rounds_by_game: dict[str, list[tuple[int, Any]]] = defaultdict(list)
    for g, seq, t, _seg in ex.rounds:
        rounds_by_game[g].append((t, seq))
    for v in rounds_by_game.values():
        v.sort(key=lambda r: r[0])
    plant_t: dict[tuple[str, Any], int] = {}
    for g, t, _x, _y in ex.plants:
        if in_void(g, t):
            continue
        seq = round_of(rounds_by_game, g, t)
        plant_t.setdefault((g, seq), t)
    out = []
    for (g, t, p, a, ok, _ig, ox, oy, _oz, dx, dy, _dz, gid) in ex.casts:
        if a not in abilities or not ok or games.get(g, {}).get("session_valid") != "True" or in_void(g, t):
            continue
        h = math.hypot(dx, dy)
        if h < 1e-6:
            continue
        side, team = ex.cast_side.get(gid, ("None", "None"))
        seq = round_of(rounds_by_game, g, t)
        pt = plant_t.get((g, seq))
        out.append(Cast(i, g, t, p, a, ox, oy, dx / h, dy / h, side, team, seq, pt is not None and t >= pt, gid))
    return out


def damage_by_actor(ex: Extract, stats: Counter | None = None) -> dict[tuple[str, str], tuple[list[int], list]]:
    """Damage the actor dealt to an ENEMY with a known victim x,y, outside rolled-back rounds. Self damage (actor ==
    target) and same-side damage are dropped and counted in ``stats`` (added after QA review, 2026-12-25)."""
    by: dict[tuple[str, str], list[tuple[int, float, float]]] = defaultdict(list)
    in_void = voided(ex)
    stats = stats if stats is not None else Counter()
    for g, t, a, tg, _ax, _ay, tx, ty, *sides in ex.damage:
        a_side, t_side = (sides + ["None", "None"])[:2]
        if tx is None or ty is None:
            stats["no_victim_xy"] += 1
        elif a == tg:
            stats["self"] += 1
        elif a_side == t_side and a_side not in ("None", ""):
            stats["same_side"] += 1
        elif in_void(g, t):
            stats["rolled_back_round"] += 1
        else:
            stats["kept"] += 1
            by[(g, a)].append((t, tx, ty))
    out = {}
    for k, v in by.items():
        v.sort()
        out[k] = ([e[0] for e in v], [(e[1], e[2]) for e in v])
    return out


# ---------------------------------------------------------------- check 1b
def check_round_integrity(exs: dict[int, Extract], games: dict[str, dict[str, str]]) -> dict[str, Any]:
    wins_by_game: dict[str, list[tuple[Any, str]]] = defaultdict(list)
    rounds_by_game: dict[str, list[Any]] = defaultdict(list)
    rev_r = rev_w = 0
    round_starts = round_starts_known = 0
    for ex in exs.values():
        round_starts += len(ex.rounds)
        round_starts_known += sum(r[0] in games for r in ex.rounds)
        rev_r += ex.reversed_rounds
        rev_w += ex.reversed_wins
        for g, seq, team, _side in ex.wins:
            wins_by_game[g].append((seq, team))
        for g, seq, _t, _s in ex.rounds:
            rounds_by_game[g].append(seq)
    valid_all = {gid for gid, g in games.items() if g.get("session_valid") == "True"}
    valid = {gid: g for gid, g in games.items() if g.get("session_valid") == "True" and gid in wins_by_game}
    match = dup_conflict = dup_start = 0
    for gid, g in valid.items():
        seqs: dict[Any, set[str]] = defaultdict(set)
        for seq, team in wins_by_game[gid]:
            seqs[seq].add(team)
        dup_conflict += any(len(v) > 1 for v in seqs.values())
        starts = Counter(rounds_by_game[gid])
        dup_start += any(c > 1 for c in starts.values())
        try:
            expected = int(g["team1_score"]) + int(g["team2_score"])
        except (KeyError, ValueError):
            continue
        match += len(seqs) == expected and not any(len(v) > 1 for v in seqs.values())
    share = match / len(valid) if valid else 0.0
    return {
        "valid_games_with_feed": len(valid),
        "valid_games_without_round_wins_in_feed": len(valid_all - set(valid)),
        "round_starts": round_starts,
        "round_starts_joining_games_csv_share": round(round_starts_known / round_starts, 4) if round_starts else None,
        "games_matching_scores": match,
        "share_matching": round(share, 4),
        "games_with_conflicting_round_winner": dup_conflict,
        "games_with_duplicate_round_start": dup_start,
        "reversed_round_starts_removed": rev_r,
        "reversed_round_wins_removed": rev_w,
        "verdict": "PASS" if share >= ROUND_MATCH_PASS_SHARE else "FAIL",
        "rule": f"PASS if >= {ROUND_MATCH_PASS_SHARE:.0%} of session-valid games have one winner per round number "
                f"and as many distinct won rounds as team1_score + team2_score in meta/games.csv",
    }


# ---------------------------------------------------------------- check 2b / placebo / 2c
def _attribute(cast_list: list[Cast], dmg: dict, gate: Gate, *, method: str = "A", jitter: dict | None = None,
               rotate: dict | None = None) -> dict[int, list[tuple[int, float, float]]]:
    """Return {cast index: [(t, x, y) victim damage events]} for casts with >= 1 attributed damage event.

    A damage event that passes the gate for several casts goes to the latest cast before it (same player)."""
    claims: dict[tuple[str, str, int], tuple[int, int]] = {}   # (game, actor, damage idx) -> (cast t, cast idx)
    for ci, c in enumerate(cast_list):
        times, pos = dmg.get((c.game, c.player), ([], []))
        if not times:
            continue
        t = c.t + (jitter[ci] if jitter else 0)
        bx, by = (rotate[ci] if rotate else (c.bx, c.by))
        lo = bisect.bisect_left(times, t + int(gate.dt_min_s * 1000))
        hi = bisect.bisect_right(times, t + int(gate.dt_max_s * 1000))
        px, py = c.ox + gate.range_m * CM_PER_M * bx, c.oy + gate.range_m * CM_PER_M * by
        for k in range(lo, hi):
            vx, vy = pos[k]
            if method == "A":
                ok = math.hypot(vx - px, vy - py) <= gate.radius_m * CM_PER_M
            else:
                rx, ry = vx - c.ox, vy - c.oy
                d = math.hypot(rx, ry)
                ok = (CORRIDOR_MIN_M * CM_PER_M <= d <= gate.corridor_max_m * CM_PER_M
                      and (rx * bx + ry * by) / d >= math.cos(math.radians(CORRIDOR_HALF_ANGLE_DEG)))
            if ok:
                key = (c.game, c.player, k)
                if key not in claims or claims[key][0] < t:
                    claims[key] = (t, ci)
    out: dict[int, list[tuple[int, float, float]]] = defaultdict(list)
    cast_t: dict[int, int] = {}
    for (g, a, k), (t, ci) in claims.items():
        times, pos = dmg[(g, a)]
        out[ci].append((times[k], pos[k][0], pos[k][1]))
        cast_t[ci] = t
    first_max = int(gate.first_max_s * 1000)
    return {ci: evs for ci, evs in out.items() if min(e[0] for e in evs) - cast_t[ci] <= first_max}


def _noise_and_cloud(att: dict[int, list[tuple[int, float, float]]]) -> dict[str, Any]:
    halves, radii, offsets = [], [], []
    multi_victim_casts = 0
    for evs in att.values():
        if len(evs) < 2:
            continue
        evs = sorted(evs)
        xs = np.array([[e[1], e[2]] for e in evs]) / CM_PER_M
        a, b = xs[0::2].mean(axis=0), xs[1::2].mean(axis=0)
        halves.append(float(np.hypot(*(a - b))))
        c = xs.mean(axis=0)
        d = np.hypot(*(xs - c).T)
        radii.append(float(np.median(d)))
        offsets.extend((xs - c).tolist())
        multi_victim_casts += len({(round(e[1]), round(e[2])) for e in evs}) > 1
    res: dict[str, Any] = {"casts_with_2plus_events": len(halves)}
    if not halves:
        res.update({"noise_floor_m": None, "cloud_radius_m": None, "bimodal": None})
        return res
    res["noise_floor_m"] = round(statistics.median(halves), 2)
    res["cloud_radius_m"] = round(statistics.median(radii), 2)
    res["casts_with_distinct_victim_spots"] = multi_victim_casts
    res.update(_bimodality(np.array(offsets)))
    return res


def _bimodality(x: np.ndarray) -> dict[str, Any]:
    from sklearn.mixture import GaussianMixture

    if len(x) < 20:
        return {"bimodal": None, "bimodality_n": len(x)}
    rng = np.random.default_rng(SEED)
    if len(x) > 20000:
        x = x[rng.choice(len(x), 20000, replace=False)]
    g1 = GaussianMixture(1, random_state=0).fit(x)
    g2 = GaussianMixture(2, random_state=0, n_init=3).fit(x)
    sep = float(np.hypot(*(g2.means_[0] - g2.means_[1])))
    minor = float(g2.weights_.min())
    dbic = float(g1.bic(x) - g2.bic(x))
    bimodal = dbic > BIMODAL_BIC_MARGIN and sep >= BIMODAL_MIN_SEP_M and minor >= BIMODAL_MIN_WEIGHT
    return {"bimodal": bimodal, "bic_gain_2v1": round(dbic, 1), "gmm_sep_m": round(sep, 2),
            "gmm_minor_weight": round(minor, 3), "bimodality_n": len(x)}


def check_attribution(exs: dict[int, Extract], games: dict[str, dict[str, str]]) -> dict[str, Any]:
    rng = random.Random(SEED)  # noqa: S311 - seeded placebo draws, not crypto
    per: dict[str, Any] = {}
    needed = {g.ability for g in GATES.values()} | {p for g in GATES.values() for p in g.placebo}
    casts_by_series: dict[int, list[Cast]] = {}
    dmg_by_series: dict[int, dict] = {}
    dstats: Counter = Counter()
    for i, ex in exs.items():
        cl = casts_in_scope(i, ex, games, needed)
        if cl:
            casts_by_series[i] = cl
            dmg_by_series[i] = damage_by_actor(ex, dstats)
    for name, gate in GATES.items():
        totals = Counter()
        att_all: dict[tuple[int, int], list] = {}
        for i, cl in casts_by_series.items():
            mine = [c for c in cl if c.ability == gate.ability]
            plac = [c for c in cl if c.ability in gate.placebo]
            dmg = dmg_by_series[i]
            totals["casts"] += len(mine)
            totals["placebo_casts"] += len(plac)
            a = _attribute(mine, dmg, gate, method="A")
            totals["evidenced_A"] += len(a)
            for ci, evs in a.items():
                att_all[(i, ci)] = evs
            totals["evidenced_B"] += len(_attribute(mine, dmg, gate, method="B"))
            totals["placebo_ability"] += len(_attribute(plac, dmg, gate, method="A"))
            jit = {ci: int(rng.choice((-1, 1)) * rng.uniform(*JITTER_S) * 1000) for ci in range(len(mine))}
            totals["placebo_jitter"] += len(_attribute(mine, dmg, gate, method="A", jitter=jit))
            rot = {}
            for ci in range(len(mine)):
                th = rng.uniform(0, 2 * math.pi)
                rot[ci] = (math.cos(th), math.sin(th))
            totals["placebo_rotate"] += len(_attribute(mine, dmg, gate, method="A", rotate=rot))
        n = totals["casts"]
        y_real = totals["evidenced_A"] / n if n else 0.0
        ratios = {
            "ability": (totals["placebo_ability"] / totals["placebo_casts"] / y_real)
            if totals["placebo_casts"] and y_real else None,
            "jitter": (totals["placebo_jitter"] / n / y_real) if y_real else None,
            "rotate": (totals["placebo_rotate"] / n / y_real) if y_real else None,
        }
        placebo_pass = all(r is not None and r <= PLACEBO_MAX_RATIO for r in ratios.values())
        nc = _noise_and_cloud(dict(enumerate(att_all.values())))
        qualifies_2b = totals["evidenced_A"] >= EVIDENCED_PASS_N
        qualifies_2c = (nc.get("noise_floor_m") is not None and nc["noise_floor_m"] <= NOISE_FLOOR_MAX_M
                        and nc.get("bimodal") is False)
        per[name] = {
            "ability_id": gate.ability,
            "casts_in_scope": n,
            "evidenced_casts_A": totals["evidenced_A"],
            "evidence_yield_A": round(y_real, 4),
            "evidenced_casts_B_corridor": totals["evidenced_B"],
            "placebo_casts": totals["placebo_casts"],
            "placebo_ratio": {k: (round(v, 3) if v is not None else None) for k, v in ratios.items()},
            "pass_2b": qualifies_2b,
            "pass_placebo": placebo_pass,
            **{f"2c_{k}": v for k, v in nc.items()},
            "pass_2c": qualifies_2c,
            "qualifies": qualifies_2b and placebo_pass and qualifies_2c,
        }
    any_2b = any(v["pass_2b"] for v in per.values())
    any_q = any(v["qualifies"] for v in per.values())
    return {
        "candidates": per,
        "damage_events_in_scope_series": dict(dstats),
        "verdict_2b": "PASS" if any_2b else "FAIL",
        "verdict_2b_placebo": "PASS" if any(v["pass_2b"] and v["pass_placebo"] for v in per.values()) else "FAIL",
        "verdict_2c": "PASS" if any_q else "FAIL",
        "qualifying_candidates": [k for k, v in per.items() if v["qualifies"]],
        "verdict": "PASS" if any_q else "FAIL",
        "rule": "check 2 PASS iff >= 1 candidate has >= 100 gate-evidenced casts (method A), every placebo ratio "
                "<= 0.20, a split-half noise floor <= 3 m and a victim cloud that is not bimodal",
    }


# ---------------------------------------------------------------- check 3
def _hdbscan_labels(xy: np.ndarray) -> np.ndarray:
    from sklearn.cluster import HDBSCAN

    return HDBSCAN(min_cluster_size=HDBSCAN_MIN_CLUSTER, min_samples=HDBSCAN_MIN_CLUSTER, copy=True).fit(xy).labels_


def _clusters_with_rounds(cl: list[Cast], xy: np.ndarray, min_rounds: int) -> int:
    labels = _hdbscan_labels(xy)
    rounds: dict[int, set] = defaultdict(set)
    for c, lab in zip(cl, labels, strict=True):
        if lab >= 0:
            rounds[int(lab)].add((c.series, c.game, c.round_seq))
    return sum(len(v) >= min_rounds for v in rounds.values())


def _null_xy(xy: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return np.column_stack([rng.permutation(xy[:, 0]), rng.permutation(xy[:, 1])])


def check_clusters(exs: dict[int, Extract], games: dict[str, dict[str, str]]) -> dict[str, Any]:
    rng = np.random.default_rng(SEED)
    abilities = {g.ability for g in GATES.values()}
    by_map: dict[tuple[str, str], list[Cast]] = defaultdict(list)
    by_team: dict[tuple[str, str, str], list[Cast]] = defaultdict(list)
    for i, ex in exs.items():
        for c in casts_in_scope(i, ex, games, abilities):
            m = term(games.get(c.game, {}).get("map") or "<none>")
            by_map[(c.ability, m)].append(c)
            by_team[(c.ability, m, c.team)].append(c)
    table: dict[str, dict[str, Any]] = defaultdict(dict)
    for (ab, m), cl in sorted(by_map.items()):
        if len(cl) < CLUSTER_MIN_CASTS:
            continue
        xy = np.array([[c.ox, c.oy] for c in cl]) / CM_PER_M
        k = _clusters_with_rounds(cl, xy, CLUSTER_MIN_ROUNDS)
        k_null = _clusters_with_rounds(cl, _null_xy(xy, rng), CLUSTER_MIN_ROUNDS)
        table[ab][m] = {"casts": len(cl), "clusters_5r": k, "null_clusters_5r": k_null, "pass": k >= 2}
    maps_passing = {ab: sorted(m for m, v in t.items() if v["pass"]) for ab, t in table.items()}
    # product-scope context: one team x map x ability (what a coach scouts), not the verdict
    team_groups = team_pass = team_null_pass = 0
    for (_ab, _m, _team), cl in by_team.items():
        if len(cl) < CLUSTER_MIN_CASTS:
            continue
        team_groups += 1
        xy = np.array([[c.ox, c.oy] for c in cl]) / CM_PER_M
        team_pass += _clusters_with_rounds(cl, xy, CLUSTER_MIN_ROUNDS) >= 2
        team_null_pass += _clusters_with_rounds(cl, _null_xy(xy, rng), CLUSTER_MIN_ROUNDS) >= 2
    ok = [ab for ab, ms in maps_passing.items() if len(ms) >= 2]
    pairs = [(v["clusters_5r"], v["null_clusters_5r"]) for t in table.values() for v in t.values()]
    return {
        "per_ability_map": table,
        "real_vs_null_summary": {"ability_map_pairs": len(pairs), "real_at_least_2x_null": sum(a >= 2 * b for a, b in pairs),
                                 "real_above_null": sum(a > b for a, b in pairs),
                                 "real_under_1_5x_null": sum(a < 1.5 * b for a, b in pairs)},
        "abilities_passing_on_2plus_maps": ok,
        "team_scope_context": {"team_map_ability_groups_ge30": team_groups, "with_2plus_clusters": team_pass,
                               "null_with_2plus_clusters": team_null_pass},
        "verdict": "PASS" if ok else "FAIL",
        "rule": "PASS if for >= 2 maps one candidate has >= 30 casts in scope and HDBSCAN(min_cluster_size=5, "
                "min_samples=5) on cast origins finds >= 2 clusters of >= 5 distinct rounds; null = x and y "
                "permuted independently",
    }


# ---------------------------------------------------------------- 3b / 3c / 5
def _event_of(rows: list[tuple[int, dict[str, str]]]) -> dict[int, dict[str, str]]:
    return dict(rows)


def check_self_scout(exs: dict[int, Extract], games: dict[str, dict[str, str]], c9: set[str],
                     rows: dict[int, dict[str, str]]) -> dict[str, Any]:
    series_games: dict[str, list[dict[str, str]]] = defaultdict(list)
    for g in games.values():
        series_games[g["series_id"]].append(g)
    n_series = n_series_5hz_valid = n_games = 0
    for i, row in rows.items():
        gs = series_games.get(row.get("series_id", ""), [])
        if not any(c9 & {g["team1_id"], g["team2_id"]} for g in gs):
            continue
        n_series += 1
        ex = exs.get(i)
        valid = [g for g in gs if g.get("session_valid") == "True"]
        if ex and ex.rate == "5hz" and valid:
            n_series_5hz_valid += 1
            n_games += len(valid)
    return {"cloud9_gc_team_ids_found": len(c9), "series_with_supplement": n_series,
            "series_5hz_session_valid": n_series_5hz_valid, "games_5hz_session_valid": n_games,
            "verdict": "PASS" if n_series_5hz_valid >= 1 else "FAIL",
            "rule": ">= 1 Cloud9 GC team id has series with a supplement (5 Hz, session-valid counted)"}


def demo_subset(exs: dict[int, Extract], games: dict[str, dict[str, str]], c9: set[str],
                rows: dict[int, dict[str, str]], max_series: int = DEMO_MAX_SERIES,
                include_c9: bool = False, calib_gates: list[Gate] | None = None,
                prefetch: Callable[[list[int]], None] | None = None) -> dict[str, Any]:
    """seed-data.md rule; returns the chosen row numbers (never printed) plus anonymised aggregates.

    ``include_c9`` is the P1a re-scope (docs/DAY0.md, after 3c failed on V3): every qualifying Cloud9 GC series
    enters the subset first (most recent first), then the opponent-depth rule fills the rest of the cap.
    ``calib_gates`` adds seed-data.md's other target: >= 100 damage-evidenced casts for >= 1 of these abilities,
    raising the cap within the ingest budget (applied in the re-scope after QA review, 2026-12-25).
    ``prefetch`` (``make demo``) is called with each batch of metadata-qualifying candidates before their extracts
    are read, so a lazy ``exs`` can extract them in parallel; the rule and its result are unchanged."""
    sg: dict[str, list[dict[str, str]]] = defaultdict(list)
    for g in games.values():
        sg[g["series_id"]].append(g)

    def meta_ok(i: int) -> bool:
        row = rows[i]
        gs = sg.get(row.get("series_id", ""), [])
        return bool(gs) and all(g.get("session_valid") == "True" for g in gs) and "Game Changers" in row.get("event", "")

    def qualifies(i: int) -> bool:
        # metadata first, the extract (sample rate) last: with a lazy ``exs`` only plausible series get extracted
        return meta_ok(i) and exs.get(i) is not None and exs[i].rate == "5hz"

    def teams(i: int) -> set[str]:
        return {t for g in sg.get(rows[i].get("series_id", ""), []) for t in (g["team1_id"], g["team2_id"])}

    if prefetch:
        prefetch([i for i in rows if c9 & teams(i) and meta_ok(i)])
    c9_series = [i for i in rows if c9 & teams(i) and qualifies(i)]
    opp_n: Counter[str] = Counter()
    opp_last: dict[str, str] = {}
    for i in c9_series:
        for t in teams(i) - c9:
            opp_n[t] += 1
            opp_last[t] = max(opp_last.get(t, ""), rows[i].get("scheduled_start", ""))
    ranked = sorted(opp_n, key=lambda t: (-opp_n[t], _neg(opp_last[t])))
    chosen: list[int] = (sorted(c9_series, key=lambda i: rows[i].get("scheduled_start", ""), reverse=True)[:max_series]
                         if include_c9 else [])
    opponents: list[str] = []
    abilities = {g.ability for g in GATES.values()}
    for opp in ranked:
        if prefetch:
            prefetch([i for i in rows if opp in teams(i) and i not in chosen and meta_ok(i)])
        add = [i for i in rows if opp in teams(i) and i not in chosen and qualifies(i)]
        add.sort(key=lambda i: rows[i].get("scheduled_start", ""), reverse=True)
        room = max_series - len(chosen)
        if room <= 0:
            break
        chosen += add[:room]
        opponents.append(opp)
        if _demo_targets_met(chosen, exs, games, abilities, opp) and _evidence_met(chosen, exs, games, calib_gates):
            break
    return {"rows": chosen, "opponents": opponents, "c9_qualifying_series": len(c9_series)}


def _evidence_met(chosen: list[int], exs: dict[int, Extract], games: dict[str, dict[str, str]],
                  calib_gates: list[Gate] | None) -> bool:
    if not calib_gates:
        return True
    for gate in calib_gates:
        n = sum(len(_attribute(casts_in_scope(i, exs[i], games, {gate.ability}), damage_by_actor(exs[i]), gate))
                for i in chosen)
        if n >= EVIDENCED_PASS_N:
            return True
    return False


def _fresh_job(args: tuple[Paths, int, dict[str, str]]) -> tuple[int, Extract]:
    from scripts.day0.extract import extract_series

    paths, i, row = args
    return i, extract_series(paths, row, label=f"demo #{i}")


def _neg(s: str) -> str:
    return "".join(chr(0x10FFFF - ord(ch)) for ch in s)  # sort recent first inside an ascending sort


def _demo_targets_met(chosen: list[int], exs: dict[int, Extract], games: dict[str, dict[str, str]],
                      abilities: set[str], opp: str) -> bool:
    per_map: Counter[str] = Counter()
    post_rounds: dict[tuple, set] = defaultdict(set)
    for i in chosen:
        for c in casts_in_scope(i, exs[i], games, abilities):
            per_map[games[c.game]["map"]] += 1
            if c.team == opp and c.post_plant:
                post_rounds[(games[c.game]["map"], c.ability)].add((i, c.game, c.round_seq))
    return (sum(v >= CLUSTER_MIN_CASTS for v in per_map.values()) >= 2
            and any(len(v) >= EVIDENCE_FLOOR for v in post_rounds.values()))


def check_demo(paths: Paths, exs: dict[int, Extract], games: dict[str, dict[str, str]], c9: set[str],
               rows: dict[int, dict[str, str]], *, max_series: int = DEMO_MAX_SERIES,
               include_c9: bool = False, calib_gates: list[Gate] | None = None, workers: int = 1) -> dict[str, Any]:
    pick = demo_subset(exs, games, c9, rows, max_series=max_series, include_c9=include_c9, calib_gates=calib_gates)
    chosen = pick["rows"]
    # check 5: fresh ingest of exactly this subset (decompress + parse + filter), no cache
    t0 = time.perf_counter()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            fresh = dict(pool.map(_fresh_job, [(paths, i, rows[i]) for i in chosen]))
    else:
        fresh = dict(_fresh_job((paths, i, rows[i])) for i in chosen)
    ingest_s = time.perf_counter() - t0
    sub = {i: fresh[i] for i in chosen}
    abilities = {g.ability for g in GATES.values()}
    labels = {opp: f"opponent {chr(65 + k)}" for k, opp in enumerate(pick["opponents"])}
    rows_out: dict[str, dict[str, Any]] = {}
    evidenced = Counter()
    for name, gate in GATES.items():
        for i, ex in sub.items():
            cl = [c for c in casts_in_scope(i, ex, games, {gate.ability})]
            evidenced[name] += len(_attribute(cl, damage_by_actor(ex), gate, method="A"))
    groups: dict[tuple, list[Cast]] = defaultdict(list)
    for i, ex in sub.items():
        for c in casts_in_scope(i, ex, games, abilities):
            who = labels.get(c.team) or ("Cloud9 GC" if c.team in c9 else None)
            if who is None:
                continue
            m = term(games[c.game]["map"])
            groups[(who, m, term(c.side), "post-plant" if c.post_plant else "pre-plant", term(c.ability))].append(c)
    v1 = v3 = False
    for key, cl in sorted(groups.items()):
        rounds = {(c.series, c.game, c.round_seq) for c in cl}
        spots = None
        if len(cl) >= HDBSCAN_MIN_CLUSTER:
            xy = np.array([[c.ox, c.oy] for c in cl]) / CM_PER_M
            spots = _clusters_with_rounds(cl, xy, PRODUCT_MIN_ROUNDS)
        series = len({c.series for c in cl})
        rows_out[" | ".join(key)] = {"series": series, "rounds": len(rounds), "casts": len(cl),
                                     "origin_spots_3r": spots}
        if key[0].startswith("opponent") and key[3] == "post-plant" and spots and len(rounds) >= EVIDENCE_FLOOR:
            v1 = True
        if key[0] == "Cloud9 GC" and spots and len(rounds) >= EVIDENCE_FLOOR:
            v3 = True
    return {
        "subset_series": len(chosen),
        "opponents_taken": len(pick["opponents"]),
        "cloud9_gc_qualifying_series": pick["c9_qualifying_series"],
        "maps_ge30_casts": sum(1 for m, n in Counter(term(games[c.game]["map"]) for i, ex in sub.items()
                                                       for c in casts_in_scope(i, ex, games, abilities)).items()
                               if n >= CLUSTER_MIN_CASTS),
        "evidenced_casts_A_by_candidate": dict(evidenced),
        "groups": rows_out,
        "footprint": _footprint(sub, games),
        "v1_candidate_exists": v1,
        "v3_candidate_exists": v3,
        "verdict": "PASS" if v1 and v3 else "FAIL",
        "ingest_seconds": round(ingest_s, 1),
        "ingest_workers": workers,
        "verdict_5": "PASS" if ingest_s <= INGEST_PASS_S else "FAIL",
        "rule": "3c PASS if the seed-data.md subset rule yields an opponent post-plant group (V1) and a Cloud9 GC "
                "group (V3) with >= 1 origin spot of >= 3 rounds and n >= 5 rounds; 5 PASS if the fresh ingest "
                "(decompress + parse + filter) of the subset takes <= 300 s",
    }


def _footprint(sub: dict[int, Extract], games: dict[str, dict[str, str]]) -> dict[str, Any]:
    cells: dict[str, set[tuple[int, int]]] = defaultdict(set)
    plants = plants_xy = 0
    for ex in sub.values():
        for g, _t, _a, _tg, ax, ay, tx, ty, *_sides in ex.damage:
            m = term(games.get(g, {}).get("map") or "<none>")
            for x, y in ((ax, ay), (tx, ty)):
                if x is not None and y is not None:
                    cells[m].add((int(x // CM_PER_M), int(y // CM_PER_M)))
        for c in ex.casts:
            if c[6] is not None and c[7] is not None:
                m = term(games.get(c[0], {}).get("map") or "<none>")
                cells[m].add((int(c[6] // CM_PER_M), int(c[7] // CM_PER_M)))
        for _g, _t, x, _y in ex.plants:
            plants += 1
            plants_xy += x is not None
    out = {}
    for m, cs in cells.items():
        xs, ys = [c[0] for c in cs], [c[1] for c in cs]
        holes = 0
        for x in range(min(xs), max(xs) + 1):
            for y in range(min(ys), max(ys) + 1):
                if (x, y) not in cs and all(n in cs for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
                    holes += 1
        out[m] = {"cells_1m_observed": len(cs), "hole_fraction": round(holes / (holes + len(cs)), 3)}
    return {"per_map": out, "plants": plants, "plant_xy_share": round(plants_xy / plants, 4) if plants else None,
            "plant_xy_field": "player-completed-plantBomb actor.state.game.position",
            "positions_used": "damage actor/victim positions + cast origins (no full position stream at day 0)"}


# ---------------------------------------------------------------- main
CHECKS = ("1b", "2", "3", "3b", "3c")
RESCOPE_MAX_SERIES = 96  # P1a re-scope: cap raised within the 300 s ingest bar (parallel ingest), seed-data.md step 2


def main(argv: list[str] | None = None) -> int:
    from scripts.day0.run import id_like_paths

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--checks", default=",".join(CHECKS))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    rows = series_rows(paths)
    t0 = time.perf_counter()
    exs = extract_all(paths, rows, workers=args.workers)
    games = load_games(paths)
    c9 = cloud9_gc_ids(paths)
    rmap = _event_of(rows)
    results: dict[str, Any] = {"ran_at": time.strftime("%Y-%m-%d %H:%M"), "series_extracted": len(exs),
                               "extract_seconds": round(time.perf_counter() - t0, 1)}
    out = paths.derived_dir / "day0" / f"checks-{time.strftime('%Y%m%d-%H%M%S')}.json"
    fns = {
        "1b": lambda: check_round_integrity(exs, games),
        "2": lambda: check_attribution(exs, games),
        "3": lambda: check_clusters(exs, games),
        "3b": lambda: check_self_scout(exs, games, c9, rmap),
        "3c": lambda: check_demo(paths, exs, games, c9, rmap),
        "3c-rescope": lambda: check_demo(
            paths, exs, games, c9, rmap, max_series=RESCOPE_MAX_SERIES, include_c9=True, workers=args.workers,
            calib_gates=[GATES[k] for k in results.get("2", {}).get("qualifying_candidates", [])] or None),
    }
    failed = False
    for name in [c.strip() for c in args.checks.split(",") if c.strip()]:
        t1 = time.perf_counter()
        try:
            res: Any = fns[name]()
        except Exception as exc:  # noqa: BLE001 - class only; messages may carry data
            res = {"error": type(exc).__name__}
            failed = True
        blocked = id_like_paths(res)
        if blocked:
            res = {"error": "output validator blocked id-like strings", "at": sorted(set(blocked))[:20]}
            failed = True
        res["seconds"] = round(time.perf_counter() - t1, 1)
        results[name] = res
        out.write_text(json.dumps(results, indent=2, sort_keys=True))
        print(f"[day0] {name}: {res.get('verdict', 'error' if 'error' in res else 'done')} in {res['seconds']}s",
              file=sys.stderr)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
