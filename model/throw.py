"""Per-ability ballistic throw model (docs/CALIBRATION.md, "The model").

A point projectile: launch point = cast position + (0, 0, h_launch); launch velocity = s * unit view + kappa * caster
velocity; constant gravity G0 (held fixed). The landing is the first descending crossing of the landing plane (the
footprint's median z under the current landing estimate, iterated, falling back to the caster's own z when the cell is
unobserved or lies above the apex). Fitted with robust least squares on 2D horizontal residuals in metres.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.optimize import least_squares

from model.footprint import PlaneFn

G0 = 980.0                      # cm/s^2, held fixed
BOUNDS_LO = (200.0, 0.0, 0.0)   # s (cm/s), kappa, h_launch (cm)
BOUNDS_HI = (10_000.0, 1.5, 250.0)
F_SCALE_M = 2.0
ITERATIONS = 3


@dataclass(frozen=True)
class ThrowParams:
    s: float          # launch speed along the view, cm/s
    kappa: float      # share of the caster's velocity the projectile inherits
    h_launch: float   # launch height above the caster position, cm

    def as_dict(self) -> dict[str, float]:
        return {k: round(v, 4) for k, v in asdict(self).items()}


def start_params(nominal_range_m: float, g: float = G0) -> ThrowParams:
    return ThrowParams(s=float(np.sqrt(nominal_range_m * 100.0 * g)), kappa=0.5, h_launch=150.0)


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return np.divide(v, n, out=np.zeros_like(v), where=n > 0)


def landing(origin: np.ndarray, view: np.ndarray, vel: np.ndarray, p: ThrowParams, plane: PlaneFn | None = None,
            *, g: float = G0, iterations: int = ITERATIONS) -> np.ndarray:
    """Predicted landing x,y (cm) for each cast. ``plane(xy, fallback_z)`` gives the landing-plane z (cm)."""
    origin = np.asarray(origin, dtype=float)
    v0 = p.s * _unit(np.asarray(view, dtype=float)) + p.kappa * np.asarray(vel, dtype=float)
    z0 = origin[:, 2] + p.h_launch
    own = origin[:, 2]

    def cross(zp: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        disc = v0[:, 2] ** 2 - 2.0 * g * (zp - z0)
        above = disc < 0                      # plane above the apex -> caster's own z (always reachable: h >= 0)
        zp = np.where(above, own, zp)
        disc = np.maximum(v0[:, 2] ** 2 - 2.0 * g * (zp - z0), 0.0)
        t = (v0[:, 2] + np.sqrt(disc)) / g
        return origin[:, :2] + v0[:, :2] * t[:, None], above

    xy, _ = cross(own)
    if plane is not None:
        for _ in range(iterations):
            zp = plane(xy, own)
            xy, _ = cross(zp)
    return xy


@dataclass
class FitResult:
    params: ThrowParams
    n: int
    cost: float
    status: int
    nfev: int
    at_bound: list[str]


def fit(origin: np.ndarray, view: np.ndarray, vel: np.ndarray, proxy_xy: np.ndarray, plane: PlaneFn | None,
        start: ThrowParams, *, g: float = G0, f_scale_m: float = F_SCALE_M) -> FitResult:
    """Robust least squares (soft_l1) on the horizontal residual predicted - proxy, in metres."""
    proxy_xy = np.asarray(proxy_xy, dtype=float)
    if len(proxy_xy) < 3:
        raise ValueError("need >= 3 evidenced casts to fit 3 parameters")

    def resid(x: np.ndarray) -> np.ndarray:
        pred = landing(origin, view, vel, ThrowParams(*x), plane, g=g)
        return ((pred - proxy_xy) / 100.0).ravel()

    x0 = np.clip([start.s, start.kappa, start.h_launch], np.add(BOUNDS_LO, 1e-6), np.subtract(BOUNDS_HI, 1e-6))
    r = least_squares(resid, x0, bounds=(BOUNDS_LO, BOUNDS_HI), loss="soft_l1", f_scale=f_scale_m,
                      x_scale=np.array([500.0, 0.2, 50.0]), diff_step=1e-3, max_nfev=400)
    names = ("s", "kappa", "h_launch")
    at = [n for n, v, lo, hi in zip(names, r.x, BOUNDS_LO, BOUNDS_HI, strict=True)
          if np.isclose(v, lo, rtol=1e-4, atol=1e-6) or np.isclose(v, hi, rtol=1e-4, atol=1e-6)]
    return FitResult(ThrowParams(*map(float, r.x)), len(proxy_xy), float(r.cost), int(r.status), int(r.nfev), at)
