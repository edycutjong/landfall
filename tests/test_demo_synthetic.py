"""`make demo-synthetic`: the same pipeline and app on an invented league (tests/fixtures/synth.py), no GRID file read."""

import hashlib
import json
import os
import subprocess  # noqa: S404
import sys

import duckdb
import pytest
from fastapi.testclient import TestClient

import api.app as api
import api.store as store_mod
from api.store import Store
from ingest.config import REPO_ROOT, SELF_TEAM, SYNTHETIC_SELF_TEAM, Paths, scope_name, self_team
from ingest.store import build
from scripts import demo
from scripts.setups import PLACEABLE_ABILITIES
from tests.fixtures.synth import SYNTH_HOME_TEAM, build_league

STAGES = (["scripts.setups", "--parts", "verdict,league,product"], ["scripts.timing_summary"], ["scripts.calibrate"],
          ["scripts.ellipse"])


def test_scope_and_self_team_names():
    assert scope_name({"LANDFALL_SCOPE": "synthetic"}) == "synthetic"
    assert scope_name({"LANDFALL_SCOPE": "SYNTHETIC"}) == "synthetic"
    assert scope_name({"LANDFALL_SCOPE": "anything-else"}) == "full"
    assert self_team({}) == SELF_TEAM == "Cloud9 GC"
    assert self_team({"LANDFALL_SCOPE": "demo"}) == "Cloud9 GC"
    assert self_team({"LANDFALL_SCOPE": "synthetic"}) == SYNTHETIC_SELF_TEAM == SYNTH_HOME_TEAM
    assert "Cloud9" not in SYNTHETIC_SELF_TEAM


def _digest(root):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def test_league_is_deterministic_and_labelled(tmp_path):
    a, b = build_league(tmp_path / "a", n_series=3), build_league(tmp_path / "b", n_series=3)
    assert _digest(a) == _digest(b)
    assert "not GRID data" in (a / "SYNTHETIC.txt").read_text()
    teams = (a / "meta" / "teams.csv").read_text()
    assert SYNTH_HOME_TEAM in teams and "Cloud9" not in teams


@pytest.fixture(scope="module")
def league(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic")
    starter, derived = root / "starter", root / "derived"
    build_league(starter, n_series=24)
    (derived / "evidence").mkdir(parents=True)
    built = build(Paths(data_dir=starter, derived_dir=derived), workers=2)
    env = {**os.environ, "STL_DATA_DIR": str(starter), "LANDFALL_DERIVED_DIR": str(derived),
           "LANDFALL_EVIDENCE_DIR": str(derived / "evidence"), "LANDFALL_SCOPE": "synthetic"}
    for mod in STAGES:
        subprocess.run([sys.executable, "-m", *mod], env=env, cwd=REPO_ROOT, check=True,  # noqa: S603
                       stdout=subprocess.DEVNULL)
    return starter, derived, built


def test_real_ingest_builds_a_store_from_the_invented_feed(league):
    _, derived, built = league
    assert built["rows"]["series"] == 24 and built["rows"]["casts"] > 1000 and built["rows"]["plants"] > 0
    con = duckdb.connect(str(derived / "landfall.duckdb"), read_only=True)
    abilities = {r[0] for r in con.execute("SELECT DISTINCT ability FROM casts").fetchall()}
    sides = {r[0] for r in con.execute("SELECT DISTINCT side FROM casts").fetchall()}
    post = con.execute("SELECT avg(post_plant::INT) FROM casts WHERE ability IN ('shock-bolt', 'snake-bite')").fetchone()[0]
    invalid = con.execute("SELECT count(*) FROM games WHERE NOT session_valid").fetchone()[0]
    con.close()
    assert abilities == {"shock-bolt", "snake-bite", *PLACEABLE_ABILITIES} and sides == {"attacker", "defender"}
    assert 0.2 < post < 0.8 and invalid == 0
    setups = json.loads((derived / "evidence" / "setups.json").read_text())
    assert setups["verdict"]["shock-bolt"]["post"]["n_test_rounds"] > 0


@pytest.fixture
def client(league, monkeypatch):
    starter, derived, _ = league
    monkeypatch.setenv("LANDFALL_SCOPE", "synthetic")
    monkeypatch.delenv("LANDFALL_NAMES", raising=False)
    monkeypatch.setattr(store_mod, "EVIDENCE_DIR", derived / "evidence")
    store = Store(paths=Paths(data_dir=starter, derived_dir=derived))
    monkeypatch.setattr(api, "Store", lambda: store)
    caches = (api._store, api._names, api._map, api._card, api._scout, api._scout_scopes, api._views)
    for c in caches:
        c.cache_clear()
    with TestClient(api.app) as c:
        yield c
    for c in caches:
        c.cache_clear()


def test_app_serves_cards_labelled_synthetic_and_never_names_cloud9(client):
    health = client.get("/api/health").json()
    assert health["scope"] == "synthetic" and health["self_team"] == SYNTH_HOME_TEAM
    assert health["cloud9_ids_resolved"] == 1
    views = client.get("/api/demo/views").json()
    assert views["scope"] == "synthetic" and [v["id"] for v in views["views"]] == ["V1", "V2", "V3"]
    default = client.get("/api/scopes").json()["default"]
    card = client.get("/api/scope", params={k: default[k] for k in ("ability", "phase", "map", "side")})
    assert card.status_code == 200 and card.json()["plan_matches_store"] is True and card.json()["plan"]["k"] >= 1
    scout = client.get("/api/scout/scopes").json()
    assert scout["team"]["label"] == SYNTH_HOME_TEAM and scout["scopes"]
    s = scout["default"]
    sc = client.get("/api/scout/scope", params={k: s[k] for k in ("ability", "phase", "map", "side")})
    assert sc.status_code == 200 and sc.json()["scout"]["team"] == SYNTH_HOME_TEAM
    for body in (health, views, card.json(), scout, sc.json()):
        assert "Cloud9" not in json.dumps(body)


@pytest.fixture
def no_dotenv(monkeypatch, tmp_path):
    monkeypatch.setattr(demo, "read_dotenv", lambda _: {})
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "users-grid-clone"))   # must never be used
    monkeypatch.setenv("LANDFALL_SYNTH_DIR", str(tmp_path / "synth"))


def test_refuses_a_folder_it_did_not_make(no_dotenv, tmp_path, capsys):
    (tmp_path / "synth").mkdir()
    (tmp_path / "synth" / "keep.txt").write_text("not ours")
    assert demo.main(["--synthetic"]) == 2
    assert "SYNTHETIC.txt" in capsys.readouterr().err
    assert (tmp_path / "synth" / "keep.txt").is_file()


def test_reads_only_the_invented_starter(no_dotenv, tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "_port_free", lambda port: True)
    seen = {}

    def fake_build(paths, **kwargs):
        seen["data_dir"] = paths.data_dir
        raise SystemExit(99)

    monkeypatch.setattr("ingest.store.build", fake_build)
    with pytest.raises(SystemExit) as exc:
        demo.main(["--synthetic"])
    assert exc.value.code == 99
    assert seen["data_dir"] == tmp_path / "synth" / "starter"
    assert (tmp_path / "synth" / "SYNTHETIC.txt").is_file() and (tmp_path / "synth" / "starter" / "SYNTHETIC.txt").is_file()
    assert not (tmp_path / "users-grid-clone").exists()
