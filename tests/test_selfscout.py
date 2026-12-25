"""Self-scout (model/selfscout.py + /api/scout/*), canned views and the calibration page, on synthetic data only."""

from __future__ import annotations

import json

import duckdb
import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.app as api
import api.store as api_store
from api import engine
from api.store import Store
from ingest.config import Paths, evidence_dir, scope_name
from model import selfscout
from model import setups as S
from tests.test_api import SCOPE, TEAMS, build_store

US = TEAMS[0]


# ---------------------------------------------------------------- model/selfscout.py

def _scene(us_spot: tuple[float, float], n_series: int = 6, seed: int = 3):
    """Every series: 4 rounds of ours (from ``us_spot``) and 6 rounds of two other teams (from the league spot)."""
    rng = np.random.default_rng(seed)
    xy, team, ser, game, rnd = [], [], [], [], []
    for s in range(1, n_series + 1):
        for r in range(1, 11):
            who = "us" if r <= 4 else ("them-a" if r % 2 else "them-b")
            centre = us_spot if who == "us" else (0.0, 0.0)
            xy.append(rng.normal(centre, 20))
            team.append(who)
            ser.append(s)
            game.append(f"g{s}")
            rnd.append(r)
    return np.array(xy), team, ser, game, rnd


def test_private_spot_is_a_tell():
    xy, team, ser, game, rnd = _scene((5000.0, 5000.0))
    out = selfscout.leave_one_series_out(xy, team, ser, game, rnd, {"us"}, n_boot=200)
    assert out["n_rounds"] == 24 and out["n_series"] == 6 and out["series_skipped"] == 0
    assert out["m_team"] == 24 and out["m_league"] == 0   # the league plan never covers our private spot
    assert out["only_team"] == 24 and out["only_league"] == 0
    assert out["diff"]["lo"] > 0                            # 6 series >= 5: an interval, and it excludes 0


def test_league_spot_gives_nothing_extra():
    xy, team, ser, game, rnd = _scene((0.0, 0.0))
    out = selfscout.leave_one_series_out(xy, team, ser, game, rnd, {"us"}, n_boot=200)
    assert out["m_team"] == out["m_league"] == out["n_rounds"] == 24
    assert out["diff"]["point"] == 0
    assert out["only_team"] == out["only_league"] == 0      # "exactly the same rounds" is a discordance count, not equal totals


def test_discordant_rounds_are_counted_not_inferred_from_totals():
    rows = [(1, True, False, 1), (2, False, True, 1), (3, True, True, 1), (4, False, False, 1)]
    out = selfscout.summarise(rows, 0)
    assert out["m_team"] == out["m_league"] == 2 and out["only_team"] == 1 and out["only_league"] == 1


def test_close_pairs_follow_the_preregistered_ladder():
    far = [{"rank": 0, "cx": 0.0, "cy": 0.0, "spread_cm": 100.0}, {"rank": 1, "cx": 1000.0, "cy": 0.0, "spread_cm": 100.0}]
    near = [{"rank": 0, "cx": 0.0, "cy": 0.0, "spread_cm": 100.0}, {"rank": 1, "cx": 150.0, "cy": 0.0, "spread_cm": 100.0},
            {"rank": 2, "cx": 2000.0, "cy": 0.0, "spread_cm": 100.0}]
    for st, want in ((far, []), (near, [[0, 1]])):
        assert engine._close_pairs(st) == want
        lad = S.ladder(len(st), np.array([[r["cx"], r["cy"]] for r in st]), [r["spread_cm"] for r in st])
        assert (lad == "one_area") == bool(want)


def test_under_five_series_no_interval_and_too_few_skipped():
    xy, team, ser, game, rnd = _scene((5000.0, 5000.0), n_series=3)
    out = selfscout.leave_one_series_out(xy, team, ser, game, rnd, {"us"}, n_boot=200)
    assert out["n_series"] == 3 and out["team"]["lo"] is None and out["diff"]["lo"] is None
    one = selfscout.leave_one_series_out(*_scene((5000.0, 5000.0), n_series=1), {"us"})
    assert one["n_rounds"] == 0 and one["series_skipped"] == 1 and one["team"] is None


def test_held_out_series_never_trains_its_own_plan(monkeypatch):
    """Leak spy: every find_spots call sees no cast of the series being scored."""
    xy, team, ser, game, rnd = _scene((5000.0, 5000.0), n_series=5)
    seen = []
    real = S.find_spots

    def spy(pts, keys, **kw):
        seen.append({k[0] for k in keys})
        return real(pts, keys, **kw)

    monkeypatch.setattr(selfscout.S, "find_spots", spy)
    selfscout.leave_one_series_out(xy, team, ser, game, rnd, {"us"}, n_boot=50)
    assert [sorted(s) for s in seen] == [sorted({1, 2, 3, 4, 5} - {k}) for k in range(1, 6)]


# ---------------------------------------------------------------- config

def test_evidence_dir_and_scope_name_overrides(tmp_path):
    assert evidence_dir({}).name == "evidence"
    assert evidence_dir({"LANDFALL_EVIDENCE_DIR": str(tmp_path)}) == tmp_path.resolve()
    assert scope_name({}) == "full" and scope_name({"LANDFALL_SCOPE": "demo"}) == "demo"


# ---------------------------------------------------------------- API on a synthetic store with a "Cloud9 GC" plan

def _add_team_plan(derived, team: str, *, tamper: bool = False) -> None:
    """The setups/setup_spots rows scripts/setups.py build_product writes for one team (same rule, same order)."""
    lf = duckdb.connect(str(derived / "landfall.duckdb"), read_only=True)
    rows = lf.execute("SELECT series_row, game_id, round_seq, team_id, ox, oy FROM casts ORDER BY cast_id").fetchall()
    lf.close()
    xy = np.array([(r[4], r[5]) for r in rows])
    keys = [(r[0], r[1], r[2]) for r in rows]
    centres, lab = S.find_spots(xy, keys)
    counts = np.bincount(lab[lab >= 0], minlength=len(centres))
    sel = [i for i, r in enumerate(rows) if r[3] == team]
    rsets = S.round_spot_sets([keys[i] for i in sel], lab[sel])
    plan = S.greedy_cover(rsets, spot_weight={i: int(c) for i, c in enumerate(counts)})
    key = tuple(SCOPE.values())
    con = duckdb.connect(str(derived / "setups.duckdb"))
    con.execute("CREATE TABLE setups (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, team_id VARCHAR, "
                "k INTEGER, m_rounds INTEGER, n_rounds INTEGER, n_eligible INTEGER, n_series INTEGER, "
                "cover_share DOUBLE, cover_min DOUBLE, cover_max DOUBLE, cover_lo DOUBLE, cover_hi DOUBLE, ladder VARCHAR)")
    con.execute("CREATE TABLE setup_spots (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, team_id VARCHAR, "
                "rank INTEGER, spot_id INTEGER, cx DOUBLE, cy DOUBLE, n_casts INTEGER, n_rounds INTEGER, "
                "n_series INTEGER, t_q1 DOUBLE, t_q3 DOUBLE, spread_cm DOUBLE, aim_spread_deg DOUBLE, lineup BOOLEAN, "
                "dt_dmg_med DOUBLE, n_dmg INTEGER)")
    m = S.covered(rsets, plan)
    con.execute("INSERT INTO setups VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (*key, team, len(plan), m, len(rsets), len(rsets), 2, m / len(rsets), 0, 1, None, None, "spots"))
    for rank, sp in enumerate(plan):
        mem = [i for i in sel if lab[i] == sp]
        cx = float(centres[sp, 0]) + (500.0 if tamper and rank == 0 else 0.0)
        con.execute("INSERT INTO setup_spots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (*key, team, rank, int(sp), cx, float(centres[sp, 1]), len(mem),
                     sum(1 for s in rsets.values() if sp in s), len({keys[i][0] for i in mem}), 1.0, 1.2, 30.0, None,
                     False, None, 0))
    con.close()


def _clear():
    for cached in (api._store, api._names, api._map, api._card, api._scout, api._scout_scopes, api._views):
        cached.cache_clear()


@pytest.fixture
def scout_env(tmp_path, monkeypatch):
    def make(tamper=False):
        derived = build_store(tmp_path)
        _add_team_plan(derived, US, tamper=tamper)
        meta = tmp_path / "starter" / "meta"
        meta.mkdir(parents=True, exist_ok=True)
        (meta / "teams.csv").write_text("team_id,name,title,other_names\n" + f"{US},Cloud9 GC,val,\n"
                                        + "".join(f"{t},Synthetic Club {i},val,\n" for i, t in enumerate(TEAMS[1:])))
        store = Store(paths=Paths(data_dir=tmp_path / "starter", derived_dir=derived))
        monkeypatch.setattr(api, "Store", lambda: store)
        monkeypatch.delenv("LANDFALL_NAMES", raising=False)
        _clear()
        return store

    yield make
    _clear()


def test_scout_card_is_ours_only_and_matches_the_stored_plan(scout_env):
    scout_env()
    with TestClient(api.app) as c:
        sc = c.get("/api/scout/scopes").json()
        assert sc["team"]["label"] == "Cloud9 GC" and len(sc["scopes"]) == 1
        r = c.get("/api/scout/scope", params=SCOPE)
        assert r.status_code == 200
        card = r.json()
        league_card = c.get("/api/scope", params=SCOPE).json()
    assert card["mode"] == "scout" and card["plan_matches_store"] is True
    assert card["opponents"] == [] and card["focus"] is None
    assert card["n_casts"] == len(card["casts"]["x"])
    assert set(card["casts"]["team"]) == {0}
    league_xy = {(s["x"], s["y"]) for s in league_card["spots"]}
    assert all((s["league_rank"] is not None) == ((s["x"], s["y"]) in league_xy) for s in card["spots"])
    assert card["scout"]["shared_spots"] == sum(1 for s in card["spots"] if s["league_rank"] is not None)
    for cd in (card, league_card):   # the UI names merged pins from close_pairs: it must agree with the stored ladder
        assert (cd["plan"]["ladder"] == "one_area") == bool(cd["plan"]["close_pairs"]) or cd["plan"]["k"] > S.K_MAX
    # 2 series only: every held-out series leaves 1 training series, so the check honestly skips both
    assert card["scout"]["heldout"]["n_rounds"] == 0 and card["scout"]["heldout"]["series_skipped"] == 2
    blob = json.dumps(card)
    assert not any(t in blob for t in TEAMS)


def test_scout_card_rejects_a_tampered_plan(scout_env):
    scout_env(tamper=True)
    with TestClient(api.app) as c:
        assert c.get("/api/scout/scope", params=SCOPE).status_code == 409


def test_cloud9_is_named_and_others_stay_anonymous(scout_env):
    store = scout_env()
    names = engine.Names(store)
    assert names.label(US) == "Cloud9 GC"
    assert all(names.label(t).startswith("Opponent ") for t in TEAMS[1:])


def test_demo_views_by_rule_and_no_team_ids(scout_env):
    scout_env()
    with TestClient(api.app) as c:
        v = c.get("/api/demo/views").json()
    ids = [x["id"] for x in v["views"]]
    assert ids == ["V1", "V2", "V3"] and v["scope"] in ("full", "demo")
    v1 = v["views"][0]
    assert v1["phase"] == "post" and v1["label"] != "Cloud9 GC" and v1["n_rounds"] >= engine.OPPONENT_FLOOR
    assert v["views"][1]["ability"] == v1["ability"] and v["views"][2]["kind"] == "self-scout"
    assert not any(t in json.dumps(v) for t in TEAMS)


def test_calibration_page_from_evidence_dir(scout_env, tmp_path, monkeypatch):
    scout_env()
    ev = tmp_path / "ev"
    ev.mkdir()
    stat = {"n": 10, "median_m": 7.0, "p80_m": 12.0, "within_6m": 0.4, "median_ci": [6.5, 7.5]}
    (ev / "calibration.json").write_text(json.dumps({"p1b_gate": {"verdict": "FAIL"}, "abilities": {"sova_shock_bolt": {
        "ability": "shock-bolt", "casts_in_scope": 100, "series_with_casts": 9,
        "evidence": {"method_B": {"evidenced": 10, "yield": 0.1}, "noise_floor_B": {"noise_floor_m": 2.0}},
        "heldout_B": {"model": {"overall": stat}, "comparators": {"medrange": {**stat, "model_beats_with_ci": False}}},
        "gate": {"verdict": "FAIL", "rule": "synthetic"}}}}))
    monkeypatch.setattr(api_store, "EVIDENCE_DIR", ev)
    with TestClient(api.app) as c:
        r = c.get("/api/calibration")
    assert r.status_code == 200
    a = r.json()["abilities"]["shock-bolt"]
    assert [e["id"] for e in a["errors"]] == ["model", "medrange"] and a["coverage"] == []
    assert a["errors"][1]["model_beats"] is False


def test_demo_rule_extracts_lazily_and_matches_the_eager_rule():
    """demo_subset with a lazy mapping + prefetch gives the same rows as with every extract present, and touches
    only metadata-qualifying series (fake extracts, no GRID data)."""
    from types import SimpleNamespace

    from scripts.day0 import checks

    games = {}
    rows = {}
    pairs = [("c9", "o1"), ("c9", "o1"), ("c9", "o2"), ("o1", "o3"), ("o2", "o3"), ("o4", "o5")]
    for i, (a, b) in enumerate(pairs):
        rows[i] = {"series_id": f"s{i}", "event": "Game Changers", "scheduled_start": f"2025-0{i + 1}"}
        games[f"g{i}"] = {"series_id": f"s{i}", "team1_id": a, "team2_id": b, "session_valid": "True", "map": "m"}
    rows[6] = {"series_id": "s6", "event": "Other", "scheduled_start": "2025-09"}
    games["g6"] = {"series_id": "s6", "team1_id": "c9", "team2_id": "o1", "session_valid": "True", "map": "m"}
    exs = {i: SimpleNamespace(rate="5hz") for i in rows}

    class Lazy(dict):
        touched: set = set()

        def get(self, i, default=None):
            self.touched.add(i)
            return exs.get(i, default)

        def __getitem__(self, i):
            self.touched.add(i)
            return exs[i]

    orig = checks._demo_targets_met
    try:
        checks._demo_targets_met = lambda *a, **k: False   # keep taking opponents until the cap
        eager = checks.demo_subset(exs, games, {"c9"}, rows, max_series=5, include_c9=True)
        lazy_map = Lazy()
        fetched: list[int] = []
        lazy = checks.demo_subset(lazy_map, games, {"c9"}, rows, max_series=5, include_c9=True,
                                  prefetch=fetched.extend)
    finally:
        checks._demo_targets_met = orig
    assert lazy["rows"] == eager["rows"] and lazy["opponents"] == eager["opponents"]
    assert 6 not in lazy_map.touched and 6 not in fetched     # not a Game Changers series: never extracted
    assert 5 not in lazy_map.touched                           # no Cloud9 GC opponent in it: never extracted
