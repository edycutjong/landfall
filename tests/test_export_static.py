"""The hosted demo: saved answers must come from the scope they claim, and the real ones must be safe to publish."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.export_static import ID_LIKE, Refused, collect, main, static_path

ROOT = Path(__file__).resolve().parents[1]
HOSTED = Path(os.environ.get("LANDFALL_HOSTED_DIR", "~/Data/landfall-derived/hosted")).expanduser() / "api"
author_only = pytest.mark.skipif(not HOSTED.is_dir(), reason="the results site's answers are kept outside the repo")
Q = {"ability": "a", "phase": "post", "map": "M 1", "side": "attacker"}
KEYS = {"A": "0123abcdef", "B": "fedcba3210"}


def fake_api(scope_health: str = "synthetic", scope_scopes: str = "synthetic", *, names: str = "anon", extra: str = ""):
    def get(path: str):
        if path == "/api/health":
            return {"status": "ok", "scope": scope_health, "names": names, "note": extra}
        if path == "/api/scopes":
            return {"scope": scope_scopes, "scopes": [Q]}
        if path.startswith("/api/scope?"):
            if KEYS["B"] in path:
                return None
            theirs = KEYS["A"] in path
            return {"opponents": [{"key": v, "label": f"Opponent {k}"} for k, v in KEYS.items()],
                    "casts": {"x": [101.0, 257.0], "y": [-14.0, 6.0], "team": [0, int(theirs)]},
                    "focus": {"key": KEYS["A"], "label": "Opponent A", "n_rounds": 1} if theirs else None}
        if path in ("/api/scout/scopes", "/api/habit/scopes"):
            return {"scopes": []}
        return {"path": "x"}

    return get


@pytest.mark.parametrize(("health", "scopes"), [("full", "full"), ("demo", "synthetic"), ("synthetic", "full"),
                                                ("", "synthetic")])
def test_invented_export_refuses_any_other_scope(health, scopes):
    with pytest.raises(Refused):
        collect(fake_api(health, scopes))


@pytest.mark.parametrize("scope", ["synthetic", "demo"])
def test_real_export_refuses_any_other_scope(scope):
    with pytest.raises(Refused):
        collect(fake_api(scope, scope), "full")


def test_an_opponent_is_saved_as_the_difference_from_the_league_card():
    card = collect(fake_api())["api/scope/a.M_1.post.attacker.json"]
    assert card["focus"] is None and card["casts"]["team"] == [0, 0]
    assert card["by_team"] == {KEYS["A"]: {"focus": {"key": KEYS["A"], "label": "Opponent A", "n_rounds": 1}, "casts": [1]}}
    assert "api/map/M 1.json" in collect(fake_api())


def test_real_export_replaces_team_keys_and_rounds_marks():
    files = collect(fake_api("full", "full"), "full")
    assert not any(k in json.dumps(files) for k in KEYS.values())
    card = files["api/scope/a.M_1.post.attacker.json"]
    assert list(card["by_team"]) == ["opponent-a"] and card["casts"]["x"] == [100, 260] and card["casts"]["y"] == [-10, 10]


@pytest.mark.parametrize("kw", [{"names": "real"}, {"extra": "5200011"}, {"extra": "/Users/someone/data"},
                                {"extra": "0a1b2c3d-1111-2222-3333-444455556666"}])
def test_real_export_refuses_names_ids_and_paths(kw):
    with pytest.raises(Refused):
        collect(fake_api("full", "full", **kw), "full")


def test_file_names_do_not_depend_on_query_order():
    for path in ("/api/scope?side=attacker&map=X", "/api/scope?map=X&side=attacker"):
        assert static_path(path) == "api/scope/X.attacker.json"
    assert static_path("/api/scopes") == "api/scopes.json"


def test_full_answers_are_refused_inside_the_repo():
    with pytest.raises(SystemExit):
        main(["--scope", "full", "--out", str(ROOT / "hosted")])


# ---- the results site's answers (outside the repo), checked on the author's machine before an upload

def _saved(name: str):
    return json.loads((HOSTED / name).read_text())


@author_only
def test_hosted_cards_repeat_the_committed_evidence_exactly():
    league = json.loads((ROOT / "evidence" / "setups.json").read_text())["league"]
    scopes = _saved("scopes.json")["scopes"]
    assert len(scopes) == len(list((HOSTED / "scope").glob("*.json"))) > 100
    checked = 0
    for s in scopes:
        card = _saved(f"scope/{s['ability']}.{s['map']}.{s['phase']}.{s['side']}.json")
        rows = league[s["ability"]][s["phase"]]["scopes"]
        row = next((r for r in rows if (r["map"], r["side"]) == (s["map"], s["side"])), None)
        assert card["plan_matches_store"] is True and card["plan"]["n_rounds"] == len(set(card["casts"]["unit"]))
        if row is None:   # the evidence file lists scopes with 30 or more held-out rounds
            assert card["heldout"]["n_rounds"] < 30
            continue
        checked += 1
        assert (card["heldout"]["n_rounds"], card["heldout"]["n_series"]) == (row["n_test_units"], row["n_test_series"])
        assert card["heldout"]["hit"] == pytest.approx(row["hit"], abs=0.0011)
    assert checked == sum(len(p["scopes"]) for a in league.values() for p in a.values())


@author_only
def test_hosted_answers_hold_no_id_path_or_player():
    def strings(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from strings(v)
        elif isinstance(o, list):
            for v in o:
                yield from strings(v)
        elif isinstance(o, str):
            yield o

    assert _saved("health.json")["scope"] == "full" and _saved("health.json")["names"] == "anon"
    for path in HOSTED.rglob("*.json"):
        seen = set(strings(json.loads(path.read_text())))
        assert not [s for s in seen if ID_LIKE.search(s)], path.name
        assert not seen & {"player_id", "team_id", "series_id", "game_id", "series_row", "player"}, path.name
