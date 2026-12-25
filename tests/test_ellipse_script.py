"""Leak spy for scripts/ellipse.py: no fit used to score an outer fold ever sees that fold (synthetic data only)."""

from __future__ import annotations

import numpy as np

from scripts import ellipse as es


class _Ev:
    def __init__(self, n: int, rng: np.random.Generator) -> None:
        ang = rng.uniform(0, 2 * np.pi, n)
        self.bearing = np.c_[np.cos(ang), np.sin(ang)]
        self.origin = np.c_[rng.uniform(-5000, 5000, (n, 2)), np.zeros(n)]
        rng_cm = rng.uniform(500, 3500, n)
        self.proxy = self.origin[:, :2] + rng_cm[:, None] * self.bearing + rng.normal(0, 300, (n, 2))

    def __len__(self) -> int:
        return len(self.proxy)


def _spy_fitter(calls: list[np.ndarray]):
    def fit(ev, tr):
        calls.append(tr.copy())
        mr = float(np.median(np.hypot(*(ev.proxy[tr] - ev.origin[tr, :2]).T)))
        return lambda e, te: e.origin[te, :2] + mr * e.bearing[te]

    return fit


def test_fits_never_see_the_scored_fold():
    rng = np.random.default_rng(7)
    n = 600
    ev = _Ev(n, rng)
    folds = rng.integers(0, es.N_FOLDS, n)
    groups = np.array([f"s{i % 60}" for i in range(n)], dtype=object)
    calls: list[np.ndarray] = []
    out = es.score_estimator(ev, folds, groups, _spy_fitter(calls), n_boot=50)
    expected = []
    for k in range(es.N_FOLDS):
        expected += [(folds != k) & (folds != j) for j in range(es.N_FOLDS) if j != k]  # inner fits
        expected.append(folds != k)  # the scored fit
    assert len(calls) == len(expected)
    for got, want in zip(calls, expected, strict=True):
        assert np.array_equal(got, want)
    assert out["scored_casts"] == n
    for rule in es.RULES:
        for lvl in ("68", "90"):
            assert 0.0 <= out["rules"][rule]["levels"][lvl]["observed"] <= 1.0


def test_scored_fold_proxies_do_not_shape_its_own_ellipse():
    """Corrupting fold k's proxies changes only fold k's own residuals, never the matrices/radius built for it."""
    rng = np.random.default_rng(11)
    n = 500
    ev = _Ev(n, rng)
    folds = rng.integers(0, es.N_FOLDS, n)
    groups = np.array([f"s{i % 50}" for i in range(n)], dtype=object)
    base = es.score_estimator(ev, folds, groups, _spy_fitter([]), n_boot=20)
    radii: dict[int, float] = {}
    orig = es.conformal_radius_sq

    def spy_radius(d2, p):
        r = orig(d2, p)
        radii.setdefault(len(radii), r)
        return r

    es.conformal_radius_sq = spy_radius
    try:
        es.score_estimator(ev, folds, groups, _spy_fitter([]), n_boot=20)
        clean = dict(radii)
        radii.clear()
        ev.proxy[folds == 0] += 1e6  # absurd evidence in fold 0 only
        es.score_estimator(ev, folds, groups, _spy_fitter([]), n_boot=20)
    finally:
        es.conformal_radius_sq = orig
    per_fold = len(es.LEVELS)
    assert [clean[i] for i in range(per_fold)] == [radii[i] for i in range(per_fold)]  # fold 0's radii unchanged
    assert base["scored_casts"] == n
