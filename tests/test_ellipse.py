"""Synthetic tests for throw-frame ellipses and nested calibration."""

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_allclose, assert_array_equal

from model import ellipse
from model.calibrate import throw_frame


@settings(max_examples=100, deadline=None, derandomize=True)
@given(
    x=st.integers(-10000, 10000),
    y=st.integers(-10000, 10000),
    degrees=st.integers(-720, 720),
)
def test_throw_frame_roundtrip_and_calibrate_agreement(x, y, degrees):
    angle = math.radians(degrees)
    bearing = np.array([[math.cos(angle), math.sin(angle)]])
    xy = np.array([[x, y]], dtype=float)
    tf = ellipse.to_throw_frame(xy, bearing)
    assert_allclose(tf, throw_frame(xy, bearing), atol=1e-10)
    assert_allclose(ellipse.from_throw_frame(tf, bearing), xy, atol=1e-9)
    assert_allclose(ellipse.to_throw_frame(ellipse.from_throw_frame(xy, bearing), bearing), xy, atol=1e-9)
    assert_allclose(np.linalg.norm(tf, axis=1), np.linalg.norm(xy, axis=1), atol=1e-9)


def test_throw_frame_directions_and_per_row_bearings():
    bearings = np.array([[1, 0], [0, 1], [-1, 0], [0, -1]], dtype=float)
    xy = np.array([[2, 3], [2, 3], [2, 3], [2, 3]], dtype=float)
    expected = np.array([[2, 3], [3, -2], [-2, -3], [-3, 2]])
    assert_allclose(ellipse.to_throw_frame(xy, bearings), expected)
    assert_allclose(ellipse.from_throw_frame(expected, bearings), xy)


def test_throw_frame_along_and_left_of_bearing():
    bearing = np.array([0.6, 0.8])
    left = np.array([-bearing[1], bearing[0]])
    residuals = 5 * np.stack((bearing, left))
    assert_allclose(ellipse.to_throw_frame(residuals, np.tile(bearing, (2, 1))), [[5, 0], [0, 5]], atol=1e-14)


def test_range_bin_right_sided_edges():
    ranges = np.array(
        [
            -1,
            0,
            np.nextafter(10.0, -np.inf),
            10,
            np.nextafter(10.0, np.inf),
            np.nextafter(20.0, -np.inf),
            20,
            np.nextafter(30.0, -np.inf),
            30,
            100,
        ]
    )
    assert_array_equal(ellipse.range_bin_index(ranges), [0, 0, 0, 1, 1, 1, 2, 2, 3, 3])


@settings(max_examples=100, deadline=None, derandomize=True)
@given(ranges=st.lists(st.integers(-100, 100), max_size=50))
def test_range_bins_match_threshold_count(ranges):
    values = np.asarray(ranges, dtype=float)
    expected = [sum(x >= edge for edge in (10, 20, 30)) for x in values]
    assert_array_equal(ellipse.range_bin_index(values), expected)


def test_second_moments_are_uncentered_and_sparse_bins_use_all_rows():
    rng = np.random.default_rng(42)
    residuals = rng.normal(size=(43, 2)) + [4, -2]
    ranges = np.r_[np.full(20, 5), np.full(19, 15), np.full(4, 25)]
    mats = np.asarray(ellipse.second_moment_by_bin(residuals, ranges))
    assert mats.shape == (4, 2, 2)
    all_moment = residuals.T @ residuals / len(residuals)
    assert_allclose(mats[0], residuals[:20].T @ residuals[:20] / 20)
    for mat in mats[1:]:
        assert_allclose(mat, all_moment)
    assert mats[0, 0, 0] > np.cov(residuals[:20], rowvar=False)[0, 0] + 8


def test_second_moments_custom_minimum_and_three_rows():
    residuals = np.array([[1.0, 2.0], [3.0, 1.0], [-1.0, 4.0]])
    ranges = np.array([5, 5, 15])
    mats = np.asarray(ellipse.second_moment_by_bin(residuals, ranges, min_n=2))
    assert_allclose(mats[0], residuals[:2].T @ residuals[:2] / 2)
    for mat in mats[1:]:
        assert_allclose(mat, residuals.T @ residuals / 3)
    for n in range(3):
        with pytest.raises(ValueError):
            ellipse.second_moment_by_bin(residuals[:n], ranges[:n])


def test_second_moments_for_all_populated_bins_and_constant_offset():
    rng = np.random.default_rng(20261225)
    residuals = rng.normal(size=(80, 2)) + np.repeat([[1, 0], [0, 2], [-3, 0], [0, -4]], 20, axis=0)
    ranges = np.repeat([5, 15, 25, 35], 20)
    mats = ellipse.second_moment_by_bin(residuals, ranges)
    for i in range(4):
        rows = residuals[ranges == 5 + 10 * i]
        assert_allclose(mats[i], rows.T @ rows / len(rows))

    constant = np.tile([3.0, -2.0], (20, 1))
    assert_allclose(np.cov(constant, rowvar=False), np.zeros((2, 2)))
    assert_allclose(ellipse.second_moment_by_bin(constant, np.zeros(20))[0], [[9, -6], [-6, 4]])


def test_mahalanobis_uses_each_rows_bin_and_propagates_singularity():
    mats = np.array([[[4, 1], [1, 2]], [[2, -0.5], [-0.5, 3]], [[9, 0], [0, 1]], [[1, 0], [0, 16]]], dtype=float)
    residuals = np.array([[1, 2], [3, -1], [2, 4], [-1, 8], [0, 0]], dtype=float)
    ranges = np.array([9.9, 10, 20, 30, 10])
    expected = [row @ np.linalg.solve(mats[b], row) for row, b in zip(residuals, [0, 1, 2, 3, 1], strict=True)]
    assert_allclose(ellipse.mahalanobis_sq(residuals, ranges, mats), expected)
    mats[2] = [[1, 1], [1, 1]]
    with pytest.raises(np.linalg.LinAlgError):
        ellipse.mahalanobis_sq(residuals, ranges, mats)


@settings(max_examples=100, deadline=None, derandomize=True)
@given(x=st.integers(-100, 100), y=st.integers(-100, 100), scale=st.integers(1, 20))
def test_mahalanobis_scaling_property(x, y, scale):
    mats = np.tile(np.array([[4.0, 1.0], [1.0, 2.0]]), (4, 1, 1))
    r = np.array([[x, y]], dtype=float)
    d2 = ellipse.mahalanobis_sq(r, np.array([5.0]), mats)
    scaled = ellipse.mahalanobis_sq(scale * r, np.array([5.0]), mats)
    assert_allclose(scaled, scale**2 * d2, atol=1e-8)


@pytest.mark.parametrize("p", [0.68, 0.9])
def test_gaussian_coverage_with_known_correlated_bin_matrices(p):
    rng = np.random.default_rng(2025)
    mats = np.array([[[1, 0.5], [0.5, 2]], [[4, -1], [-1, 1]], [[2, 1.2], [1.2, 3]], [[5, -2], [-2, 4]]], dtype=float)
    residuals = np.concatenate([rng.multivariate_normal([0, 0], mat, size=5000) for mat in mats])
    ranges = np.repeat([5.0, 15.0, 25.0, 35.0], 5000)
    d2 = ellipse.mahalanobis_sq(residuals, ranges, mats)
    contained = ellipse.inside(d2, ellipse.gaussian_radius_sq(p))
    assert np.mean(contained) == pytest.approx(p, abs=0.01)
    for mask in np.array_split(contained, 4):
        assert np.mean(mask) == pytest.approx(p, abs=0.025)


def _sample_coverage(rng, distribution, n):
    normal = rng.multivariate_normal([0, 0], [[2, 0.7], [0.7, 1]], size=n)
    if distribution == "gaussian":
        return normal
    if distribution == "student_t3":
        return normal / np.sqrt(rng.chisquare(3, size=n)[:, None] / 3)
    if distribution == "mixture":
        return normal * np.where(rng.random(n) < 0.25, 1.0, 0.025)[:, None]
    raise ValueError(distribution)


@pytest.mark.parametrize("distribution", ["gaussian", "student_t3", "mixture"])
def test_independent_conformal_coverage_and_heavy_tails(distribution):
    rng = np.random.default_rng(1947)
    calibration = _sample_coverage(rng, distribution, 60000)
    evaluation = _sample_coverage(rng, distribution, 60000)
    cal_ranges = rng.uniform(0, 40, len(calibration))
    eval_ranges = rng.uniform(0, 40, len(evaluation))
    mats = ellipse.second_moment_by_bin(calibration, cal_ranges)
    cal_d2 = ellipse.mahalanobis_sq(calibration, cal_ranges, mats)
    eval_d2 = ellipse.mahalanobis_sq(evaluation, eval_ranges, mats)
    for p in (0.68, 0.9):
        radius = ellipse.conformal_radius_sq(cal_d2, p)
        assert np.mean(ellipse.inside(eval_d2, radius)) == pytest.approx(p, abs=0.02)
    gaussian_90 = np.mean(ellipse.inside(eval_d2, ellipse.gaussian_radius_sq(0.9)))
    if distribution == "mixture":
        assert gaussian_90 < 0.88


def test_student_t3_true_second_moment_gaussian_coverage_is_above_nominal():
    rng = np.random.default_rng(981)
    residuals = _sample_coverage(rng, "student_t3", 100000)
    true_moment = 3 * np.array([[2, 0.7], [0.7, 1]])
    mats = np.repeat(true_moment[None, :, :], 4, axis=0)
    d2 = ellipse.mahalanobis_sq(residuals, np.zeros(len(residuals)), mats)
    radius = ellipse.gaussian_radius_sq(0.9)
    theoretical = 1 - (1 + radius) ** -1.5
    assert theoretical == pytest.approx(0.9246, abs=0.0001)
    assert np.mean(ellipse.inside(d2, radius)) == pytest.approx(theoretical, abs=0.01)


def test_biased_residuals_conformal_second_moment_vs_centered_covariance():
    rng = np.random.default_rng(41)
    calibration = rng.normal(size=(30000, 2)) + [3, 0]
    evaluation = rng.normal(size=(30000, 2)) + [3, 0]
    cal_range = rng.uniform(0, 40, len(calibration))
    eval_range = rng.uniform(0, 40, len(evaluation))
    mats = ellipse.second_moment_by_bin(calibration, cal_range)
    cal_d2 = ellipse.mahalanobis_sq(calibration, cal_range, mats)
    eval_d2 = ellipse.mahalanobis_sq(evaluation, eval_range, mats)
    for p in (0.68, 0.9):
        radius = ellipse.conformal_radius_sq(cal_d2, p)
        assert np.mean(ellipse.inside(eval_d2, radius)) == pytest.approx(p, abs=0.03)
    centered_cov = np.cov(calibration, rowvar=False)
    centered_mats = np.repeat(centered_cov[None, :, :], 4, axis=0)
    centered_d2 = ellipse.mahalanobis_sq(evaluation, eval_range, centered_mats)
    assert np.mean(ellipse.inside(centered_d2, ellipse.gaussian_radius_sq(0.9))) < 0.75


@pytest.mark.parametrize(
    ("n", "p", "expected"),
    [
        (4, 0.5, 3),
        (4, 0.9, math.inf),
        (9, 0.5, 5),
        (9, 0.9, 9),
        (19, 0.5, 10),
        (19, 0.9, 18),
    ],
)
def test_conformal_finite_sample_order_statistics(n, p, expected):
    distances = np.arange(n, 0, -1, dtype=float)
    assert ellipse.conformal_radius_sq(distances, p) == expected


@pytest.mark.parametrize("p", [-1, 0, 1, 1.1])
def test_conformal_rejects_invalid_probabilities(p):
    with pytest.raises(ValueError):
        ellipse.conformal_radius_sq(np.array([1.0, 2.0]), p)


def test_conformal_rejects_empty_and_inside_is_inclusive():
    with pytest.raises(ValueError):
        ellipse.conformal_radius_sq(np.array([]), 0.5)
    assert_array_equal(ellipse.inside(np.array([0, 1, 2, np.inf]), 1), [True, True, False, False])
    assert_array_equal(ellipse.inside(np.array([0, 1, np.inf]), np.inf), [True, True, True])


@settings(max_examples=100, deadline=None, derandomize=True)
@given(
    distances=st.lists(st.integers(0, 100), min_size=1, max_size=40),
    p1=st.integers(1, 999),
    p2=st.integers(1, 999),
)
def test_conformal_matches_sorted_rank_and_is_monotone(distances, p1, p2):
    values = np.asarray(distances, dtype=float)
    p_low, p_high = sorted((p1 / 1000, p2 / 1000))
    ordered = np.sort(values)
    results = []
    for p in (p_low, p_high):
        rank = math.ceil((len(values) + 1) * p)
        expected = ordered[rank - 1] if rank <= len(values) else math.inf
        result = ellipse.conformal_radius_sq(values, p)
        assert result == expected
        results.append(result)
    assert results[0] <= results[1]


@settings(max_examples=100, deadline=None, derandomize=True)
@given(p=st.floats(min_value=0.001, max_value=0.999, allow_nan=False, allow_infinity=False))
def test_gaussian_radius_formula(p):
    assert ellipse.gaussian_radius_sq(p) == pytest.approx(-2 * math.log1p(-p))


def _angle_difference_mod_pi(a, b):
    return (a - b + math.pi / 2) % math.pi - math.pi / 2


@pytest.mark.parametrize(
    ("mat", "r2", "expected_axes", "expected_angle"),
    [
        (np.diag([9.0, 4.0]), 4.0, (6.0, 4.0), 0.0),
        (np.diag([4.0, 9.0]), 4.0, (6.0, 4.0), -math.pi / 2),
    ],
)
def test_semi_axes_and_area_diagonal(mat, r2, expected_axes, expected_angle):
    major, minor, angle = ellipse.semi_axes(mat, r2)
    assert_allclose([major, minor], expected_axes)
    assert -math.pi / 2 <= angle < math.pi / 2
    assert _angle_difference_mod_pi(angle, expected_angle) == pytest.approx(0, abs=1e-12)
    assert ellipse.area(mat, r2) == pytest.approx(math.pi * major * minor)


@settings(max_examples=100, deadline=None, derandomize=True)
@given(degrees=st.integers(-360, 360), major_var=st.integers(2, 20), r2=st.integers(1, 20))
def test_rotated_semi_axes_and_area(degrees, major_var, r2):
    angle = math.radians(degrees)
    rot = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    mat = rot @ np.diag([major_var, 1]) @ rot.T
    major, minor, actual_angle = ellipse.semi_axes(mat, r2)
    assert_allclose([major, minor], [math.sqrt(major_var * r2), math.sqrt(r2)], atol=1e-10)
    assert -math.pi / 2 <= actual_angle < math.pi / 2
    assert _angle_difference_mod_pi(actual_angle, angle) == pytest.approx(0, abs=1e-10)
    assert ellipse.area(mat, r2) == pytest.approx(math.pi * r2 * math.sqrt(major_var))


@pytest.mark.parametrize("outer", [1, 2])
def test_nested_oof_masks_no_leakage_and_missing_labels(outer):
    folds = np.array([0, 3, 1, 0, 4, 3, 1, 4, 0])
    residuals = np.column_stack((np.arange(len(folds)), -np.arange(len(folds)) - 1))
    calls = []

    def fit_predict(*, train_mask, test_mask):
        train_mask = np.asarray(train_mask)
        test_mask = np.asarray(test_mask)
        assert train_mask.dtype == bool and test_mask.dtype == bool
        assert train_mask.shape == test_mask.shape == folds.shape
        tested_folds = np.unique(folds[test_mask])
        assert len(tested_folds) == 1
        inner = tested_folds[0]
        assert inner != outer
        assert_array_equal(test_mask, folds == inner)
        assert_array_equal(train_mask, (folds != outer) & (folds != inner))
        calls.append(test_mask.copy())
        return residuals[test_mask]

    actual = np.asarray(ellipse.nested_oof_residuals(folds, outer, fit_predict))
    assert actual.shape == residuals.shape
    assert len(calls) == len(set(folds) - {outer})
    assert_array_equal(np.sum(calls, axis=0), (folds != outer).astype(int))
    assert_allclose(actual[folds != outer], residuals[folds != outer])
    assert np.isnan(actual[folds == outer]).all()


def _polygon_area(points):
    return abs(np.dot(points[:, 0], np.roll(points[:, 1], -1)) - np.dot(points[:, 1], np.roll(points[:, 0], -1))) / 2


def test_outline_metric_rotation_and_area_scaling():
    center = np.array([10.0, -7.0])
    bearing = np.array([0.6, 0.8])
    mat = np.array([[4.0, 1.2], [1.2, 2.0]])
    r2 = 3.5
    n = 512
    areas = []
    for scale in (1.0, 2.5):
        points = np.asarray(ellipse.outline(center, bearing, mat, r2, n_points=n, scale=scale))
        assert points.shape == (n, 2)
        delta_tf = ellipse.to_throw_frame(points - center, np.tile(bearing, (n, 1)))
        d2 = np.einsum("ni,ni->n", delta_tf, np.linalg.solve(mat, delta_tf.T).T)
        assert_allclose(d2, r2 * scale**2, rtol=1e-10, atol=1e-10)
        poly_area = _polygon_area(points)
        assert poly_area == pytest.approx(ellipse.area(mat, r2) * scale**2, rel=5e-5)
        areas.append(poly_area)
    assert areas[1] == pytest.approx(areas[0] * 2.5**2, rel=1e-10)
