"""Damage evidence for the calibration (docs/CALIBRATION.md, "Evidence and the landing proxy").

Attribution reuses the day-0 gate code unchanged (``scripts.day0.checks._attribute`` with the pre-registered ``GATES``):
method B (corridor) for fit and score, method A (disc) as the truncated second table, and the B placebos (time shift,
random bearing) that estimate contamination. The proxy landing is the centroid of a cast's attributed victim x,y.
Everything returned is arrays held in memory; callers print aggregates only.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from scripts.day0.checks import CM_PER_M, GATES, JITTER_S, SEED, Cast, Gate, _attribute

CALIBRATED = ("sova_shock_bolt", "viper_snake_bite")   # the two day-0 qualifiers, fixed before any fit


@dataclass
class AbilityCasts:
    """Every in-scope cast of one ability, grouped by series (the unit _attribute works on)."""
    gate: Gate
    by_series: dict[int, list[Cast]] = field(default_factory=dict)
    kin: dict[int, np.ndarray] = field(default_factory=dict)      # series -> (n, 9): ox oy oz view_xyz vel_xyz
    maps: dict[int, list[str | None]] = field(default_factory=dict)

    @property
    def n_casts(self) -> int:
        return sum(len(v) for v in self.by_series.values())


@dataclass
class Evidence:
    """One row per evidenced cast."""
    series: np.ndarray        # (n,) series row
    origin: np.ndarray        # (n, 3) cm
    view: np.ndarray          # (n, 3)
    vel: np.ndarray           # (n, 3) cm/s
    bearing: np.ndarray       # (n, 2) unit horizontal aim
    maps: list[str | None]
    proxy: np.ndarray         # (n, 2) cm: centroid of attributed victims
    n_events: np.ndarray      # (n,)
    events: list[list[tuple[int, float, float]]]
    cast_t: np.ndarray        # (n,) ms, the cast time (unshifted, also for the time-shift placebo)

    def __len__(self) -> int:
        return len(self.series)


def load_casts(con, name: str) -> AbilityCasts:
    gate = GATES[name]
    rows = con.execute(
        "SELECT c.series_row, c.game_id, c.t_ms, c.player_id, c.ability, c.ox, c.oy, c.bear_x, c.bear_y, c.side, "
        "c.team_id, c.round_seq, c.post_plant, c.oz, c.view_x, c.view_y, c.view_z, c.vx, c.vy, c.vz, g.map "
        "FROM casts c LEFT JOIN games g USING (game_id) WHERE c.ability = ? ORDER BY c.cast_id", [gate.ability]).fetchall()
    ac = AbilityCasts(gate)
    kin: dict[int, list] = defaultdict(list)
    for r in rows:
        i = int(r[0])
        ac.by_series.setdefault(i, []).append(Cast(i, r[1], int(r[2]), r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10],
                                                   r[11], bool(r[12])))
        kin[i].append((r[5], r[6], r[13], r[14], r[15], r[16], r[17], r[18], r[19]))
        ac.maps.setdefault(i, []).append(r[20])
    ac.kin = {i: np.array(v, dtype=float) for i, v in kin.items()}
    return ac


def load_damage(con, series: set[int]) -> dict[int, dict]:
    """series -> {(game, actor): ([t...], [(x, y)...])} sorted by time: the day-0 ``damage_by_actor`` shape."""
    out: dict[int, dict] = defaultdict(dict)
    if not series:
        return out
    con.execute("CREATE OR REPLACE TEMP TABLE _want (s INTEGER)")
    con.executemany("INSERT INTO _want VALUES (?)", [(s,) for s in sorted(series)])
    rows = con.execute("SELECT d.series_row, d.game_id, d.actor_id, d.t_ms, d.victim_x, d.victim_y FROM damage d "
                       "JOIN _want w ON d.series_row = w.s ORDER BY 1, 2, 3, 4").fetchall()
    for s, g, a, t, x, y in rows:
        d = out[s].setdefault((g, a), ([], []))
        d[0].append(int(t))
        d[1].append((x, y))
    return out


def attribute(ac: AbilityCasts, dmg: dict[int, dict], *, method: str, placebo: str | None = None,
              seed: int = SEED) -> Evidence:
    """Evidence under ``method`` ("A" disc | "B" corridor); ``placebo`` None | "jitter" | "rotate" (day-0 definitions)."""
    rng = random.Random(seed)  # noqa: S311 - seeded placebo draws, not crypto
    keep: list[tuple[int, int, list]] = []
    for i in sorted(ac.by_series):
        cl = ac.by_series[i]
        jit = rot = None
        if placebo == "jitter":
            jit = {ci: int(rng.choice((-1, 1)) * rng.uniform(*JITTER_S) * 1000) for ci in range(len(cl))}
        elif placebo == "rotate":
            rot = {}
            for ci in range(len(cl)):
                th = rng.uniform(0, 2 * math.pi)
                rot[ci] = (math.cos(th), math.sin(th))
        att = _attribute(cl, dmg.get(i, {}), ac.gate, method=method, jitter=jit, rotate=rot)
        keep.extend((i, ci, evs) for ci, evs in sorted(att.items()))
    return _evidence(ac, keep)


def _evidence(ac: AbilityCasts, keep: list[tuple[int, int, list]]) -> Evidence:
    n = len(keep)
    kin = np.array([ac.kin[i][ci] for i, ci, _ in keep], dtype=float).reshape(n, 9)
    proxy = np.array([np.mean([(e[1], e[2]) for e in evs], axis=0) for _, _, evs in keep], dtype=float).reshape(n, 2)
    return Evidence(
        series=np.array([i for i, _, _ in keep], dtype=int),
        origin=kin[:, 0:3], view=kin[:, 3:6], vel=kin[:, 6:9],
        bearing=np.array([(ac.by_series[i][ci].bx, ac.by_series[i][ci].by) for i, ci, _ in keep], dtype=float).reshape(n, 2),
        maps=[ac.maps[i][ci] for i, ci, _ in keep],
        proxy=proxy,
        n_events=np.array([len(evs) for _, _, evs in keep], dtype=int),
        events=[evs for _, _, evs in keep],
        cast_t=np.array([ac.by_series[i][ci].t for i, ci, _ in keep], dtype=np.int64),
    )


def nominal_range_cm(gate: Gate) -> float:
    return gate.range_m * CM_PER_M
