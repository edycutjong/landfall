"""Throw model + footprint on synthetic geometry with known answers (no GRID data)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from model.footprint import Footprint
from model.throw import BOUNDS_HI, BOUNDS_LO, G0, ThrowParams, fit, landing, start_params


def _flat(n: int, pitch_deg: float, yaw_deg: float = 0.0):
    p, y = math.radians(pitch_deg), math.radians(yaw_deg)
    view = np.tile([math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), math.sin(p)], (n, 1))
    return np.zeros((n, 3)), view, np.zeros((n, 3))


def test_flat_ground_45_degrees_matches_closed_form():
    origin, view, vel = _flat(1, 45.0)
    p = ThrowParams(s=1000.0, kappa=0.0, h_launch=0.0)
    xy = landing(origin, view, vel, p)
    assert xy[0, 0] == pytest.approx(1000.0**2 / G0, rel=1e-9)   # R = s^2 sin(2*45) / g
    assert xy[0, 1] == pytest.approx(0.0, abs=1e-9)


def test_launch_height_lengthens_a_flat_throw():
    origin, view, vel = _flat(1, 0.0)
    p = ThrowParams(s=1000.0, kappa=0.0, h_launch=150.0)
    t = math.sqrt(2 * 150.0 / G0)
    assert landing(origin, view, vel, p)[0, 0] == pytest.approx(1000.0 * t, rel=1e-9)


def test_kappa_adds_caster_velocity():
    origin, view, _ = _flat(1, 45.0)
    vel = np.array([[0.0, 300.0, 0.0]])
    a = landing(origin, view, vel, ThrowParams(1000.0, 0.0, 0.0))
    b = landing(origin, view, vel, ThrowParams(1000.0, 1.0, 0.0))
    assert a[0, 1] == pytest.approx(0.0, abs=1e-9)
    assert b[0, 1] > 100.0          # inherited sideways speed moves the landing sideways


def test_raised_platform_shortens_the_landing_through_the_plane_iteration():
    origin, view, vel = _flat(1, 30.0)
    p = ThrowParams(900.0, 0.0, 100.0)
    flat = landing(origin, view, vel, p)
    # one map, a 150 cm high platform (below the 203 cm apex) covering every cell from 2 m to 20 m along +x
    ix = np.arange(2, 20)
    fp = Footprint(["m"] * len(ix), ix, np.zeros_like(ix), np.full(len(ix), 150.0))
    raised = landing(origin, view, vel, p, fp.plane_for(fp.map_codes(["m"])))
    assert raised[0, 0] < flat[0, 0]


def test_plane_above_apex_falls_back_to_caster_floor():
    origin, view, vel = _flat(1, 10.0)
    p = ThrowParams(500.0, 0.0, 50.0)
    ix = np.arange(-50, 50)
    fp = Footprint(["m"] * len(ix), ix, np.zeros_like(ix), np.full(len(ix), 10_000.0))
    a = landing(origin, view, vel, p)
    b = landing(origin, view, vel, p, fp.plane_for(fp.map_codes(["m"])))
    np.testing.assert_allclose(a, b)


def test_footprint_lookup_hits_misses_and_unknown_map():
    fp = Footprint(["a", "a", "b"], np.array([0, 1, 0]), np.array([0, 0, 0]), np.array([10.0, 20.0, 30.0]))
    codes = fp.map_codes(["a", "a", "b", "zzz", None])
    xy = np.array([[50.0, 50.0], [150.0, 10.0], [10.0, 10.0], [10.0, 10.0], [10.0, 10.0]])
    z = fp.lookup(codes, xy, np.full(5, -1.0))
    np.testing.assert_allclose(z, [10.0, 20.0, 30.0, -1.0, -1.0])
    assert fp.lookup(fp.map_codes(["a"]), np.array([[-50.0, 0.0]]), np.array([-7.0]))[0] == -7.0   # cell -1 unobserved


def test_fit_recovers_known_parameters_with_outliers():
    rng = np.random.default_rng(7)
    n = 400
    pitch = rng.uniform(-10, 45, n)
    yaw = rng.uniform(0, 360, n)
    p_, y_ = np.radians(pitch), np.radians(yaw)
    view = np.c_[np.cos(p_) * np.cos(y_), np.cos(p_) * np.sin(y_), np.sin(p_)]
    origin = np.c_[rng.uniform(-3000, 3000, (n, 2)), np.zeros(n)]
    vel = np.c_[rng.normal(0, 200, (n, 2)), np.zeros(n)]
    truth = ThrowParams(1400.0, 0.8, 140.0)
    proxy = landing(origin, view, vel, truth) + rng.normal(0, 80, (n, 2))       # 0.8 m proxy noise
    bad = rng.choice(n, 40, replace=False)                                    # 10% gross outliers (rifle hits)
    proxy[bad] += rng.uniform(-2000, 2000, (40, 2))
    r = fit(origin, view, vel, proxy, None, start_params(20.0))
    assert r.params.s == pytest.approx(truth.s, rel=0.03)
    assert r.params.kappa == pytest.approx(truth.kappa, abs=0.1)
    assert r.params.h_launch == pytest.approx(truth.h_launch, abs=40.0)
    assert r.n == n and r.at_bound == []


def test_fit_respects_bounds_and_needs_three_points():
    origin, view, vel = _flat(5, 20.0)
    proxy = np.tile([[1e7, 0.0]], (5, 1))          # unreachable -> s pinned at its upper bound
    r = fit(origin, view, vel, proxy, None, start_params(20.0))
    assert BOUNDS_LO[0] <= r.params.s <= BOUNDS_HI[0] and "s" in r.at_bound
    with pytest.raises(ValueError):
        fit(origin[:2], view[:2], vel[:2], proxy[:2], None, start_params(20.0))
