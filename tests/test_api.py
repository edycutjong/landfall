"""API contracts against a small, entirely synthetic derived store."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np
import pytest
from fastapi.testclient import TestClient

import api.app as api
from api import engine
from api.store import Store, sql
from ingest.config import Paths
from ingest.store import SCHEMA
from model import setups as S

SCOPE = {"ability": "shock-bolt", "phase": "post", "map": "synthmap", "side": "attacker"}
TEAMS = ("synthetic-team-alpha", "synthetic-team-bravo", "synthetic-team-charlie", "synthetic-team-delta")


def build_store(tmp_path: Path) -> Path:
    """Create two real DuckDB files, including a product computed in cast-id order."""
    derived = tmp_path / "derived"
    derived.mkdir()
    rng = np.random.default_rng(814)
    centres = np.array([[1000, 1000], [3000, 1000], [2000, 3000]])
    schedules = [
        [0, 0, 0, 0, 0, 0, 1, 1, 1, 2],
        [0, 0, 0, 3, 3, 3, 3, 3],
    ]
    casts, rounds, plants = [], [], []
    cast_id = 0
    for series, schedule in enumerate(schedules, 1):
        for rnd, team_index in enumerate(schedule, 1):
            game = "game-1-extra" if team_index == 2 else f"game-{series}"
            start = rnd * 10000
            rounds.append((series, game, rnd, start))
            plants.append((series, game, start + 1000, 1200.0, 1400.0))
            # Multiple casts may share a unit, including casts at different spots.
            locations = [rng.normal(centres[(rnd + series) % 3], 25)]
            if rnd % 3 == 0:
                locations.append(rng.normal(centres[(rnd + series + 1) % 3], 25))
            if rnd % 5 == 0:
                locations.append(rng.uniform(10000 + cast_id * 500, 10100 + cast_id * 500, 2))
            if team_index == 2:
                locations = [rng.uniform(50000, 50100, 2)]  # an uncovered round
            for j, (x, y) in enumerate(locations):
                cast_id += 1
                casts.append((cast_id, series, game, start + 2000 + j * 200, f"player-{team_index}",
                              TEAMS[team_index], "attacker", "shock-bolt", rnd, True, float(x), float(y),
                              0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0))

    con = duckdb.connect(str(derived / "landfall.duckdb"))
    try:
        con.execute(SCHEMA)
        con.executemany("INSERT INTO meta VALUES (?, ?)", [("store_version", "1"), ("built_at", "synthetic")])
        con.executemany("INSERT INTO series VALUES (?, ?, ?, ?)", [(1, "5hz", 0, 0), (2, "5hz", 0, 0)])
        con.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?)", [
            ("game-1", "series-1", "synthmap", "test", True, TEAMS[0], TEAMS[1]),
            ("game-1-extra", "series-1", "synthmap", "test", True, TEAMS[1], TEAMS[2]),
            ("game-2", "series-2", "synthmap", "test", True, TEAMS[0], TEAMS[3]),
        ])
        con.executemany("INSERT INTO rounds VALUES (?, ?, ?, ?)", rounds)
        con.executemany("INSERT INTO plants VALUES (?, ?, ?, ?, ?)", plants)
        con.executemany("INSERT INTO casts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", casts)
    finally:
        con.close()

    xy = np.array([(c[10], c[11]) for c in casts])
    units = [(c[5], c[1], c[2], c[8]) for c in casts]
    spot_centres, labels = S.find_spots(xy, [u[1:] for u in units])
    counts = np.bincount(labels[labels >= 0], minlength=len(spot_centres))
    unit_spots: dict[tuple, set[int]] = defaultdict(set)
    for unit, label in zip(units, labels, strict=True):
        spots = unit_spots[unit]
        if label >= 0:
            spots.add(int(label))
    plan = S.greedy_cover(unit_spots, spot_weight={i: int(n) for i, n in enumerate(counts)})
    key = tuple(SCOPE.values())
    plan_row = (*key, len(plan), S.covered(unit_spots, plan), len(unit_spots), 2, 0.75, 0.6, 0.9, 20, 2, "spots")
    spot_rows = []
    for rank, sp in enumerate(plan):
        members = np.flatnonzero(labels == sp)
        spot_rows.append((*key, rank, int(sp), float(spot_centres[sp, 0]), float(spot_centres[sp, 1]),
                          len(members), sum(sp in spots for spots in unit_spots.values()),
                          len({units[i][1] for i in members}), 1.0, 1.2, 30.0, 0.0, True, None, 0))

    con = duckdb.connect(str(derived / "setups.duckdb"))
    try:
        con.execute("CREATE TABLE league_plans (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, k INTEGER, "
                    "m_units INTEGER, n_units INTEGER, n_series INTEGER, heldout_hit DOUBLE, heldout_lo DOUBLE, "
                    "heldout_hi DOUBLE, heldout_units INTEGER, heldout_series INTEGER, ladder VARCHAR)")
        con.execute("CREATE TABLE league_plan_spots (ability VARCHAR, phase VARCHAR, map VARCHAR, side VARCHAR, "
                    "rank INTEGER, spot_id INTEGER, cx DOUBLE, cy DOUBLE, n_casts INTEGER, n_units INTEGER, "
                    "n_series INTEGER, t_q1 DOUBLE, t_q3 DOUBLE, spread_cm DOUBLE, aim_spread_deg DOUBLE, "
                    "lineup BOOLEAN, dt_dmg_med DOUBLE, n_dmg INTEGER)")
        con.execute("INSERT INTO league_plans VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", plan_row)
        con.executemany("INSERT INTO league_plan_spots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", spot_rows)
    finally:
        con.close()
    return derived


@pytest.fixture
def derived_dir(tmp_path):
    return build_store(tmp_path)


@pytest.fixture(autouse=True)
def isolated_api_caches(monkeypatch):
    monkeypatch.delenv("LANDFALL_NAMES", raising=False)
    for cached in (api._store, api._names, api._map, api._card):
        cached.cache_clear()
    yield
    for cached in (api._store, api._names, api._map, api._card):
        cached.cache_clear()


@pytest.fixture
def open_store(tmp_path, monkeypatch):
    stores = []

    def open_one(derived):
        store = Store(paths=Paths(data_dir=tmp_path / "starter", derived_dir=derived))
        stores.append(store)
        monkeypatch.setattr(api, "Store", lambda: store)
        api._store.cache_clear()
        api._names.cache_clear()
        api._map.cache_clear()
        api._card.cache_clear()
        return store

    yield open_one
    for store in stores:
        store.con.close()


@pytest.fixture
def store(derived_dir, open_store):
    return open_store(derived_dir)


@pytest.fixture
def client(store):
    with TestClient(api.app) as client:
        yield client


def brute_casts(store, spots):
    """Independently assign our well-separated synthetic casts to returned plan discs."""
    rows = store.con.execute(
        "SELECT team_id, series_row, game_id, round_seq, ox, oy, t_ms "
        "FROM lf.casts ORDER BY cast_id"
    ).fetchall()
    units = defaultdict(set)
    ranks = []
    for team, series, game, rnd, x, y, _ in rows:
        matches = [i for i, spot in enumerate(spots) if np.hypot(x - spot["x"], y - spot["y"]) <= S.SPOT_RADIUS_CM]
        assert len(matches) <= 1
        rank = matches[0] if matches else -1
        ranks.append(rank)
        unit = (team, series, game, rnd)
        units[unit].update(matches)
    return rows, units, ranks


def test_scope_card_matches_product_and_brute_force_round_counts(store):
    card = engine.scope_card(store, engine.Names(store), *SCOPE.values())
    rows, units, ranks = brute_casts(store, card["spots"])
    assert card["plan_matches_store"] is True
    assert card["plan"]["n_rounds"] == len(units)
    assert card["plan"]["m_rounds"] == sum(bool(spots) for spots in units.values())
    assert [s["n_rounds"] for s in card["spots"]] == [
        sum(rank in spots for spots in units.values()) for rank in range(len(card["spots"]))
    ]
    assert len(card["spots"]) == 3
    assert -1 in ranks and any(len(spots) > 1 for spots in units.values())
    assert all(len(values) == len(rows) for values in card["casts"].values())
    assert set(card["casts"]["spot"]) <= {-1, *range(len(card["spots"]))}
    # The chart sorts by time since plant, stably preserving cast-id order for ties.
    expected = sorted(zip(rows, ranks, strict=True), key=lambda item: (item[0][6] % 10000) - 1000)
    assert card["casts"]["spot"] == [rank for _, rank in expected]
    assert card["casts"]["x"] == [round(row[4], 0) for row, _ in expected]
    assert card["casts"]["y"] == [round(row[5], 0) for row, _ in expected]
    assert card["casts"]["t"] == [round(((row[6] % 10000) - 1000) / 1000, 1) for row, _ in expected]
    assert card["timing"] is None or card["timing"]["scope"] is None


def test_cast_round_index_recounts_the_plan_exactly(store):
    """The evidence-floor control recounts rounds in the browser from casts.unit: it must reproduce the server's numbers."""
    card = engine.scope_card(store, engine.Names(store), *SCOPE.values())
    unit, spot = card["casts"]["unit"], card["casts"]["spot"]
    assert len(unit) == len(spot) == card["n_casts"]
    assert set(unit) == set(range(card["plan"]["n_rounds"]))          # anonymous 0..N-1, no round or series id
    assert len({u for u, r in zip(unit, spot, strict=True) if r >= 0}) == card["plan"]["m_rounds"]
    for sp in card["spots"]:
        assert len({u for u, r in zip(unit, spot, strict=True) if r == sp["rank"]}) == sp["n_rounds"]



def test_tampered_spot_rejects_card(derived_dir, open_store):
    con = duckdb.connect(str(derived_dir / "setups.duckdb"))
    con.execute("UPDATE league_plan_spots SET cx = cx + 500 WHERE rank = 0")
    con.close()
    store = open_store(derived_dir)
    assert engine.scope_card(store, engine.Names(store), *SCOPE.values())["plan_matches_store"] is False
    with TestClient(api.app) as client:
        assert client.get("/api/scope", params=SCOPE).status_code == 409


def test_opponent_focus_counts_and_floor(client, store):
    card = client.get("/api/scope", params=SCOPE).json()
    rows, units, _ = brute_casts(store, card["spots"])
    seen_enough = set()
    assert engine.OPPONENT_FLOOR in {sum(unit[0] == team for unit in units) for team in TEAMS}
    for opponent in card["opponents"]:
        team = next(t for t in TEAMS if engine.team_key(t) == opponent["key"])
        response = client.get("/api/scope", params={**SCOPE, "team": opponent["key"]})
        assert response.status_code == 200
        focus = response.json()["focus"]
        own = {unit: spots for unit, spots in units.items() if unit[0] == team}
        assert focus["n_rounds"] == len(own)
        assert focus["m_rounds"] == sum(bool(spots) for spots in own.values())
        assert focus["per_spot"] == [sum(i in spots for spots in own.values()) for i in range(len(card["spots"]))]
        assert focus["n_casts"] == sum(row[0] == team for row in rows)
        assert focus["n_series"] == len({unit[1] for unit in own})
        assert focus["floor"] == engine.OPPONENT_FLOOR
        assert focus["enough"] == (len(own) >= engine.OPPONENT_FLOOR)
        seen_enough.add(focus["enough"])
    assert seen_enough == {True, False}
    assert client.get("/api/scope", params={**SCOPE, "team": "unknown-team-key"}).status_code == 400


def test_anonymous_names_are_series_ordered_and_ids_never_leak(client, store):
    responses = [client.get("/api/scope", params=SCOPE), client.get("/api/scopes")]
    card = responses[0].json()
    responses.extend(client.get("/api/scope", params={**SCOPE, "team": op["key"]}) for op in card["opponents"])
    assert all(response.status_code == 200 for response in responses)
    for response in responses:
        serialized = json.dumps(response.json())
        assert all(team not in serialized for team in TEAMS)
    rows, _, _ = brute_casts(store, card["spots"])
    series_by_team = {team: {row[1] for row in rows if row[0] == team} for team in TEAMS}
    order = sorted(TEAMS, key=lambda team: (-len(series_by_team[team]), team))
    assert card["names"] == "anon"
    assert {op["key"]: op["label"] for op in card["opponents"]} == {
        engine.team_key(team): f"Opponent {chr(65 + i)}" for i, team in enumerate(order)
    }


def test_real_names_from_synthetic_metadata(client, store, monkeypatch):
    assert client.get("/api/scope", params=SCOPE).json()["names"] == "anon"
    meta = store.paths.meta_dir
    meta.mkdir(parents=True)
    (meta / "teams.csv").write_text("team_id,name\n" + "".join(f"{team},Synthetic Club {i}\n"
                                                              for i, team in enumerate(TEAMS)), encoding="utf-8")
    monkeypatch.setenv("LANDFALL_NAMES", "real")
    api._names.cache_clear()
    api._card.cache_clear()
    response = client.get("/api/scope", params=SCOPE)
    assert response.status_code == 200
    assert response.json()["names"] == "real"
    assert {op["label"] for op in response.json()["opponents"]} == {f"Synthetic Club {i}" for i in range(4)}


@pytest.mark.parametrize("field", ["ability", "phase", "side"])
def test_unknown_scope_component_returns_400(client, field):
    assert client.get("/api/scope", params={**SCOPE, field: "unknown"}).status_code == 400


def test_scope_without_heldout_card_returns_404(derived_dir, open_store):
    con = duckdb.connect(str(derived_dir / "setups.duckdb"))
    con.execute("UPDATE league_plans SET heldout_hit = NULL")
    con.close()
    open_store(derived_dir)
    with TestClient(api.app) as client:
        assert client.get("/api/scope", params=SCOPE).status_code == 404
        assert client.get("/api/scope", params={**SCOPE, "ability": "snake-bite"}).status_code == 404


def test_map_bounds_contain_returned_cells(client):
    assert client.get("/api/map/unknown").status_code == 404
    response = client.get("/api/map/synthmap")
    assert response.status_code == 200
    result = response.json()
    cells = result["cells"]
    assert len(cells["ix"]) == len(cells["iy"]) == len(cells["v"]) > 0
    x0, y0, x1, y1 = result["bounds_cm"]
    for ix, iy in zip(cells["ix"], cells["iy"], strict=True):
        assert x0 <= ix * result["cell_cm"] < (ix + 1) * result["cell_cm"] <= x1
        assert y0 <= iy * result["cell_cm"] < (iy + 1) * result["cell_cm"] <= y1
    assert len(result["plants"]["ix"]) == len(result["plants"]["iy"]) == len(result["plants"]["n"]) > 0


def test_health_reports_missing_and_loaded_store(tmp_path, derived_dir, open_store, monkeypatch):
    missing = tmp_path / "empty"
    missing.mkdir()
    monkeypatch.setattr(api, "Store", lambda: Store(paths=Paths(data_dir=tmp_path / "starter", derived_dir=missing)))
    with TestClient(api.app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "store_missing"
        open_store(derived_dir)
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
        assert response.json()["series_loaded"] == 2


def test_scopes_filter_and_choose_largest_post_heldout(derived_dir, open_store):
    con = duckdb.connect(str(derived_dir / "setups.duckdb"))
    # Extra metadata rows exercise filtering and the post-plant / series-count tie-breaker.
    for ability, phase, side, hit, units, series in [
        ("unknown-ability", "post", "attacker", 0.9, 9999, 2),
        ("snake-bite", "post", "attacker", None, 9998, 2),
        ("snake-bite", "pre", "attacker", 0.8, 1000, 2),
        ("snake-bite", "post", "defender", 0.7, 40, 1),
        ("shock-bolt", "post", "defender", 0.6, 40, 2),
    ]:
        con.execute("INSERT INTO league_plans VALUES (?, ?, 'synthmap', ?, 1, 1, 2, 2, ?, 0.5, 0.9, ?, ?, 'spots')",
                    [ability, phase, side, hit, units, series])
    con.close()
    store = open_store(derived_dir)
    result = engine.scopes(store)
    actual = {(s["ability"], s["phase"], s["side"]) for s in result["scopes"]}
    assert actual == {("shock-bolt", "post", "attacker"), ("shock-bolt", "post", "defender"),
                      ("snake-bite", "pre", "attacker"), ("snake-bite", "post", "defender")}
    assert all(s["ability"] in engine.ABILITIES and s["heldout_hit"] is not None for s in result["scopes"])
    assert (result["default"]["ability"], result["default"]["phase"], result["default"]["side"]) == (
        "shock-bolt", "post", "defender")
    assert result["default"]["heldout_units"] == 40


@pytest.mark.parametrize("name", ["../README", "../sql/health", "does_not_exist"])
def test_sql_rejects_names_outside_named_queries(name):
    with pytest.raises(KeyError):
        sql(name)
    assert "series_loaded" in sql("health")


# ---- P1f hardening (found by the a2a arch panel, verified before accepting)
def test_masked_null_columns_become_nan_not_garbage():
    """fetchnumpy gives a MaskedArray for a column with NULLs; the card must read those as NaN."""
    m = np.ma.masked_array([10, 20, 30], mask=[False, True, False], dtype="int64")
    out = engine._f(m)
    assert out.dtype == float and out[0] == 10 and out[2] == 30 and np.isnan(out[1])
    assert np.array_equal(engine._f(np.array([1, 2])), np.array([1.0, 2.0]))


def test_team_alias_match_ignores_case_and_separator_spacing(tmp_path):
    from api.store import _norm

    assert _norm("  Cloud9   GC ") == _norm("cloud9 gc")
    aliases = ["cloud9 white;Cloud9  GC", "Cloud9 White ;  Cloud9 GC ", "Cloud9 GC"]
    import re

    for a in aliases:
        assert _norm("Cloud9 GC") in [_norm(x) for x in re.split(r"\s*;\s*", a)]
    assert _norm("Cloud9 GC") not in [_norm(x) for x in re.split(r"\s*;\s*", "Cloud9 GCx; Other")]


def test_store_missing_answers_never_carry_the_local_folder_path(monkeypatch, caplog):
    def boom():
        raise api.StoreMissing("no store at /Users/someone/private/landfall.duckdb")

    monkeypatch.setattr(api, "Store", boom)
    c = TestClient(api.app)
    health, scopes = c.get("/api/health"), c.get("/api/scopes")
    assert health.json()["status"] == "store_missing"
    assert scopes.status_code == 503 and "make store" in scopes.json()["detail"]["fix"]
    assert "/Users/" not in health.text + scopes.text
    assert "/Users/someone/private" in caplog.text  # the person running the server still sees it


def test_missing_evidence_file_is_a_503_that_names_the_file_not_a_500(client, monkeypatch):
    def boom(name):
        raise FileNotFoundError(2, "No such file", f"/x/evidence/{name}.json")

    monkeypatch.setattr(engine, "evidence", boom)
    api._card.cache_clear()
    r = client.get("/api/scope", params={**SCOPE})
    api._card.cache_clear()
    assert r.status_code == 503 and "setups.json" in r.json()["detail"] and "make setups" in r.json()["detail"]


def test_health_reports_how_many_cloud9_ids_resolved(client):
    assert "cloud9_ids_resolved" in client.get("/api/health").json()


def test_missing_evidence_503_names_the_make_target_that_writes_that_file(client, monkeypatch):
    real = engine.evidence

    def only_timing_missing(name):
        if name == "timing":
            raise FileNotFoundError(2, "No such file", "/x/evidence/timing.json")
        return real(name)

    monkeypatch.setattr(engine, "evidence", only_timing_missing)
    api._card.cache_clear()
    r = client.get("/api/scope", params={**SCOPE})
    api._card.cache_clear()
    assert r.status_code == 503 and "timing.json" in r.json()["detail"] and "make preplant" in r.json()["detail"]
