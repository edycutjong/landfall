"""Post-hoc range curve (model v2) on synthetic data."""

from __future__ import annotations

import numpy as np
import pytest

from model.rangecurve import RangeCurve, pitch_deg


def _views(pitch):
    p = np.radians(pitch)
    return np.c_[np.cos(p), np.zeros_like(p), np.sin(p)]


def test_pitch_deg():
    np.testing.assert_allclose(pitch_deg(_views(np.array([-30.0, 0.0, 45.0]))), [-30.0, 0.0, 45.0], atol=1e-9)
    assert pitch_deg(np.zeros((1, 3)))[0] == 0.0


def test_curve_is_monotone_levels_off_and_clips():
    rng = np.random.default_rng(1)
    pitch = rng.uniform(-20, 30, 2000)
    true_range = np.minimum(1400 + 60 * (pitch + 20), 2500)       # rises then levels off at 25 m
    origin = np.zeros((2000, 2))
    proxy = np.c_[true_range + rng.normal(0, 150, 2000), np.zeros(2000)]
    rc = RangeCurve().fit(_views(pitch), origin, proxy)
    grid = rc.range_cm(_views(np.linspace(-40, 60, 101)))
    assert np.all(np.diff(grid) >= 0)
    assert rc.range_cm(_views(np.array([25.0])))[0] == pytest.approx(2500, abs=120)
    assert rc.range_cm(_views(np.array([60.0])))[0] == pytest.approx(rc.range_cm(_views(np.array([30.0])))[0], abs=1e-6)
    land = rc.landing(np.array([[100.0, 100.0]]), np.array([[0.0, 1.0]]), _views(np.array([0.0])))
    assert land[0, 0] == pytest.approx(100.0) and land[0, 1] > 100.0


def test_needs_two_points():
    with pytest.raises(ValueError):
        RangeCurve().fit(_views(np.array([0.0])), np.zeros((1, 2)), np.ones((1, 2)))
