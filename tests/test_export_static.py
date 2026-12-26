"""The hosted demo is a frozen copy of the synthetic app: it must never be made from GRID data."""

from __future__ import annotations

import pytest

from scripts.export_static import NotSynthetic, collect, static_path

Q = {"ability": "a", "phase": "post", "map": "M 1", "side": "attacker"}


def fake_api(scope_health: str = "synthetic", scope_scopes: str = "synthetic"):
    def get(path: str):
        if path == "/api/health":
            return {"status": "ok", "scope": scope_health}
        if path == "/api/scopes":
            return {"scope": scope_scopes, "scopes": [Q]}
        if path.startswith("/api/scope?"):
            return None if "team=B" in path else {"opponents": [{"key": "A"}, {"key": "B"}], "asked": path}
        if path in ("/api/scout/scopes", "/api/habit/scopes"):
            return {"scopes": []}
        return {"path": path}

    return get


@pytest.mark.parametrize(("health", "scopes"),
                         [("full", "full"), ("demo", "synthetic"), ("synthetic", "full"), ("", "synthetic")])
def test_export_refuses_anything_but_the_synthetic_scope(health, scopes):
    with pytest.raises(NotSynthetic):
        collect(fake_api(health, scopes))


def test_every_scope_and_opponent_pair_is_saved_and_missing_ones_are_left_out():
    files = collect(fake_api())
    assert "api/scope/a.M_1.post.attacker.json" in files
    assert "api/scope/a.M_1.post.attacker.A.json" in files
    assert "api/scope/a.M_1.post.attacker.B.json" not in files
    assert "api/map/M 1.json" in files


def test_file_names_do_not_depend_on_query_order():
    for path in ("/api/scope?side=attacker&map=X", "/api/scope?map=X&side=attacker"):
        assert static_path(path) == "api/scope/X.attacker.json"
    assert static_path("/api/scopes") == "api/scopes.json"
