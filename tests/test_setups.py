"""Setups step (docs/SETUPS.md) on synthetic data only: spots, greedy cover, ladder, held-out test, bootstrap."""

from __future__ import annotations

import math

import numpy as np
import pytest

from model import scoring
from model import setups as S
from scripts import setups as run


def _disc(rng, centre, n, sd=60.0):
    return rng.normal(centre, sd, size=(n, 2))


def test_find_spots_two_clusters_and_noise():
    rng = np.random.default_rng(0)
    a = _disc(rng, (0, 0), 30)
    b = _disc(rng, (2000, 0), 20)
    noise = rng.uniform(5000, 50000, size=(10, 2))
    xy = np.vstack((a, b, noise))
    rounds = list(range(len(xy)))
    centres, lab = S.find_spots(xy, rounds)
    assert len(centres) == 2
    assert (lab[:30] == 0).all() and (lab[30:50] == 1).all() and (lab[50:] == -1).all()


def test_find_spots_needs_distinct_rounds():
    rng = np.random.default_rng(1)
    xy = _disc(rng, (0, 0), 12)
    assert len(S.find_spots(xy, [1, 2] * 6)[0]) == 0           # 12 casts but only 2 rounds: not a spot
    assert len(S.find_spots(xy, [1, 2, 3] * 4)[0]) == 1


def test_find_spots_empty_and_length_mismatch():
    c, lab = S.find_spots(np.empty((0, 2)), [])
    assert c.shape == (0, 2) and lab.shape == (0,)
    with pytest.raises(ValueError):
        S.find_spots(np.zeros((3, 2)), [1, 2])


def test_find_spots_is_order_deterministic():
    rng = np.random.default_rng(2)
    xy = np.vstack((_disc(rng, (0, 0), 25), _disc(rng, (900, 0), 25)))
    r = list(range(50))
    c1, l1 = S.find_spots(xy, r)
    c2, l2 = S.find_spots(xy, r)
    assert np.array_equal(c1, c2) and np.array_equal(l1, l2)


def test_assign_spots_radius():
    centres = np.array([[0.0, 0.0], [1000.0, 0.0]])
    lab = S.assign_spots(np.array([[10.0, 0.0], [990.0, 5.0], [500.0, 0.0]]), centres)
    assert lab.tolist() == [0, 1, -1]
    assert S.assign_spots(np.array([[0.0, 0.0]]), np.empty((0, 2))).tolist() == [-1]


def test_greedy_cover_target_and_kmax():
    rs = {1: {0}, 2: {0}, 3: {0}, 4: {1}, 5: {2}, 6: {3}, 7: set()}
    plan = S.greedy_cover(rs, target=0.5)
    assert plan == [0, 1]          # 3/7 < 0.5 after spot 0, 4/7 >= 0.5 after spot 1 (tie broken by lower index)
    assert len(S.greedy_cover(rs, target=1.0)) == S.K_MAX
    assert S.covered(rs, plan) == 4


def test_greedy_cover_tie_uses_weight_and_k_fixed_pads():
    rs = {1: {5}, 2: {7}}
    assert S.greedy_cover(rs, k_fixed=1, spot_weight={7: 10, 5: 1}) == [7]
    assert S.greedy_cover({1: {5}, 2: {5}}, k_fixed=2, spot_weight={5: 3}) == [5]   # only one spot exists
    assert S.greedy_cover({}, k_fixed=2) == []


def test_aim_spread_and_spread():
    same = np.tile([[1.0, 0.0]], (10, 1))
    assert S.aim_spread_deg(same) == pytest.approx(0.0, abs=1e-3)
    ang = np.radians([-10, 10])
    wide = np.column_stack((np.cos(ang), np.sin(ang)))
    assert 9 < S.aim_spread_deg(wide) < 11
    assert math.isnan(S.aim_spread_deg(np.empty((0, 2))))
    assert S.spread_cm(np.array([[3.0, 4.0], [-3.0, -4.0]]), np.zeros(2)) == pytest.approx(5.0)


def test_ladder():
    c = np.array([[0.0, 0.0], [1000.0, 0.0]])
    assert S.ladder(2, c, [100.0, 100.0]) == "spots"
    assert S.ladder(2, c, [600.0, 100.0]) == "one_area"       # 1000 <= 2 x 600
    assert S.ladder(0, np.empty((0, 2)), []) == "none"
    assert S.ladder(4, np.zeros((4, 2)), [1] * 4) == "one_area"


def test_series_bootstrap_matches_point_and_brackets():
    rng = np.random.default_rng(3)
    ser = np.repeat(np.arange(40), 5)
    a = (rng.random(200) < 0.7).astype(float)
    b = (rng.random(200) < 0.4).astype(float)
    out = run.series_bootstrap(np.column_stack((a, b)), ser, n_boot=500, diffs=((0, 1),))
    assert out["point"][0] == pytest.approx(a.mean())
    lo, hi = out["ci"][0]
    assert lo < a.mean() < hi
    d = out["diff"][0]
    assert d["lo"] < d["point"] < d["hi"] and d["lo"] > 0
    # same resampling scheme as scoring.cluster_bootstrap: intervals agree closely
    lo2, hi2 = scoring.cluster_bootstrap(a, ser, np.mean, n_boot=2000)
    assert abs(lo - lo2) < 0.05 and abs(hi - hi2) < 0.05


def _synthetic_scope(habit: bool, n_teams: int = 6, n_series: int = 10, rounds_per: int = 4, seed: int = 7):
    """Each team throws from a few league spots; with ``habit`` each team prefers its OWN spot."""
    rng = np.random.default_rng(seed)
    spots = np.array([[i * 1500.0, 0.0] for i in range(n_teams + 2)])
    cols = {k: [] for k in ("series_row", "game_id", "round_seq", "team_id", "ox", "oy")}
    for t in range(n_teams):
        for s in range(n_series):
            sr = t * 100 + s
            for r in range(rounds_per):
                if habit:
                    sp = t if rng.random() < 0.8 else rng.integers(len(spots))
                else:
                    sp = rng.integers(len(spots))
                x, y = rng.normal(spots[sp], 50.0)
                cols["series_row"].append(sr)
                cols["game_id"].append(f"g{sr}")
                cols["round_seq"].append(r)
                cols["team_id"].append(f"T{t}")
                cols["ox"].append(x)
                cols["oy"].append(y)
    d = {k: np.array(v, dtype=object if k in ("game_id", "team_id") else float) for k, v in cols.items()}
    d["series_row"] = d["series_row"].astype(int)
    d["round_seq"] = d["round_seq"].astype(int)
    fm = run.fold_map(d["series_row"])
    folds = np.array([fm[int(s)] for s in d["series_row"]])
    return d, folds


def test_evaluate_scope_detects_team_habit():
    d, folds = _synthetic_scope(habit=True)
    rows = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1)
    s = run.summarise(rows, 6, 500)
    assert s["hit_team"]["rate"] > s["hit_league"]["rate"]
    assert s["supported"] is True


def test_evaluate_scope_no_habit_not_supported():
    d, folds = _synthetic_scope(habit=False)
    rows = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1)
    s = run.summarise(rows, 6, 500)
    assert s["supported"] is False


def test_evaluate_scope_tests_each_round_once():
    d, folds = _synthetic_scope(habit=True)
    rows = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1)
    keys = [(r[0], r[1].split("|")[0]) for r in rows]
    n_rounds = len({(s, t, rs) for s, t, rs in zip(d["series_row"], d["team_id"], d["round_seq"], strict=True)})
    assert len(rows) <= n_rounds and len(keys) == len(rows)


def test_summarise_empty():
    assert run.summarise([], 0, 10) == {"n_team_scopes": 0, "n_test_rounds": 0, "supported": None}


def test_unmask_nulls_become_nan_not_sentinel():
    v = np.ma.masked_array([1.0, 2.0], mask=[False, True])
    out = run._unmask(v)
    assert out[0] == 1.0 and math.isnan(out[1])
    s = np.ma.masked_array(np.array(["a", "b"], dtype=object), mask=[False, True])
    assert run._unmask(s).tolist() == ["a", None]


def test_spot_aim_spread_needs_three_rounds():
    """A one- or two-round spot has no aim spread, so it can never be called a lineup (SETUPS.md addendum A)."""
    one = np.array([[1.0, 0.0]])
    assert S.spot_aim_spread(one, 1) is None
    assert S.spot_aim_spread(np.tile([1.0, 0.0], (2, 1)), 2) is None
    assert not S.is_lineup(S.spot_aim_spread(one, 1))
    tight = np.array([[1.0, 0.0], [1.0, 0.01], [1.0, -0.01]])
    assert S.spot_aim_spread(tight, 3) < 1.0
    assert S.is_lineup(S.spot_aim_spread(tight, 3))
    wide = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.2]])
    assert not S.is_lineup(S.spot_aim_spread(wide, 3))


def test_aim_spread_identical_bearings_exact_zero():
    """Rounding noise for identical bearings is clamped to exactly 0 (the case Junie J3 found)."""
    assert S.aim_spread_deg(np.tile([320.0, 916.0], (18, 1))) == 0.0


def test_league_scope_tests_each_unit_once_and_finds_a_common_spot():
    """Held-out league plan: every (team, round) unit is tested exactly once; with no team habit, everyone throwing
    from the same few spots gives a high league hit rate (addendum A)."""
    d, folds = _synthetic_scope(habit=False)
    idx = np.arange(len(d["ox"]))
    rows, fold_rows = run.evaluate_league_scope(d, idx, folds)
    n_units = len(set(zip(d["team_id"].tolist(), d["series_row"].tolist(), d["round_seq"].tolist(), strict=True)))
    assert len(rows) == n_units
    assert 1 <= len(fold_rows) <= run.N_FOLDS
    assert all(1 <= k <= S.K_MAX and 0 <= c <= n for k, c, n in fold_rows)
    # 8 equally likely spots, plan of <= 3: held-out hit rate near 3/8, well above 0
    hit = float(np.mean([h for _, h in rows]))
    assert 0.2 < hit < 0.6


def test_league_scope_scattered_casts_never_hit():
    """Casts too scattered to form any spot: no plan, every held-out unit is a miss (no free hits)."""
    d, folds = _synthetic_scope(habit=False)
    rng = np.random.default_rng(3)
    d["ox"] = rng.uniform(-1e6, 1e6, len(d["ox"]))
    d["oy"] = rng.uniform(-1e6, 1e6, len(d["oy"]))
    rows, fold_rows = run.evaluate_league_scope(d, np.arange(len(d["ox"])), folds)
    assert rows and all(h == 0.0 for _, h in rows)
    assert all(k == 0 and c == 0 for k, c, _ in fold_rows)


def test_run_league_pools_and_reports_scopes():
    """run_league pools over scopes, gives a per-scope record for each, and lists only scopes with >= 30 units."""
    d, folds = _synthetic_scope(habit=False)
    n = len(d["ox"])
    d["ability"] = np.array(["shock-bolt"] * n, dtype=object)
    d["post_plant"] = np.zeros(n, dtype=bool)
    d["map"] = np.array(["m1"] * n, dtype=object)
    d["side"] = np.array(["attacker"] * n, dtype=object)
    scopes = run.scope_index(d, {"shock-bolt"})
    out, per = run.run_league(d, scopes, folds, ["shock-bolt"], n_boot=200)
    s = out["shock-bolt"]["pre"]
    assert s["n_test_units"] == per[("shock-bolt", "pre", "m1", "attacker")]["n_test_units"]
    assert s["scopes_ge30"] == 1 and s["hit"]["ci"][0] <= s["hit"]["rate"] <= s["hit"]["ci"][1]
    assert "post" not in out["shock-bolt"]


def test_greedy_cover_k_fixed_pads_from_the_scope_pool():
    """'Forced to the same K' (SETUPS.md errata): a one-spot team asked for K=3 gets 3 spots when the scope has them,
    padded by weight from the scope's list; without pad_from it can only return its own spot."""
    rs = {"r1": {0}, "r2": {0}}
    w = {0: 9, 1: 5, 2: 7, 3: 1}
    assert S.greedy_cover(rs, k_fixed=3, spot_weight=w) == [0]
    assert S.greedy_cover(rs, k_fixed=3, spot_weight=w, pad_from=w) == [0, 2, 1]


def test_league_fold_plan_ignores_its_test_fold():
    """Held-out integrity: moving every cast of fold k far away changes nothing that fold k's plan was learned from,
    so fold k's training summary (K, covered, units) is identical."""
    d, folds = _synthetic_scope(habit=False)
    idx = np.arange(len(d["ox"]))
    _, before = run.evaluate_league_scope(d, idx, folds)
    k = int(folds[0])
    order = [kk for kk in range(run.N_FOLDS) if (folds == kk).any() and (folds != kk).any()]
    d2 = {key: v.copy() for key, v in d.items()}
    d2["ox"][folds == k] += 5e6
    _, after = run.evaluate_league_scope(d2, idx, folds)
    assert after[order.index(k)] == before[order.index(k)]


def _spy_find_spots(monkeypatch):
    seen = []
    real = S.find_spots

    def spy(xy, rounds, **kw):
        seen.append({tuple(map(float, row)) for row in np.asarray(xy)})
        return real(xy, rounds, **kw)

    monkeypatch.setattr(S, "find_spots", spy)
    return seen


def _train_sets_by_fold(d, folds):
    xy = np.column_stack((d["ox"], d["oy"]))
    out = []
    for k in range(run.N_FOLDS):
        if (folds == k).any() and (folds != k).any():
            out.append(({tuple(map(float, r)) for r in xy[folds != k]}, {tuple(map(float, r)) for r in xy[folds == k]}))
    return out


def test_spots_never_see_the_test_fold(monkeypatch):
    """Spy on find_spots in both evaluators: each fold's spots are learned from exactly its training casts, and no
    test-fold cast reaches them (catches any change that clusters train + test together)."""
    d, folds = _synthetic_scope(habit=True)
    idx = np.arange(len(d["ox"]))
    expected = _train_sets_by_fold(d, folds)
    for evaluate in (lambda: run.evaluate_scope(d, idx, folds, r_cm=250.0, target=0.8, seed=1),
                     lambda: run.evaluate_league_scope(d, idx, folds)):
        seen = _spy_find_spots(monkeypatch)
        evaluate()
        monkeypatch.undo()
        assert len(seen) == len(expected)
        for got, (train, test) in zip(seen, expected, strict=True):
            assert got == train and not (got & test)


def test_evaluate_scope_comparators_have_the_team_plan_length(monkeypatch):
    """Every league and other-team null plan in evaluate_scope has exactly the team plan's K when the scope has that
    many spots, even for comparators that used one spot (catches dropping pad_from at the call sites)."""
    d, folds = _synthetic_scope(habit=True)
    # team T0 throws from 3 spots, every other team from its own single spot
    rng = np.random.default_rng(11)
    for i in range(len(d["ox"])):
        t = int(d["team_id"][i][1:])
        centre = [[0.0, 0.0], [1500.0, 0.0], [3000.0, 0.0]][i % 3] if t == 0 else [t * 1500.0 + 6000.0, 0.0]
        d["ox"][i], d["oy"][i] = rng.normal(centre, 30.0)
    calls = []
    real = S.greedy_cover

    def spy(round_sets, **kw):
        plan = real(round_sets, **kw)
        if kw.get("k_fixed"):
            calls.append((kw["k_fixed"], len(plan)))
        return plan

    monkeypatch.setattr(S, "greedy_cover", spy)
    run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.95, seed=1)
    assert calls and any(k == 3 for k, _ in calls)
    assert all(n == k for k, n in calls)
