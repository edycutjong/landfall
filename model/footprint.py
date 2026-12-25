"""Landing plane from the footprint: the median observed caster z in each 1 m cell, per map (docs/CALIBRATION.md).

The footprint is built in the derived store from caster positions only (no damage, no evidence), so using it for a
held-out cast leaks no label. Lookups are vectorised: one sorted int64 key per (map, cell).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

CELL_CM = 100.0
_OFF = 1 << 20          # cell indices are shifted to be non-negative (|ix| < 2^20 cells = 10,000 km)
_SPAN = 1 << 21

PlaneFn = Callable[[np.ndarray, np.ndarray], np.ndarray]


class Footprint:
    def __init__(self, maps: Sequence[str], ix: np.ndarray, iy: np.ndarray, z_med: np.ndarray):
        self.map_index = {m: k for k, m in enumerate(sorted(set(maps)))}
        mk = np.array([self.map_index[m] for m in maps], dtype=np.int64)
        keys = self._key(mk, np.asarray(ix, dtype=np.int64), np.asarray(iy, dtype=np.int64))
        order = np.argsort(keys)
        self.keys = keys[order]
        self.z = np.asarray(z_med, dtype=float)[order]

    @staticmethod
    def _key(mk: np.ndarray, ix: np.ndarray, iy: np.ndarray) -> np.ndarray:
        return (mk * _SPAN + (ix + _OFF)) * _SPAN + (iy + _OFF)

    @classmethod
    def from_store(cls, con) -> Footprint:
        rows = con.execute("SELECT map, ix, iy, z_med FROM footprint").fetchall()
        if not rows:
            return cls([], np.array([]), np.array([]), np.array([]))
        maps, ix, iy, z = zip(*rows, strict=True)
        return cls(list(maps), np.array(ix), np.array(iy), np.array(z))

    def map_codes(self, maps: Sequence[str | None]) -> np.ndarray:
        """Map name per cast -> map code (-1 when the map has no footprint)."""
        return np.array([self.map_index.get(m, -1) if m else -1 for m in maps], dtype=np.int64)

    def lookup(self, map_code: np.ndarray, xy: np.ndarray, fallback_z: np.ndarray) -> np.ndarray:
        xy = np.asarray(xy, dtype=float)
        out = np.asarray(fallback_z, dtype=float).copy()
        if self.keys.size == 0:
            return out
        ok = (map_code >= 0) & np.isfinite(xy).all(axis=1)
        ix = np.floor(xy[:, 0] / CELL_CM).astype(np.int64)
        iy = np.floor(xy[:, 1] / CELL_CM).astype(np.int64)
        ok &= (np.abs(ix) < _OFF) & (np.abs(iy) < _OFF)
        k = self._key(np.where(ok, map_code, 0), np.where(ok, ix, 0), np.where(ok, iy, 0))
        pos = np.searchsorted(self.keys, k)
        pos = np.clip(pos, 0, self.keys.size - 1)
        hit = ok & (self.keys[pos] == k)
        out[hit] = self.z[pos[hit]]
        return out

    def plane_for(self, map_code: np.ndarray) -> PlaneFn:
        """A ``PlaneFn`` bound to one map code per cast (the signature model/baselines.py expects)."""
        return lambda xy, fallback: self.lookup(map_code, xy, fallback)
