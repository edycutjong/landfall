"""Origin spots, greedy round cover and the held-out setups test (docs/SETUPS.md).

Pure functions over arrays: no database, no printing. Coordinates are in cm (the GRID unit); callers keep every
coordinate inside the derived store and publish aggregates only.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Hashable, Iterable, Mapping, Sequence

import numpy as np
from scipy.spatial import cKDTree

SPOT_RADIUS_CM = 250.0      # pre-registered r = 2.5 m
MIN_SPOT_CASTS = 5
MIN_SPOT_ROUNDS = 3
COVER_TARGET = 0.80
K_MAX = 3
LINEUP_AIM_DEG = 5.0        # spec: "lineup" only when a spot's aim spread is <= 5 degrees
MIN_AIM_ROUNDS = 3          # SETUPS.md addendum A: aim spread only from casts in >= 3 distinct rounds
SEPARATION_FACTOR = 2.0     # spec: spots separated by more than 2x their own spread


def find_spots(xy: np.ndarray, rounds: Sequence[Hashable], *, r_cm: float = SPOT_RADIUS_CM,
               min_casts: int = MIN_SPOT_CASTS, min_rounds: int = MIN_SPOT_ROUNDS) -> tuple[np.ndarray, np.ndarray]:
    """Greedy disc spots, team-blind.

    Repeatedly take the cast whose disc of radius ``r_cm`` holds the most unassigned casts; if that disc holds at least
    ``min_casts`` casts from at least ``min_rounds`` distinct rounds it becomes a spot (centre = that cast's origin) and
    its casts are removed; a disc with enough casts but too few rounds is skipped as a seed (its casts stay available
    to later discs). Stops when the best remaining disc holds fewer than ``min_casts`` casts.

    Returns ``(centres (k, 2), labels (n,))``; label -1 = unspotted. Deterministic: ties go to the lower cast index.
    """
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    n = len(xy)
    labels = np.full(n, -1, dtype=int)
    if n == 0:
        return np.empty((0, 2)), labels
    rounds = list(rounds)
    if len(rounds) != n:
        raise ValueError("xy and rounds must have the same length")
    nbrs = cKDTree(xy).query_ball_point(xy, r_cm)
    free = np.ones(n, dtype=bool)
    heap = [(-len(nb), i) for i, nb in enumerate(nbrs)]
    heapq.heapify(heap)
    centres: list[np.ndarray] = []
    skipped = np.zeros(n, dtype=bool)
    while heap:
        neg, i = heapq.heappop(heap)
        if skipped[i] or not free[i]:
            continue
        members = [j for j in nbrs[i] if free[j]]
        cnt = len(members)
        if cnt != -neg:                       # stale count: counts only fall, so re-queue and retry
            heapq.heappush(heap, (-cnt, i))
            continue
        if cnt < min_casts:
            break
        if len({rounds[j] for j in members}) < min_rounds:
            skipped[i] = True
            continue
        labels[members] = len(centres)
        free[members] = False
        centres.append(xy[i].copy())
    return (np.array(centres, dtype=float).reshape(-1, 2), labels)


def assign_spots(xy: np.ndarray, centres: np.ndarray, *, r_cm: float = SPOT_RADIUS_CM) -> np.ndarray:
    """Nearest spot centre within ``r_cm`` (label) or -1."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    if len(centres) == 0 or len(xy) == 0:
        return np.full(len(xy), -1, dtype=int)
    d, idx = cKDTree(centres).query(xy, k=1)
    return np.where(d <= r_cm, idx, -1).astype(int)


def round_spot_sets(round_keys: Sequence[Hashable], labels: Sequence[int]) -> dict[Hashable, set[int]]:
    """round -> set of spot labels its casts came from (unspotted casts add nothing; the round is still counted)."""
    out: dict[Hashable, set[int]] = {}
    for rk, lab in zip(round_keys, labels, strict=True):
        s = out.setdefault(rk, set())
        if lab >= 0:
            s.add(int(lab))
    return out


def greedy_cover(round_sets: Mapping[Hashable, set[int]], *, target: float = COVER_TARGET, k_max: int = K_MAX,
                 k_fixed: int | None = None, spot_weight: Mapping[int, int] | None = None,
                 pad_from: Iterable[int] | None = None) -> list[int]:
    """Greedy round cover: the spot covering the most not-yet-covered rounds (ties: larger ``spot_weight``, then the
    lower spot index) until ``target`` of the rounds is covered or ``k_max`` spots are chosen. With ``k_fixed`` exactly
    that many spots are chosen (fewer only if fewer spots exist), ignoring the target. Padding (when no spot gains a
    new round) takes the heaviest unused spot from ``pad_from`` if given (the scope's spot list: "forced to the same
    K", SETUPS.md errata), else from the spots present in ``round_sets``."""
    total = len(round_sets)
    if total == 0:
        return []
    weight = spot_weight or {}
    uncovered = {rk for rk, s in round_sets.items() if s}
    covered_n = 0
    plan: list[int] = []
    limit = k_fixed if k_fixed is not None else k_max
    while len(plan) < limit:
        if k_fixed is None and covered_n / total >= target:
            break
        gain: dict[int, int] = {}
        for rk in uncovered:
            for sp in round_sets[rk]:
                if sp not in plan:
                    gain[sp] = gain.get(sp, 0) + 1
        if not gain:
            # nothing left to gain: with k_fixed, pad with the heaviest unused spots so plans have equal length
            if k_fixed is None:
                break
            pool = set(pad_from) if pad_from is not None else {sp for s in round_sets.values() for sp in s}
            rest = sorted(pool - set(plan),
                          key=lambda sp: (-weight.get(sp, 0), sp))
            if not rest:
                break
            plan.append(rest[0])
            continue
        best = min(gain, key=lambda sp: (-gain[sp], -weight.get(sp, 0), sp))
        plan.append(best)
        newly = {rk for rk in uncovered if best in round_sets[rk]}
        uncovered -= newly
        covered_n += len(newly)
    return plan


def covered(round_sets: Mapping[Hashable, set[int]], plan: Iterable[int]) -> int:
    p = set(plan)
    return sum(1 for s in round_sets.values() if s & p)


def hits(round_sets: Mapping[Hashable, set[int]], plan: Iterable[int]) -> dict[Hashable, bool]:
    p = set(plan)
    return {rk: bool(s & p) for rk, s in round_sets.items()}


def aim_spread_deg(bearings: np.ndarray) -> float:
    """Circular standard deviation (degrees) of horizontal aim bearings given as (n, 2) vectors."""
    b = np.asarray(bearings, dtype=float).reshape(-1, 2)
    if len(b) == 0:
        return float("nan")
    ang = np.arctan2(b[:, 1], b[:, 0])
    r = math.hypot(float(np.mean(np.cos(ang))), float(np.mean(np.sin(ang))))
    if r >= 1.0 - 1e-12:  # identical bearings: rounding can leave r a hair below 1 (Junie J3)
        return 0.0
    r = max(r, 1e-12)
    return math.degrees(math.sqrt(-2.0 * math.log(r)))


def spot_aim_spread(bearings: np.ndarray, n_rounds: int) -> float | None:
    """Aim spread of a spot, or None when its casts come from fewer than MIN_AIM_ROUNDS distinct rounds.

    One cast always has spread 0, so a spread from too few rounds would make every rare spot a "lineup".
    """
    if n_rounds < MIN_AIM_ROUNDS:
        return None
    return aim_spread_deg(bearings)


def is_lineup(aim_deg: float | None) -> bool:
    """Spec: "lineup" only when the aim spread is known and <= LINEUP_AIM_DEG; otherwise "origin spot"."""
    return aim_deg is not None and aim_deg <= LINEUP_AIM_DEG


def spread_cm(xy: np.ndarray, centre: np.ndarray) -> float:
    """Root mean square distance of a spot's casts from its centre."""
    xy = np.asarray(xy, dtype=float).reshape(-1, 2)
    if len(xy) == 0:
        return float("nan")
    return float(np.sqrt(np.mean(np.sum((xy - np.asarray(centre, dtype=float)) ** 2, axis=1))))


def ladder(k: int, centres: np.ndarray, spreads: Sequence[float]) -> str:
    """Pre-registered wording ladder: "spots" (the clear-these-K sentence) when 1 <= K <= 3 and every pair of plan spots
    is more than 2x the larger spread apart; otherwise "one_area" (thrown from one area + timing); "none" for K = 0."""
    if k == 0:
        return "none"
    if k > K_MAX:
        return "one_area"
    c = np.asarray(centres, dtype=float).reshape(-1, 2)
    for a in range(k):
        for b in range(a + 1, k):
            d = float(np.hypot(*(c[a] - c[b])))
            if d <= SEPARATION_FACTOR * max(spreads[a], spreads[b]):
                return "one_area"
    return "spots"
