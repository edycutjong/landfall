"""Held-out scoring and grouped bootstrap primitives."""

import hashlib
from collections.abc import Callable, Sequence

import numpy as np

SEED = 20261225
RANGE_BINS = ((0, 10), (10, 20), (20, 30), (30, float("inf")))


def _group_key(group):
    # Identity is a last resort for distinct objects with identical type and repr;
    # unlike the preceding keys it cannot be stable across processes.
    kind = type(group)
    return kind.__module__, kind.__qualname__, repr(group), id(group)


def _equal(left, right):
    result = left == right
    return bool(np.all(result))


def _group_rows(groups):
    """Keep the original group objects and collect their row indices."""
    unique, rows, unhashable = [], [], []
    lookup = {}
    for row, group in enumerate(groups):
        try:
            index = lookup.get(group)
        except TypeError:
            index = next((i for i, existing in enumerate(unique) if _equal(existing, group)), None)
            if index is None:
                index = len(unique)
                unique.append(group)
                rows.append([])
                unhashable.append(index)
        else:
            if index is None:
                index = next((i for i in unhashable if _equal(unique[i], group)), None)
                if index is None:
                    index = len(unique)
                    unique.append(group)
                    rows.append([])
                lookup[group] = index
        rows[index].append(row)
    return unique, rows


def fold_of(groups: Sequence[object], k: int = 5, seed: int = SEED) -> np.ndarray:
    """Rank unique groups by their seeded SHA-256 digest and cycle over folds.

    Equal labels with different strings use their smallest digest as the group key.
    """
    if isinstance(k, bool) or not isinstance(k, (int, np.integer)) or k < 1:
        raise ValueError("k must be a positive integer")
    groups = list(groups)
    unique, rows = _group_rows(groups)

    def rank_key(group):
        return hashlib.sha256(f"{seed}:{group}".encode()).hexdigest(), _group_key(group)

    keys = [min(rank_key(groups[row]) for row in group_rows) for group_rows in rows]
    order = sorted(range(len(unique)), key=keys.__getitem__)
    folds = np.empty(sum(map(len, rows)), dtype=int)
    for rank, i in enumerate(order):
        folds[rows[i]] = rank % k
    return folds


def errors_m(pred_xy_cm: np.ndarray, proxy_xy_cm: np.ndarray) -> np.ndarray:
    """Horizontal Euclidean distance, converting centimetres to metres."""
    pred = np.asarray(pred_xy_cm, dtype=float)
    proxy = np.asarray(proxy_xy_cm, dtype=float)
    if pred.shape == (0,):
        pred = pred.reshape(0, 2)
    if proxy.shape == (0,):
        proxy = proxy.reshape(0, 2)
    if pred.shape != proxy.shape or pred.ndim == 0 or pred.shape[-1] != 2:
        raise ValueError("coordinates must have matching shapes ending in two")
    return np.linalg.norm(pred - proxy, axis=-1) / 100


def summarize(err_m: np.ndarray) -> dict[str, int | float | None]:
    """Summarize errors in metres, with inclusive distance thresholds."""
    errors = np.asarray(err_m, dtype=float)
    if errors.ndim != 1:
        raise ValueError("errors must be one-dimensional")
    if not len(errors):
        return {"n": 0, "median_m": None, "p80_m": None, "within_3m": None, "within_6m": None}
    return {
        "n": len(errors),
        "median_m": round(float(np.median(errors)), 3),
        "p80_m": round(float(np.percentile(errors, 80)), 3),
        "within_3m": round(float(np.mean(errors <= 3)), 3),
        "within_6m": round(float(np.mean(errors <= 6)), 3),
    }


def range_bin_labels(range_m: np.ndarray) -> np.ndarray:
    """Label ranges in metres using the four half-open calibration bins."""
    bins = np.searchsorted([10, 20, 30], range_m, side="right")
    return np.asarray(["<10", "10-20", "20-30", ">=30"])[bins]


def cluster_bootstrap(
    values: np.ndarray,
    groups: Sequence[object],
    stat: Callable[[np.ndarray], float] = np.median,
    n_boot: int = 2000,
    seed: int = SEED,
    level: float = 0.95,
) -> tuple[float, float]:
    """Percentile interval from whole-group draws, retaining duplicate draws."""
    values = np.asarray(values)
    groups = list(groups)
    if values.ndim == 0 or len(values) != len(groups):
        raise ValueError("values and groups must have matching lengths")
    if isinstance(n_boot, bool) or not isinstance(n_boot, (int, np.integer)) or n_boot < 1:
        raise ValueError("n_boot must be a positive integer")
    if not 0 <= level <= 1:
        raise ValueError("level must be between 0 and 1")
    if not len(values):
        return float("nan"), float("nan")
    unique, rows = _group_rows(groups)
    try:
        order = sorted(range(len(unique)), key=lambda i: unique[i])
    except (TypeError, ValueError):
        order = sorted(range(len(unique)), key=lambda i: _group_key(unique[i]))
    rows = [np.asarray(rows[i], dtype=int) for i in order]
    rng = np.random.default_rng(seed)
    samples = np.empty(n_boot)
    for i in range(n_boot):
        selected = rng.choice(len(rows), len(rows), replace=True)
        indices = np.concatenate([rows[j] for j in selected])
        samples[i] = stat(values[indices])
    lo, hi = np.percentile(samples, [(1 - level) * 50, (1 + level) * 50])
    return float(lo), float(hi)


def paired_diff_bootstrap(
    err_a: np.ndarray,
    err_b: np.ndarray,
    groups: Sequence[object],
    n_boot: int = 2000,
    seed: int = SEED,
    level: float = 0.95,
) -> dict[str, float]:
    """Difference of medians and a cluster interval using the same rows."""
    a = np.asarray(err_a, dtype=float)
    b = np.asarray(err_b, dtype=float)
    if a.ndim != 1 or a.shape != b.shape:
        raise ValueError("errors must be aligned one-dimensional arrays")
    paired = np.column_stack((a, b))

    def difference(sample):
        return np.median(sample[:, 0]) - np.median(sample[:, 1])

    lo, hi = cluster_bootstrap(paired, groups, difference, n_boot, seed, level)
    point = float(difference(paired)) if len(paired) else float("nan")
    return {"point": point, "lo": lo, "hi": hi}
