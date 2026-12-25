"""Timing card helpers on synthetic numbers (no GRID data)."""

import numpy as np

from scripts import timing_summary as T


def test_quartiles_drop_negative_and_nan_and_count_series():
    v = np.array([1.0, 2.0, 3.0, 4.0, -1.0, np.nan])
    s = np.array([1, 1, 2, 2, 3, 3])
    q = T.quartiles(v, s)
    assert q == {"n_casts": 4, "n_series": 2, "q1_s": 1.75, "median_s": 2.5, "q3_s": 3.25}
    assert T.quartiles(np.array([np.nan, -2.0]), np.array([1, 2])) is None


def test_cast_times_post_plant_uses_the_plant_and_pre_uses_round_start():
    n = 40
    d = {"ability": np.array(["shock-bolt"] * n, dtype=object),
         "post_plant": np.array([True] * 20 + [False] * 20),
         "t_ms": np.array([10_000.0] * n), "plant_t": np.array([7_000.0] * n),
         "t_start_ms": np.array([0.0] * n), "series_row": np.arange(n) % 5,
         "map": np.array(["m"] * n, dtype=object), "side": np.array(["attacker"] * n, dtype=object)}
    out = T.cast_times(d, ("shock-bolt",))
    assert out["shock-bolt"]["post"]["median_s"] == 3.0 and out["shock-bolt"]["post"]["reference"] == "plant"
    assert out["shock-bolt"]["pre"]["median_s"] == 10.0
    assert out["shock-bolt"]["post"]["scopes"] == []  # 20 casts < 30: no per-scope row
