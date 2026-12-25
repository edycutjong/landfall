"""Synthetic tests for the scoring API."""

import hashlib

import numpy as np
import pytest

from model import scoring


def _reference_bootstrap(values, groups, stat, n_boot, seed, level):
    unique = sorted(set(groups))
    rng = np.random.default_rng(seed)
    values = np.asarray(values)
    samples = []
    for _ in range(n_boot):
        drawn = rng.choice(unique, len(unique), replace=True)
        indices = [i for group in drawn for i, original in enumerate(groups) if original == group]
        samples.append(stat(values[indices]))
    return np.percentile(samples, [(1 - level) * 50, (1 + level) * 50])


def test_fold_of_uses_sha256_rank_of_unique_groups():
    groups = ["delta", "alpha", "beta", "delta", "gamma", "epsilon", "zeta", "eta"]
    for seed, k in [(20261225, 5), (37, 3), (0, 1)]:
        ranked = sorted(set(groups), key=lambda group: hashlib.sha256(f"{seed}:{group}".encode()).hexdigest())
        expected = [ranked.index(group) % k for group in groups]
        np.testing.assert_array_equal(scoring.fold_of(groups, k, seed), expected)
        np.testing.assert_array_equal(scoring.fold_of(groups[::-1], k, seed), expected[::-1])
    assert scoring.SEED == 20261225
    assert len(scoring.fold_of([])) == 0
    with pytest.raises(ValueError):
        scoring.fold_of(groups, 0)


def test_mixed_tuple_groups_and_hash_string_ties_are_distinct_and_order_independent():
    groups = [1, "1", (1,), ("1",), "other", 1, (1,), "1"]
    # 1 and "1" have identical hash inputs but remain distinct groups.
    forward = scoring.fold_of(groups, k=8)
    backward = scoring.fold_of(groups[::-1], k=8)[::-1]
    np.testing.assert_array_equal(forward, backward)
    assert forward[0] != forward[1]
    assert forward[0] == forward[5]
    assert forward[2] == forward[6]
    assert len(set(forward)) == 5


def test_equal_groups_with_different_strings_remain_order_independent():
    groups = [1, True, 2, 3, 4, 5, 6, 7]
    folds = scoring.fold_of(groups)
    assert folds[0] == folds[1]
    np.testing.assert_array_equal(folds, scoring.fold_of(groups[::-1])[::-1])


def test_same_type_and_repr_ties_and_unhashable_group_equality():
    class Label:
        def __str__(self):
            return "same"

        def __repr__(self):
            return "same"

    first, second = Label(), Label()
    groups = [first, second, first, [1, 2], [1, 2]]
    folds = scoring.fold_of(groups, k=5)
    np.testing.assert_array_equal(folds, scoring.fold_of(groups[::-1], k=5)[::-1])
    assert folds[0] == folds[2] and folds[3] == folds[4]
    assert len(set(folds)) == 3
    assert scoring.cluster_bootstrap([1, 5], [[1, 2], [1, 2]], n_boot=10) == (3, 3)


def test_errors_are_horizontal_centimetres_converted_to_metres():
    pred = [[300, 400], [-100, 200], [50, 50]]
    proxy = [[0, 0], [200, -200], [50, 50]]
    np.testing.assert_allclose(scoring.errors_m(pred, proxy), [5, 5, 0])
    np.testing.assert_array_equal(scoring.errors_m(np.empty((0, 2)), np.empty((0, 2))), [])
    with pytest.raises(ValueError):
        scoring.errors_m([[1, 2]], [[1, 2], [3, 4]])


def test_summary_inclusive_thresholds_and_rounding():
    assert scoring.summarize([0, 3, 3.0001, 6, 6.0001, 10, 11]) == {
        "n": 7, "median_m": 6.0, "p80_m": 9.2, "within_3m": 0.286, "within_6m": 0.571,
    }
    assert scoring.summarize([1.2344, 1.2354]) == {
        "n": 2, "median_m": 1.235, "p80_m": 1.235, "within_3m": 1.0, "within_6m": 1.0,
    }
    assert scoring.summarize([]) == {
        "n": 0, "median_m": None, "p80_m": None, "within_3m": None, "within_6m": None,
    }
    assert all(isinstance(value, float) for key, value in scoring.summarize([0]).items() if key != "n")


def test_range_boundaries_and_constant():
    assert scoring.RANGE_BINS == ((0, 10), (10, 20), (20, 30), (30, float("inf")))
    np.testing.assert_array_equal(
        scoring.range_bin_labels([0, 9.999, 10, 19.999, 20, 29.999, 30, 99]),
        ["<10", "<10", "10-20", "10-20", "20-30", "20-30", ">=30", ">=30"],
    )
    assert len(scoring.range_bin_labels([])) == 0


def test_cluster_bootstrap_matches_reference_with_unequal_groups():
    values = [0, 0, 0, 0, 10, 20, 20]
    groups = ["a", "a", "a", "a", "b", "c", "c"]
    expected = _reference_bootstrap(values, groups, np.mean, 137, 7, 0.8)
    actual = scoring.cluster_bootstrap(values, groups, np.mean, 137, 7, 0.8)
    assert actual == pytest.approx(expected)
    assert actual == scoring.cluster_bootstrap(values, groups, np.mean, 137, 7, 0.8)
    assert scoring.cluster_bootstrap(values, groups, np.mean, 137, 8, 0.8) == pytest.approx(
        _reference_bootstrap(values, groups, np.mean, 137, 8, 0.8),
    )
    assert scoring.cluster_bootstrap(values, groups, np.mean, 1, 7) != scoring.cluster_bootstrap(
        values, groups, np.mean, 1, 8,
    )


def test_cluster_bootstrap_preserves_duplicate_group_draws():
    seen = []

    def record(values):
        seen.append(values.tolist())
        return np.mean(values)

    scoring.cluster_bootstrap([1, 2, 10], ["a", "a", "b"], record, 20, 5)
    rng = np.random.default_rng(5)
    expected = []
    for _ in range(20):
        draw = rng.choice(["a", "b"], 2, replace=True)
        expected.append([value for group in draw for value in ({"a": [1, 2], "b": [10]}[group])])
    assert seen == expected
    assert [1, 2, 1, 2] in seen


def test_fewer_clusters_gives_wider_interval_for_same_values():
    values = np.repeat(np.arange(20, dtype=float), 10)
    many = scoring.cluster_bootstrap(values, np.arange(200), n_boot=1000)
    few = scoring.cluster_bootstrap(values, np.repeat(np.arange(20), 10), n_boot=1000)
    assert many[0] <= np.median(values) <= many[1]
    assert few[0] <= np.median(values) <= few[1]
    assert few[1] - few[0] > many[1] - many[0]


def test_bootstrap_handles_mixed_and_tuple_groups_without_coercion():
    values = [1, 5, 3, 9, 2, 6]
    groups = [1, "1", (1,), 1, "1", (1,)]
    interval = scoring.cluster_bootstrap(values, groups, np.mean, 200, 17)
    assert interval == scoring.cluster_bootstrap(values, groups, np.mean, 200, 17)
    assert interval[0] < np.mean(values) < interval[1]
    assert scoring.cluster_bootstrap([1, 5], [(1, 2), (1, 2)], n_boot=10) == (3, 3)
    seen = []
    scoring.cluster_bootstrap(values, groups, lambda x: seen.append(x.tolist()) or np.mean(x), 200, 17)
    assert [1, 9] * 3 in seen
    assert [5, 2] * 3 in seen
    assert [3, 6] * 3 in seen


def test_paired_difference_uses_same_rows_and_difference_of_medians():
    a = np.array([0, 0, 10, 10, 20, 20, 20])
    b = np.array([3, 10, 4, 20, 12, 14, 11])
    groups = ["a", "a", "b", "b", "c", "c", "c"]
    expected = _reference_bootstrap(
        np.column_stack((a, b)), groups, lambda x: np.median(x[:, 0]) - np.median(x[:, 1]), 137, 17, 0.8,
    )
    result = scoring.paired_diff_bootstrap(a, b, groups, 137, 17, 0.8)
    assert result == {"point": -1.0, "lo": pytest.approx(expected[0]), "hi": pytest.approx(expected[1])}
    assert scoring.paired_diff_bootstrap(a, a + 2, groups, 100, 9) == {"point": -2, "lo": -2, "hi": -2}
    assert scoring.paired_diff_bootstrap(a + 2, a, groups, 100, 9) == {"point": 2, "lo": 2, "hi": 2}
    assert scoring.paired_diff_bootstrap([0, 1, 100], [0, 100, 101], ["a", "b", "c"], 20)["point"] == -99


def test_empty_bootstraps_produce_nan():
    assert all(np.isnan(x) for x in scoring.cluster_bootstrap([], []))
    result = scoring.paired_diff_bootstrap([], [], [])
    assert set(result) == {"point", "lo", "hi"}
    assert all(np.isnan(value) for value in result.values())


def test_bootstrap_default_resamples_and_invalid_alignment():
    seen = []
    assert scoring.cluster_bootstrap([1], ["a"], lambda x: seen.append(x) or np.median(x)) == (1, 1)
    assert len(seen) == 2000
    with pytest.raises(ValueError):
        scoring.cluster_bootstrap([1, 2], ["a"])
    with pytest.raises(ValueError):
        scoring.paired_diff_bootstrap([1], [1, 2], ["a"])
    with pytest.raises(ValueError):
        scoring.cluster_bootstrap([1], ["a"], n_boot=0)
    with pytest.raises(ValueError):
        scoring.cluster_bootstrap([1], ["a"], level=1.1)
