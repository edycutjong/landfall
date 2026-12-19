import json

import pytest

from ingest.config import load_paths
from scripts.day0 import probes, run
from tests.fixtures.synth import build_starter


@pytest.fixture
def paths(tmp_path):
    root = build_starter(tmp_path / "starter")
    return load_paths({"STL_DATA_DIR": str(root), "LANDFALL_DERIVED_DIR": str(tmp_path / "derived")})


def test_candidate_matching_rules():
    m = probes.match_candidates({"snake-bite", "incendiary", "fragment", "paint-shells", "shock-bolt", "x"})
    assert m["viper_snake_bite"] == ["snake-bite"]
    assert m["kayo_frag"] == ["fragment"]
    assert m["raze_paint_shells"] == ["paint-shells"]
    assert all(m.values())


def test_schema_probe_counts_and_separates_low_rate(paths):
    out = probes.probe_schema(paths)
    assert out["series_with_supplement"] == 3
    assert out["series_rate"] == {"1hz": 1, "5hz": 2}
    assert out["records"] == 120
    assert out["quality_mix"]["gap_exceeded"] == 12
    snake = out["candidates"]["viper_snake_bite"]
    assert snake["casts"] == 21 and snake["casts_5hz"] == 14
    assert 0.0 <= snake["ok_full_share_5hz"] <= 1.0
    assert "interpolated" in out["record_key_names"]


def test_damage_probe_detects_victim_position(paths):
    out = probes.probe_damage(paths)
    assert out["damage_events"] == 30  # 10 per feed x 3 feeds
    assert out["victim_position_on_target"] is True
    assert out["position_paths_on_event"]["target.state.position"] == 1.0
    assert "actor.state.damageSource" in out["source_paths_on_event"]


def test_damage_probe_reports_absence(tmp_path):
    root = build_starter(tmp_path / "s2", damage_has_position=False)
    p = load_paths({"STL_DATA_DIR": str(root), "LANDFALL_DERIVED_DIR": str(tmp_path / "d")})
    assert probes.probe_damage(p)["victim_position_on_target"] is False


def test_ingest_and_footprint(paths):
    ing = probes.probe_ingest(paths, max_series=2)
    assert len(ing["feeds"]) == 2 and ing["feeds"][0]["envelopes"] == 30
    fp = probes.probe_footprint(paths)
    assert fp["with_supplement"] == 3 and fp["games_per_map"] == {"ascent": 2, "bind": 1}


def test_runner_writes_aggregates_outside_repo(paths, monkeypatch, capsys):
    monkeypatch.setenv("STL_DATA_DIR", str(paths.data_dir))
    monkeypatch.setenv("LANDFALL_DERIVED_DIR", str(paths.derived_dir))
    assert run.main(["--checks", "footprint,schema"]) == 0
    files = list((paths.derived_dir / "day0").glob("day0-*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text())
    assert data["schema"]["verdict"] in ("PASS", "FAIL")
    # aggregates only: no synthetic player or series ids leak into the printed summary
    printed = capsys.readouterr().out
    assert "p0" not in printed.split() and "9000000" not in printed


def test_runner_rejects_unknown_check(paths, monkeypatch):
    monkeypatch.setenv("STL_DATA_DIR", str(paths.data_dir))
    monkeypatch.setenv("LANDFALL_DERIVED_DIR", str(paths.derived_dir))
    assert run.main(["--checks", "nope"]) == 2
