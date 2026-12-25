"""Pure geometry and calibration primitives for throw-frame ellipses."""

from collections.abc import Callable

import numpy as np


def to_throw_frame(res_xy: np.ndarray, bearing: np.ndarray) -> np.ndarray:
    """Rotate map-frame residuals into along-bearing and left components."""
    return np.column_stack((np.einsum("ij,ij->i", res_xy, bearing), bearing[:, 0] * res_xy[:, 1] - bearing[:, 1] * res_xy[:, 0]))


def from_throw_frame(res_tf: np.ndarray, bearing: np.ndarray) -> np.ndarray:
    """Rotate throw-frame residuals back into map coordinates."""
    return np.column_stack(
        (bearing[:, 0] * res_tf[:, 0] - bearing[:, 1] * res_tf[:, 1], bearing[:, 1] * res_tf[:, 0] + bearing[:, 0] * res_tf[:, 1])
    )


def range_bin_index(range_m: np.ndarray) -> np.ndarray:
    """Return the four half-open predicted-range bin indices."""
    return np.searchsorted([10, 20, 30], range_m, side="right")


def second_moment_by_bin(res_tf: np.ndarray, range_m: np.ndarray, min_n: int = 20) -> np.ndarray:
    """Compute zero-centered second moments, using all rows for sparse bins."""
    if len(res_tf) < 3:
        raise ValueError("at least three residuals are required")
    bins = range_bin_index(range_m)
    overall = res_tf.T @ res_tf / len(res_tf)
    moments = []
    for i in range(4):
        rows = res_tf[bins == i]
        moments.append(rows.T @ rows / len(rows) if len(rows) >= min_n and len(rows) else overall)
    return np.asarray(moments)


def mahalanobis_sq(res_tf: np.ndarray, range_m: np.ndarray, mats: np.ndarray) -> np.ndarray:
    """Compute squared Mahalanobis distances using each row's bin matrix."""
    selected = mats[range_bin_index(range_m)]
    solved = np.linalg.solve(selected, res_tf[..., None])[..., 0]
    return np.einsum("ij,ij->i", res_tf, solved)


def gaussian_radius_sq(p: float) -> float:
    """Return the chi-square(2) squared radius at probability p."""
    return float(-2 * np.log1p(-p))


def conformal_radius_sq(d2: np.ndarray, p: float) -> float:
    """Return the finite-sample conformal squared radius at probability p."""
    if not len(d2) or not 0 < p < 1:
        raise ValueError("distances must be nonempty and p must be in (0, 1)")
    rank = int(np.ceil((len(d2) + 1) * p))
    return float(np.sort(d2)[rank - 1]) if rank <= len(d2) else float("inf")


def semi_axes(mat: np.ndarray, r2: float) -> tuple[float, float, float]:
    """Return the major and minor semi-axes and the major-axis angle."""
    values, vectors = np.linalg.eigh(mat)
    major = vectors[:, -1]
    angle = (np.arctan2(major[1], major[0]) + np.pi / 2) % np.pi - np.pi / 2
    return float(np.sqrt(r2 * values[-1])), float(np.sqrt(r2 * values[0])), float(angle)


def area(mat: np.ndarray, r2: float) -> float:
    """Return the ellipse area in squared coordinate units."""
    return float(np.pi * r2 * np.sqrt(np.linalg.det(mat)))


def nested_oof_residuals(folds: np.ndarray, k: int, fit_predict: Callable[[np.ndarray, np.ndarray], np.ndarray]) -> np.ndarray:
    """Fit each inner fold excluding both it and outer fold k."""
    residuals = np.full((len(folds), 2), np.nan)
    for j in np.unique(folds[folds != k]):
        train_mask = (folds != k) & (folds != j)
        test_mask = folds == j
        residuals[test_mask] = fit_predict(train_mask=train_mask, test_mask=test_mask)
    return residuals


def inside(d2: np.ndarray, r2: float) -> np.ndarray:
    """Return whether each squared distance is within the radius."""
    return d2 <= r2


def outline(
    center_xy: np.ndarray,
    bearing: np.ndarray,
    mat: np.ndarray,
    r2: float,
    n_points: int = 64,
    scale: float = 1.0,
) -> np.ndarray:
    """Generate evenly parameterized ellipse points in map coordinates."""
    values, vectors = np.linalg.eigh(mat)
    angles = np.arange(n_points) * (2 * np.pi / n_points)
    circle = np.column_stack((np.cos(angles), np.sin(angles)))
    points = (circle * np.sqrt(r2 * values)) @ vectors.T
    bearings = np.broadcast_to(bearing, points.shape)
    return center_xy + scale * from_throw_frame(points, bearings)
