"""Habit view (docs/PREPLANT.md): served-only abilities, live plan == stored plan, league plan forced to K, evidence
floor, held-out block taken from evidence/preplant.json (never a per-team number)."""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import pytest

from api import engine
from model import setups as S

SCOPE = {"ability": "toxic-screen", "phase": "pre", "map": "synthmap", "side": "defender"}
OWN, SHARED, RARE, OTHER = (0.0, 0.0), (4000.0, 0.0), (8000.0, 4000.0), (0.0, 8000.0)


def _casts():
    """Team A (12 rounds): its own spot in 6, the shared spot in 3, a rare spot in 2 (under the floor of 3), one
    scattered round. B: shared x10. C: shared x5 + another spot x5. D: the rare spot x3 (so it exists team-blind).
    Greedy for A (80%): own 6 -> +shared 9/12 -> +rare 11/12, K = 3. League over B, C, D forced to 3: shared, other,
    rare, so A's own spot is not a league spot and the league covers 3 + 2 = 5 of A's rounds."""
    rows = []
    rng = np.random.default_rng(5)

    def add(team, series, rnd, at, sd=20.0):
        x, y = rng.normal(at, sd)
        rows.append((series, f"g{series}", rnd, team, x, y, 1000.0 + rnd, 1.0, 0.0, 0.0, None))

    for r in range(6):
        add("A", 1 + r % 2, r, OWN)
    for r in range(6, 9):
        add("A", 1 + r % 2, r, SHARED)
    for r in range(9, 11):
        add("A", 3, r, RARE)
    add("A", 3, 11, (20000.0, 20000.0))
    for r in range(10):
        add("B", 10 + r % 3, r, SHARED)
    for r in range(10):
        add("C", 20 + r % 3, r, SHARED if r < 5 else OTHER)
    for r in range(3):
        add("D", 30, r, RARE)
    return rows


class FakeStore:
    def __init__(self, tamper: bool = False):
        cols = ("series_row", "game_id", "round_seq", "team_id", "ox", "oy", "t_ms", "bear_x", "bear_y", "t_start_ms",
                "plant_t")
        rows = _casts()
        self.arrays = {c: np.array([r[i] for r in rows], dtype=object) for i, c in enumerate(cols)}
        xy = np.array([(r[4], r[5]) for r in rows], dtype=float)
        keys = [(r[0], r[1], r[2]) for r in rows]
        centres, lab = S.find_spots(xy, keys)
        counts = np.bincount(lab[lab >= 0], minlength=len(centres))
        sel = [i for i, r in enumerate(rows) if r[3] == "A"]
        rsets = S.round_spot_sets([keys[i] for i in sel], lab[sel])
        plan = S.greedy_cover(rsets, spot_weight={i: int(c) for i, c in enumerate(counts)})
        self.plan = plan
        per: dict[int, set] = defaultdict(set)
        for u, ss in rsets.items():
            for sp in ss:
                per[sp].add(u)
        self.spots = [{"rank": i, "spot_id": sp, "cx": float(centres[sp][0]) + (500.0 if tamper and i == 0 else 0.0),
                       "cy": float(centres[sp][1]), "n_casts": int(counts[sp]), "n_rounds": len(per[sp]),
                       "n_series": len({u[0] for u in per[sp]}), "t_q1": 1.0, "t_q3": 2.0, "spread_cm": 20.0,
                       "aim_spread_deg": None, "lineup": False, "dt_dmg_med": None, "n_dmg": 0}
                      for i, sp in enumerate(plan)]
        self.setup = {"k": len(plan), "m_rounds": S.covered(rsets, plan), "n_rounds": len(rsets), "n_series": 3,
                      "cover_share": 1.0, "ladder": "spots"}

    def numpy(self, name, params):
        assert name == "scope_casts" and params["post_plant"] is False
        return {k: (v.astype(float) if k in ("ox", "oy", "t_ms", "bear_x", "bear_y") else v) for k, v in self.arrays.items()}

    def query(self, name, params=None):
        if name == "team_plan":
            return [self.setup] if params["team"] == "A" else []
        if name == "team_spots":
            return self.spots if params["team"] == "A" else []
        if name == "habit_plans":
            return [{"team_id": "A", "map": "synthmap", "side": "defender", "k": self.setup["k"], "m_rounds": 10,
                     "n_rounds": 12, "n_series": 3, "cover_share": 0.83, "ladder": "spots"}]
        raise AssertionError(name)


class FakeNames:
    mode = "anon"
    by_key = {"key-a": "A"}

    def label(self, tid):
        return "Opponent A"


def _pp(served=("toxic-screen",)):
    iv = {"point": 0.048, "lo": 0.017, "hi": 0.078}
    ab = {"hit_team": {"rate": 0.728, "ci": [0.686, 0.771]}, "hit_league": {"rate": 0.68}, "team_minus_league": iv,
          "team_minus_null": {"point": 0.1, "lo": 0.07, "hi": 0.13}, "bonferroni": {"both_above_zero": True},
          "n_test_rounds": 3143, "n_test_series": 99, "n_team_scopes": 108, "passes": True}
    return {"abilities": ["toxic-screen", "poison-cloud"], "served": list(served),
            "main": {"per_ability": {"toxic-screen": ab}, "primary": {"team_minus_league": iv, "n_test_rounds": 1,
                     "n_test_series": 1}, "holds": True, "cut_date": "2026-04-03", "train_series": 507,
                     "test_series": 216},
            "sensitivity_cut50": {"primary": {"team_minus_league": iv}, "holds": False}}


@pytest.fixture
def evidence(monkeypatch):
    box = {"preplant": _pp()}

    def ev(name):
        if name == "calibration":
            return {"p1b_gate": {"verdict": "FAIL"}, "abilities": {}}
        if name in box:
            return box[name]
        raise FileNotFoundError(name)

    monkeypatch.setattr(engine, "evidence", ev)
    return box


def test_habit_card_matches_store_and_forces_league_k(evidence):
    store = FakeStore()
    c = engine.habit_card(store, FakeNames(), "toxic-screen", "synthmap", "defender", "key-a")
    assert c["plan_matches_store"] is True and c["mode"] == "habit"
    h = c["habit"]
    assert h["k_full"] == len(store.plan) == h["league_k"]          # league plan forced to the team plan's K
    assert h["k_full"] == 3 and h["m_full"] == 11
    assert h["hidden"] == 1 and len(c["spots"]) == 2                 # RARE: 2 of A's rounds < floor 3
    own = [s for s in c["spots"] if s["league_rank"] is None]
    assert len(own) == 1 and own[0]["n_rounds"] == 6                 # the own spot is not a league spot
    assert h["shared_spots"] == 1
    assert c["plan"]["m_rounds"] == 9 and c["plan"]["n_rounds"] == 12  # recount without the hidden spot
    assert h["m_league"] == 3 + 2                                    # league plan covers A's SHARED and RARE rounds
    assert c["heldout"]["hit"] == 0.728 and c["heldout"]["n_rounds"] == 3143  # ability-level check, not this team
    assert h["check"]["cut50"]["holds"] is False and h["check"]["pooled"]["n_abilities"] == 2
    assert set(c["casts"]["spot"]) <= {-1, 0, 1} and len(c["casts"]["x"]) == 12
    assert (c["heldout"]["lo"], c["heldout"]["hi"]) == (0.686, 0.771)  # the rate's own interval, not a difference
    ls = h["league_spots"]
    assert len(ls) == 3 and [x["n_rounds"] for x in ls] == [15, 5, 3]  # league over B, C, D: shared, other, rare
    assert [x["theirs"] for x in ls] == [True, False, False]          # rare is A's spot but hidden by the floor
    assert [x["team_rounds"] for x in ls] == [3, 0, 2]               # A's own rounds at each league spot
    assert h["check"]["where"] == "store"


def test_tampered_stored_spot_is_flagged(evidence):
    c = engine.habit_card(FakeStore(tamper=True), FakeNames(), "toxic-screen", "synthmap", "defender", "key-a")
    assert c["plan_matches_store"] is False


def test_only_served_abilities_and_known_teams(evidence):
    store = FakeStore()
    with pytest.raises(KeyError):
        engine.habit_card(store, FakeNames(), "poison-cloud", "synthmap", "defender", "key-a")
    with pytest.raises(KeyError):
        engine.habit_card(store, FakeNames(), "toxic-screen", "synthmap", "defender", "nope")
    hs = engine.habit_scopes(store, FakeNames())
    assert hs["ran"] is True and hs["served"] == ["toxic-screen"] and hs["default"]["team"] == engine.team_key("A")
    evidence["preplant"] = _pp(served=())
    assert engine.habit_scopes(store, FakeNames())["scopes"] == []
    del evidence["preplant"]
    hs = engine.habit_scopes(store, FakeNames())
    assert hs["ran"] is False and hs["served"] == []
    with pytest.raises(KeyError):
        engine.habit_card(store, FakeNames(), "toxic-screen", "synthmap", "defender", "key-a")


def test_demo_scope_falls_back_to_the_full_data_check_and_synthetic_never_does(evidence, monkeypatch, tmp_path):
    del evidence["preplant"]
    (tmp_path / "preplant.json").write_text(__import__("json").dumps(_pp()))
    monkeypatch.setattr(engine, "REPO_EVIDENCE", tmp_path)
    monkeypatch.setattr(engine, "scope_name", lambda: "demo")
    c = engine.habit_card(FakeStore(), FakeNames(), "toxic-screen", "synthmap", "defender", "key-a")
    assert c["habit"]["check"]["where"] == "full"
    monkeypatch.setattr(engine, "scope_name", lambda: "synthetic")
    assert engine.habit_scopes(FakeStore(), FakeNames())["ran"] is False
