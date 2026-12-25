"""End to end: a synthetic derived store with a known throw model -> evidence -> held-out calibration -> gate.

No GRID data: casts, landings and damage are generated here, with rifle-like noise hits mixed in.
"""

from __future__ import annotations

import math

import duckdb
import numpy as np
import pytest

from ingest.store import FOOTPRINT_SQL, SCHEMA
from model import calibrate
from model.evidence import attribute, load_casts, load_damage
from model.throw import ThrowParams, landing

TRUTH = ThrowParams(s=1500.0, kappa=0.6, h_launch=140.0)


def _store(tmp_path, *, n_series=30, casts_per_series=24, noise_hits=True, seed=3):
    rng = np.random.default_rng(seed)
    con = duckdb.connect(str(tmp_path / "synthetic.duckdb"))
    con.execute(SCHEMA)
    casts, damage, games = [], [], []
    cid = 0
    for s in range(n_series):
        game = f"g{s}"
        games.append((game, f"s{s}", "testmap", "1.0", True, "t1", "t2"))
        for k in range(casts_per_series):
            player = f"p{s}-{k % 5}"
            t = 10_000 + k * 30_000
            pitch, yaw = math.radians(rng.uniform(-5, 35)), rng.uniform(0, 2 * math.pi)
            view = np.array([math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), math.sin(pitch)])
            vel = np.r_[rng.normal(0, 150, 2), 0.0]
            origin = np.r_[rng.uniform(-4000, 4000, 2), 0.0]
            hb = view[:2] / np.linalg.norm(view[:2])
            casts.append((cid, s, game, t, player, "t1", "attacker", "shock-bolt", k, False, *origin, *view, *vel, *hb))
            cid += 1
            land = landing(origin[None], view[None], vel[None], TRUTH)[0]
            if np.hypot(*(land - origin[:2])) < 250:      # inside the corridor's 2 m minimum: no evidence
                continue
            for j in range(rng.integers(1, 3)):          # 1-2 victims near the true landing, ~1 s after the cast
                v = land + rng.normal(0, 70, 2)
                damage.append((s, game, player, t + 900 + 50 * j, *v))
            if noise_hits and rng.random() < 0.15:       # a rifle hit somewhere in front of the caster, later
                d = rng.uniform(300, 3500)
                v = origin[:2] + d * hb + rng.normal(0, 300, 2)
                damage.append((s, game, player, t + 2_000, *v))
    con.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?)", games)
    con.executemany(f"INSERT INTO casts VALUES ({', '.join('?' * 21)})", casts)
    con.executemany("INSERT INTO damage VALUES (?, ?, ?, ?, ?, ?)", damage)
    con.execute(FOOTPRINT_SQL)
    return con


def test_evidence_loads_and_attributes_by_series(tmp_path):
    con = _store(tmp_path, n_series=4, casts_per_series=10, noise_hits=False)
    ac = load_casts(con, "sova_shock_bolt")
    assert ac.n_casts == 40 and len(ac.by_series) == 4
    dmg = load_damage(con, set(ac.by_series))
    ev = attribute(ac, dmg, method="B")
    assert 0 < len(ev) <= 40
    assert ev.origin.shape == (len(ev), 3) and ev.proxy.shape == (len(ev), 2)
    assert set(ev.series) <= {0, 1, 2, 3}
    # the corridor keeps victims within 25 degrees of the aim: proxies lie ahead of the caster
    ahead = np.einsum("ij,ij->i", ev.proxy - ev.origin[:, :2], ev.bearing)
    assert (ahead > 0).all()


def test_calibration_recovers_signal_and_passes_the_gate(tmp_path):
    con = _store(tmp_path)
    res, private = calibrate.run(con, abilities=("sova_shock_bolt",), n_boot=100, sensitivities=False)
    a = res["abilities"]["sova_shock_bolt"]
    m = a["heldout_B"]["model"]["overall"]
    comps = a["heldout_B"]["comparators"]
    assert m["n"] == a["evidence"]["method_B"]["evidenced"]           # every evidenced cast scored exactly once
    assert m["median_m"] < 1.5                                         # truth + 0.7 m victim scatter
    assert m["median_m"] < comps["aimray"]["median_m"] and m["median_m"] < comps["medrange"]["median_m"]
    assert comps["medrange"]["model_beats_with_ci"] is True
    assert a["evidence"]["placebo_B_time_shift"]["ratio_c"] <= 0.20
    assert a["gate"]["verdict"] == "PASS" and res["p1b_gate"]["verdict"] == "PASS"
    cov = a["heldout_B"]["coverage_provisional"]
    assert 0.5 <= cov["90"]["observed"] <= 1.0
    p = private[0]["params"]
    assert p["s"] == pytest.approx(TRUTH.s, rel=0.05) and p["kappa"] == pytest.approx(TRUTH.kappa, abs=0.15)
    assert "kappa" not in str(res) and "h_launch" not in str(res)       # fitted parameters never reach the evidence


def test_no_signal_fails_the_gate(tmp_path):
    con = _store(tmp_path, n_series=20)
    con.execute("UPDATE casts SET view_x = -view_x, view_y = -view_y")  # aim no longer explains the landing
    res, _ = calibrate.run(con, abilities=("sova_shock_bolt",), n_boot=50, sensitivities=False)
    v = res["abilities"]["sova_shock_bolt"]
    assert v.get("gate", {}).get("verdict", "INCONCLUSIVE") != "PASS"


def test_one_fold_map_for_every_evidence_set(tmp_path):
    """Round-1 QA regression: a series must sit in the same fold in B, A and placebo sets."""
    from model.calibrate import fold_map, folds_of

    con = _store(tmp_path, n_series=25, casts_per_series=12)
    ac = load_casts(con, "sova_shock_bolt")
    dmg = load_damage(con, set(ac.by_series))
    fmap = fold_map(ac)
    assert set(fmap) == set(ac.by_series) and set(fmap.values()) <= set(range(5))
    sets = [attribute(ac, dmg, method="B"), attribute(ac, dmg, method="A"),
            attribute(ac, dmg, method="B", placebo="jitter")]
    seen: dict[int, int] = {}
    for ev in sets:
        for s, f in zip(ev.series, folds_of(ev, fmap), strict=True):
            assert seen.setdefault(int(s), int(f)) == f


def test_unpaired_diff_bootstrap_shared_and_one_sided_series():
    from model.calibrate import unpaired_diff_bootstrap

    rng = np.random.default_rng(0)
    g_a = np.array([f"s{i % 30}" for i in range(600)], dtype=object)
    g_b = np.array([f"s{i % 35}" for i in range(300)], dtype=object)      # 5 series only in b
    a, b = rng.normal(5.0, 1.0, 600), rng.normal(8.0, 1.0, 300)
    d = unpaired_diff_bootstrap(np.abs(a), g_a, np.abs(b), g_b, n_boot=300)
    assert d["point"] == pytest.approx(np.median(np.abs(a)) - np.median(np.abs(b)), abs=0.01)
    lo, hi = d["ci"]
    assert lo < d["point"] < hi < 0
    same = unpaired_diff_bootstrap(np.abs(a), g_a, np.abs(a[:300]), g_a[:300], n_boot=300)
    assert same["ci"][0] < 0 < same["ci"][1] or abs(same["point"]) < 0.2
    assert unpaired_diff_bootstrap(np.array([]), np.array([]), b, g_b, n_boot=10) == {"point": None, "ci": None}
