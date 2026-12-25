"""Self-scout: is one team (Cloud9 GC) more readable from its OWN past spots than from the league's spots?

The setups test (docs/SETUPS.md) asks this for every team at once with 5 series folds. A self-scout asks it for one
team, which has far fewer series, so each of its series is held out in turn (leave-one-series-out):

1. spots are found on every cast in the scope EXCEPT the held-out series (all teams, same ``find_spots`` rule);
2. the team's plan is the greedy cover of its own remaining rounds (needs >= ``MIN_TRAIN_ROUNDS`` rounds over
   >= ``MIN_TRAIN_SERIES`` series, as in the setups test);
3. the league plan is the greedy cover of every OTHER team's remaining rounds, forced to the same K;
4. each of the team's rounds in the held-out series is a hit for a plan if a cast of that round sits in one of its
   spots (``assign_spots``, the same 2.5 m disc).

Nothing here reads files: the caller passes arrays. Output is counts and rates only.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import Any

import numpy as np

from model import setups as S

MIN_TRAIN_ROUNDS = 4    # same as scripts/setups.py
MIN_TRAIN_SERIES = 2
MIN_SERIES_FOR_INTERVAL = 5   # same rule as the product tables: no interval from fewer than 5 series
N_BOOT = 2000
SEED = 20261226


def _sets(keys: Sequence[Hashable], labels: np.ndarray) -> dict[Hashable, set[int]]:
    out: dict[Hashable, set[int]] = {}
    for k, lab in zip(keys, labels.tolist(), strict=True):
        s = out.setdefault(k, set())
        if lab >= 0:
            s.add(int(lab))
    return out


def leave_one_series_out(xy: np.ndarray, team: Sequence[Hashable], series: Sequence[int], game: Sequence[Hashable],
                         rnd: Sequence[int], target: set[Hashable], *, r_cm: float = S.SPOT_RADIUS_CM,
                         n_boot: int = N_BOOT, seed: int = SEED) -> dict[str, Any]:
    """Score ``target`` team ids' rounds in each of their series with plans built without that series."""
    xy = np.asarray(xy, dtype=float)
    team = np.asarray(team, dtype=object)
    ser = np.asarray(series, dtype=int)
    keys = list(zip(ser.tolist(), list(game), [int(r) for r in rnd], strict=True))
    is_t = np.array([t in target for t in team.tolist()], dtype=bool)
    rows: list[tuple[int, bool, bool, int]] = []   # (series, hit_team, hit_league, K)
    skipped = 0
    for s in sorted(set(ser[is_t].tolist())):
        tr = ser != s
        te = is_t & (ser == s)
        tri = np.flatnonzero(tr)
        if len(tri) == 0:
            skipped += 1
            continue
        centres, lab_tr = S.find_spots(xy[tri], [keys[i] for i in tri], r_cm=r_cm)
        if len(centres) == 0:
            lab_tr = np.full(len(tri), -1)
        weight = {int(k): int(c) for k, c in zip(*np.unique(lab_tr[lab_tr >= 0], return_counts=True), strict=True)}
        own = is_t[tri]
        own_sets = _sets([keys[i] for i in tri[own]], lab_tr[own])
        own_series = {keys[i][0] for i in tri[own]}
        if len(own_sets) < MIN_TRAIN_ROUNDS or len(own_series) < MIN_TRAIN_SERIES:
            skipped += 1
            continue
        plan_t = S.greedy_cover(own_sets, spot_weight=weight)
        k = len(plan_t)
        league_sets = _sets([(team[i], *keys[i]) for i in tri[~own]], lab_tr[~own])
        plan_l = S.greedy_cover(league_sets, k_fixed=k, spot_weight=weight, pad_from=weight) if k else []
        tei = np.flatnonzero(te)
        lab_te = S.assign_spots(xy[tei], centres, r_cm=r_cm) if len(centres) else np.full(len(tei), -1)
        for rs in _sets([keys[i] for i in tei], lab_te).values():
            rows.append((int(s), bool(rs & set(plan_t)), bool(rs & set(plan_l)), k))
    return summarise(rows, skipped, n_boot=n_boot, seed=seed)


def summarise(rows: list[tuple[int, bool, bool, int]], skipped: int, *, n_boot: int = N_BOOT,
              seed: int = SEED) -> dict[str, Any]:
    n = len(rows)
    out: dict[str, Any] = {"method": "leave-one-series-out", "n_rounds": n, "n_series": len({r[0] for r in rows}),
                           "series_skipped": skipped, "m_team": sum(r[1] for r in rows),
                           "m_league": sum(r[2] for r in rows),
                           # discordant rounds: caught by one plan only (equal m_team/m_league can hide swaps)
                           "only_team": sum(1 for r in rows if r[1] and not r[2]),
                           "only_league": sum(1 for r in rows if r[2] and not r[1]),
                           "team": None, "league": None, "diff": None}
    if n == 0:
        return out
    ser = np.array([r[0] for r in rows])
    m = np.array([[r[1], r[2]] for r in rows], dtype=float)
    out["team"] = {"rate": float(m[:, 0].mean()), "lo": None, "hi": None}
    out["league"] = {"rate": float(m[:, 1].mean()), "lo": None, "hi": None}
    out["diff"] = {"point": float(m[:, 0].mean() - m[:, 1].mean()), "lo": None, "hi": None}
    if out["n_series"] >= MIN_SERIES_FOR_INTERVAL:
        uniq = np.unique(ser)
        idx = {s: np.flatnonzero(ser == s) for s in uniq}
        rng = np.random.default_rng(seed)
        draws = np.empty((n_boot, 3))
        for b in range(n_boot):
            pick = np.concatenate([idx[s] for s in rng.choice(uniq, len(uniq), replace=True)])
            t, lg = m[pick, 0].mean(), m[pick, 1].mean()
            draws[b] = (t, lg, t - lg)
        lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
        out["team"].update(lo=float(lo[0]), hi=float(hi[0]))
        out["league"].update(lo=float(lo[1]), hi=float(hi[1]))
        out["diff"].update(lo=float(lo[2]), hi=float(hi[2]))
    return out
