"""Synthetic geometry checks for the pre-registered comparators."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from numpy.testing import assert_allclose

from model.baselines import aimray_landing, along_bearing_landing, horizontal_bearing, median_range_fit


def flat_floor(xy, fallback_z):
    return np.zeros(len(xy))


def test_aimray_flat_floor_and_normalized_view():
    origins = np.array([[10, 20, 0], [10, 20, 0], [10, 20, 0]])
    views = np.array([[1, 0, -1], [4, 0, -4], [0, -1, -1]])
    actual = aimray_landing(origins, views, flat_floor, cap_cm=1000)
    assert_allclose(actual, [[170, 20], [170, 20], [10, -140]])


def test_aimray_caps_nondescending_and_long_crossings():
    origins = np.array([[10, 20, 0]] * 6)
    views = np.array([[1, 0, 1], [0, 2, 0], [1, 0, -0.1], [0, 0, 1], [0, 0, -1], [1, 0, -1e-10]])
    actual = aimray_landing(origins, views, flat_floor, cap_cm=200)
    assert_allclose(actual, [[210, 20], [10, 220], [210, 20], [10, 20], [10, 20], [210, 20]])


def test_aimray_near_horizontal_descent_threshold():
    origins = np.zeros((2, 3))
    views = np.array([[1, 0, -0.9e-9], [1, 0, -1.1e-9]])
    actual = aimray_landing(origins, views, flat_floor, cap_cm=1e12)
    assert_allclose(actual, [[1e12, 0], [160 / 1.1e-9, 0]])


@given(
    x=st.integers(-100, 100),
    y=st.integers(-100, 100),
    z=st.integers(-100, -1),
    scale=st.integers(1, 100),
)
def test_aimray_matches_flat_floor_formula_and_is_scale_invariant(x, y, z, scale):
    origin = np.array([[25, -50, 0]])
    view = np.array([[x, y, z]])
    horizontal_length = np.hypot(x, y)
    ray_parameter = 160 / -z
    if horizontal_length:
        ray_parameter = min(ray_parameter, 500 / horizontal_length)
    expected = origin[:, :2] + ray_parameter * view[:, :2]
    assert_allclose(aimray_landing(origin, view, flat_floor, 500), expected, atol=1e-10)
    assert_allclose(aimray_landing(origin, view * scale, flat_floor, 500), expected, atol=1e-10)


def test_aimray_nonpositive_crossing_uses_cap():
    origins = np.array([[0, 0, 0], [10, 20, 0]])
    views = np.array([[1, 0, -1], [0, 1, -1]])

    def above_eye(xy, fallback_z):
        return np.array([161, 160])

    assert_allclose(aimray_landing(origins, views, above_eye, cap_cm=400), [[400, 0], [10, 420]])


def test_aimray_iterates_stepped_plane_and_reintersects_after_last_lookup():
    origin = np.array([[0, 0, 0]])
    view = np.array([[1, 0, -1]])

    def steps(xy, fallback_z):
        return np.where(xy[:, 0] >= 140, 40, np.where(xy[:, 0] >= 100, 80, 100))

    for iterations, x in enumerate([160, 120, 80, 60]):
        assert_allclose(aimray_landing(origin, view, steps, 1000, iterations=iterations), [[x, 0]])


def test_aimray_plane_fallback_is_caster_height():
    origins = np.array([[10, 20, 500], [0, 0, -100]])
    views = np.array([[1, 0, -1], [0, 1, -1]])
    calls = []

    def unknown_plane(xy, fallback_z):
        calls.append((xy.copy(), fallback_z.copy()))
        return fallback_z

    actual = aimray_landing(origins, views, unknown_plane, 1000, eye_height_cm=100, iterations=3)
    assert_allclose(actual, [[110, 20], [0, 100]])
    assert len(calls) == 3
    for xy, fallback in calls:
        assert_allclose(xy, actual)
        assert_allclose(fallback, [500, -100])


def test_aimray_empty_batch():
    assert aimray_landing(np.empty((0, 3)), np.empty((0, 3)), flat_floor, 100).shape == (0, 2)


def test_bearing_and_along_bearing_landing():
    view = np.array([[3, 4, 12], [-5, 0, 1], [0, 0, -1], [0, 0, 0]])
    origin = np.array([[10, 20], [1, 2], [3, 4], [5, 6]])
    bearing = horizontal_bearing(view)
    assert_allclose(bearing, [[0.6, 0.8], [-1, 0], [0, 0], [0, 0]])
    assert_allclose(along_bearing_landing(origin, bearing, 100), [[70, 100], [-99, 2], [3, 4], [5, 6]])


def test_median_range_fit_and_empty():
    origin = np.array([[0, 0], [10, 20], [-1, -1]])
    proxy = np.array([[3, 4], [10, 30], [-1, -1]])
    assert median_range_fit(origin, proxy) == 5
    assert median_range_fit(origin[:2], proxy[:2]) == 7.5
    with pytest.raises(ValueError):
        median_range_fit(np.empty((0, 2)), np.empty((0, 2)))
