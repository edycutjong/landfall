"""Vectorised geometric and range baselines, with positions in centimetres."""

from collections.abc import Callable

import numpy as np

PlaneFn = Callable[[np.ndarray, np.ndarray], np.ndarray]


def horizontal_bearing(view: np.ndarray) -> np.ndarray:
    """Return unit horizontal view bearings, or zero for vertical views."""
    xy = np.asarray(view, dtype=float)[:, :2]
    lengths = np.linalg.norm(xy, axis=1, keepdims=True)
    return np.divide(xy, lengths, out=np.zeros_like(xy), where=lengths != 0)


def aimray_landing(
    origin: np.ndarray,
    view: np.ndarray,
    plane_z: PlaneFn,
    cap_cm: float,
    eye_height_cm: float = 160.0,
    iterations: int = 3,
) -> np.ndarray:
    """Intersect each eye-height view ray with an iteratively sampled landing plane.

    Plane lookups receive the caster's z as fallback. Non-descending rays,
    non-positive crossings and crossings beyond the horizontal cap use the cap
    along the horizontal bearing instead; a vertical bearing stays at the origin.
    """
    origin = np.asarray(origin, dtype=float)
    view = np.asarray(view, dtype=float)
    lengths = np.linalg.norm(view, axis=1, keepdims=True)
    direction = np.divide(view, lengths, out=np.zeros_like(view), where=lengths != 0)
    descending = direction[:, 2] < -1e-9
    denominator = np.where(descending, direction[:, 2], -1.0)
    eye_z = origin[:, 2] + eye_height_cm
    height = origin[:, 2].copy()

    for _ in range(iterations):
        t = (height - eye_z) / denominator
        xy = origin[:, :2] + np.where(descending, t, 0)[:, None] * direction[:, :2]
        height = np.asarray(plane_z(xy, origin[:, 2]))

    t = (height - eye_z) / denominator
    displacement = t[:, None] * direction[:, :2]
    crossing = descending & (t > 0) & (np.linalg.norm(displacement, axis=1) <= cap_cm)
    capped = origin[:, :2] + cap_cm * horizontal_bearing(view)
    return np.where(crossing[:, None], origin[:, :2] + displacement, capped)


def median_range_fit(origin_xy: np.ndarray, proxy_xy: np.ndarray) -> float:
    """Fit the median horizontal origin-to-proxy distance in centimetres."""
    if len(origin_xy) == 0:
        raise ValueError("cannot fit a median range on empty input")
    return float(np.median(np.linalg.norm(np.asarray(proxy_xy) - np.asarray(origin_xy), axis=1)))


def along_bearing_landing(origin_xy: np.ndarray, bearing: np.ndarray, range_cm: float) -> np.ndarray:
    """Predict a landing at a fixed range along the supplied horizontal bearing."""
    return np.asarray(origin_xy) + range_cm * np.asarray(bearing)
