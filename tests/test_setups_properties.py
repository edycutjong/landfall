"""Synthetic property tests for team-blind spots and round-cover plans."""

import math

import numpy as np
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from model import setups as S


@st.composite
def cast_cases(draw):
    anchors = draw(st.lists(st.tuples(st.integers(-19000, 19000), st.integers(-19000, 19000)), min_size=1, max_size=4))
    offset = st.one_of(st.integers(-5, 5), st.integers(-500, 500))
    cast = st.tuples(st.sampled_from(anchors), offset, offset, st.integers(0, 5))
    casts = [(x + dx, y + dy, rnd) for (x, y), dx, dy, rnd in draw(st.lists(cast, max_size=35))]
    radius = draw(st.one_of(st.sampled_from([0, 1, 5, 10, 250, 500, 1000]), st.integers(0, 1000)))
    return casts, radius, draw(st.integers(1, 6)), draw(st.integers(1, 5))


@st.composite
def assignment_cases(draw):
    point = st.tuples(st.integers(-20000, 20000), st.integers(-20000, 20000))
    centres = draw(st.lists(point, max_size=8))
    # Include exact centres and nearby points as well as arbitrary points.
    if centres:
        centre_point = st.sampled_from(centres)
        near = st.tuples(centre_point, st.integers(-500, 500), st.integers(-500, 500)).map(
            lambda v: (max(-20000, min(20000, v[0][0] + v[1])), max(-20000, min(20000, v[0][1] + v[2])))
        )
        point = st.one_of(point, centre_point, near)
    return draw(st.lists(point, max_size=25)), centres, draw(st.integers(0, 1000))


round_sets = st.lists(st.sets(st.integers(0, 7), max_size=8), max_size=15).map(
    lambda rounds: dict(enumerate(rounds))
)
weights = st.dictionaries(st.integers(0, 7), st.integers(0, 10), max_size=8)
target = st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False)


def as_xy(points):
    return np.asarray(points, dtype=float).reshape(-1, 2)


def count_covered(rs, plan):
    return sum(bool(spots.intersection(plan)) for spots in rs.values())


@settings(max_examples=150, deadline=None)
@given(case=cast_cases())
@example(case=([(0, 0, 0), (3, 4, 1), (0, 0, 2), (20, 0, 0)], 5, 3, 3))
def test_find_spots_membership_and_determinism(case):
    """Spots have valid members, input centres, and deterministic labels."""
    casts, radius, min_casts, min_rounds = case
    xy = as_xy([(x, y) for x, y, _ in casts])
    rounds = [rnd for _, _, rnd in casts]
    kwargs = dict(r_cm=radius, min_casts=min_casts, min_rounds=min_rounds)
    centres, labels = S.find_spots(xy, rounds, **kwargs)
    centres_again, labels_again = S.find_spots(xy, rounds, **kwargs)

    assert centres.shape == (len(centres), 2)
    assert labels.shape == (len(casts),)
    assert np.array_equal(centres, centres_again)
    assert np.array_equal(labels, labels_again)
    assert all(-1 <= label < len(centres) for label in labels)
    for spot, centre in enumerate(centres):
        members = np.flatnonzero(labels == spot)
        assert any(np.array_equal(centre, point) for point in xy)
        assert len(members) >= min_casts
        assert len({rounds[i] for i in members}) >= min_rounds
        assert all(np.linalg.norm(xy[i] - centre) <= radius for i in members)


@settings(max_examples=150, deadline=None)
@given(case=cast_cases())
@example(case=([(0, 0, 0)] * 3 + [(1, 0, 0)] * 3 + [(-1, 0, 0), (-2, 0, 1), (-2, 0, 2)], 1, 3, 3))
def test_find_spots_unlabelled_seeds_are_maximal(case):
    """No remaining cast can seed a qualifying disc of unlabelled casts."""
    casts, radius, min_casts, min_rounds = case
    xy = as_xy([(x, y) for x, y, _ in casts])
    rounds = [rnd for _, _, rnd in casts]
    _, labels = S.find_spots(xy, rounds, r_cm=radius, min_casts=min_casts, min_rounds=min_rounds)
    free = np.flatnonzero(labels == -1)
    # A skipped seed can never become eligible: removing casts cannot add distinct rounds.
    for seed in free:
        members = [i for i in free if np.linalg.norm(xy[i] - xy[seed]) <= radius]
        assert len(members) < min_casts or len({rounds[i] for i in members}) < min_rounds


@settings(max_examples=150, deadline=None)
@given(case=assignment_cases())
@example(case=([(3, 4), (-3, -4), (3, 0), (30, 0)], [(0, 0), (6, 0)], 5))
def test_assign_spots_nearest_within_radius(case):
    """Assignments select a nearest centre within the radius, or none."""
    points, centres, radius = case
    xy, centres = as_xy(points), as_xy(centres)
    labels = S.assign_spots(xy, centres, r_cm=radius)
    assert labels.shape == (len(xy),)
    for point, label in zip(xy, labels, strict=True):
        assert -1 <= label < len(centres)
        distances = np.linalg.norm(centres - point, axis=1)
        if not len(distances) or np.min(distances) > radius:
            assert label == -1
        else:
            assert label >= 0
            assert distances[label] == np.min(distances)
            assert distances[label] <= radius


@settings(max_examples=150, deadline=None)
@given(rs=round_sets, spot_weight=weights, t1=target, t2=target, k_max=st.integers(0, 8))
def test_greedy_cover_stopping_and_monotonicity(rs, spot_weight, t1, t2, k_max):
    """Greedy plans stop only for the target, cap, or lack of gain."""
    low, high = sorted((t1, t2))
    plan = S.greedy_cover(rs, target=low, k_max=k_max, spot_weight=spot_weight)
    high_plan = S.greedy_cover(rs, target=high, k_max=k_max, spot_weight=spot_weight)
    available = set().union(*rs.values())
    assert len(plan) == len(set(plan))
    assert len(plan) <= k_max
    assert set(plan) <= available
    n_covered = count_covered(rs, plan)
    assert not rs or n_covered / len(rs) >= low or len(plan) == k_max or all(
        count_covered(rs, [*plan, spot]) == n_covered for spot in available - set(plan)
    )
    assert n_covered <= count_covered(rs, high_plan)

    # Verify each actual choice, including the documented tie-breaks.
    prefix = []
    for chosen in plan:
        gains = {spot: count_covered(rs, [*prefix, spot]) - count_covered(rs, prefix) for spot in available - set(prefix)}
        assert gains[chosen] > 0
        assert chosen == min(gains, key=lambda spot: (-gains[spot], -spot_weight.get(spot, 0), spot))
        prefix.append(chosen)


@settings(max_examples=150, deadline=None)
@given(rs=round_sets, spot_weight=weights, k=st.integers(0, 10))
@example(rs={0: {1, 2, 3}, 1: {1, 2}}, spot_weight={1: 1, 2: 2, 3: 3}, k=5)
def test_greedy_cover_fixed_length_and_first_choice(rs, spot_weight, k):
    """Fixed plans have the requested available length and a maximal first gain."""
    plan = S.greedy_cover(rs, k_fixed=k, spot_weight=spot_weight)
    available = set().union(*rs.values())
    assert len(plan) == min(k, len(available))
    assert len(plan) == len(set(plan))
    assert set(plan) <= available
    if plan:
        assert count_covered(rs, [plan[0]]) == max(count_covered(rs, [spot]) for spot in available)
    prefix = []
    for chosen in plan:
        gains = {spot: count_covered(rs, [*prefix, spot]) - count_covered(rs, prefix) for spot in available - set(prefix)}
        assert chosen == min(gains, key=lambda spot: (-gains[spot], -spot_weight.get(spot, 0), spot))
        prefix.append(chosen)


@settings(max_examples=150, deadline=None)
@given(rs=round_sets, plan=st.lists(st.integers(0, 10), max_size=12))
def test_covered_equals_sum_of_hits(rs, plan):
    """The covered count equals the number of per-round hits."""
    hits = S.hits(rs, plan)
    assert hits.keys() == rs.keys()
    assert all(hits[rnd] == bool(spots.intersection(plan)) for rnd, spots in rs.items())
    assert S.covered(rs, plan) == sum(hits.values()) == count_covered(rs, plan)


@st.composite
def ladder_cases(draw):
    k = draw(st.integers(0, 6))
    centre = st.tuples(st.integers(-20000, 20000), st.integers(-20000, 20000))
    centres = draw(st.lists(centre, min_size=k, max_size=k))
    spreads = draw(st.lists(st.integers(0, 20000), min_size=k, max_size=k))
    # Powers of two scale these bounded integer inputs exactly in binary floating point.
    factor = 2.0 ** draw(st.integers(-10, 10))
    return k, centres, spreads, factor


@settings(max_examples=150, deadline=None)
@given(case=ladder_cases())
@example(case=(2, [(0, 0), (600, 800)], [500, 10], 8.0))
def test_ladder_categories_and_scale_invariance(case):
    """The wording category is valid, empty exactly at zero, and scale invariant."""
    k, centres, spreads, factor = case
    centres = as_xy(centres)
    result = S.ladder(k, centres, spreads)
    assert result in {"spots", "one_area", "none"}
    assert (result == "none") == (k == 0)
    if 1 <= k <= 3:
        separated = all(
            np.linalg.norm(centres[a] - centres[b]) > 2 * max(spreads[a], spreads[b])
            for a in range(k) for b in range(a + 1, k)
        )
        assert result == ("spots" if separated else "one_area")
    elif k > 3:
        assert result == "one_area"
    assert S.ladder(k, centres * factor, np.asarray(spreads) * factor) == result


vector = st.tuples(st.integers(-1000, 1000), st.integers(-1000, 1000)).filter(lambda v: v != (0, 0))


@settings(max_examples=150, deadline=None)
@given(bearings=st.lists(vector, min_size=1, max_size=20), degrees=st.integers(-360, 360))
def test_aim_spread_rotation_invariant(bearings, degrees):
    """A common rotation leaves circular standard deviation unchanged."""
    angle = math.radians(degrees)
    rotation = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    b = as_xy(bearings)
    assert S.aim_spread_deg(b @ rotation.T) == pytest.approx(S.aim_spread_deg(b), abs=3e-6)


@pytest.mark.xfail(strict=True, reason="Identical bearings can produce a nonzero spread above 1e-6 degrees")
@settings(max_examples=150, deadline=None)
@given(bearing=vector, count=st.integers(1, 30))
@example(bearing=(320, 916), count=18)
def test_aim_spread_identical_bearings_are_zero(bearing, count):
    """Identical bearings have zero circular spread to within 1e-6 degrees."""
    assert S.aim_spread_deg(np.tile(bearing, (count, 1))) == pytest.approx(0, abs=1e-6)


@settings(max_examples=150, deadline=None)
@given(bearings=st.lists(vector, min_size=1, max_size=20))
def test_aim_spread_is_nonnegative(bearings):
    """Circular standard deviation is non-negative for nonempty bearings."""
    assert S.aim_spread_deg(as_xy(bearings)) >= 0
