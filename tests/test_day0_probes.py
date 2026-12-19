import json
import re

import pytest

from ingest.config import load_paths
from scripts.day0 import probes, run
from tests.fixtures.synth import EVENT_NAME, PLAYER_IDS, TEAM_NAMES, build_starter, series_id

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-", re.I)


def _paths(tmp_path, name="starter", **kw):
    root = build_starter(tmp_path / name, **kw)
    return load_paths({"STL_DATA_DIR": str(root), "LANDFALL_DERIVED_DIR": str(tmp_path / f"{name}-derived")})


@pytest.fixture
def paths(tmp_path):
    return _paths(tmp_path)


def _run_all(paths, monkeypatch, capsys, *extra):
    monkeypatch.setenv("STL_DATA_DIR", str(paths.data_dir))
    monkeypatch.setenv("LANDFALL_DERIVED_DIR", str(paths.derived_dir))
    rc = run.main(list(extra))
    printed = capsys.readouterr().out
    files = sorted((paths.derived_dir / "day0").glob("day0-*.json"))
    return rc, printed, json.loads(files[-1].read_text())


def _assert_no_ids(text):
    for pid in PLAYER_IDS:
        assert pid not in text
    for s in range(3):
        assert series_id(s) not in text
    for name in (*TEAM_NAMES, EVENT_NAME):
        assert name not in text
    assert not UUID.search(text)


def test_candidate_matching_rules():
    m = probes.match_candidates({"snake-bite", "incendiary", "fragment", "paint-shells", "shock-bolt", "x"})
    assert m["viper_snake_bite"] == ["snake-bite"]
    assert m["kayo_frag"] == ["fragment"]
    assert m["raze_paint_shells"] == ["paint-shells"]
    assert all(m.values())


def test_sample_series_round_robins_across_events():
    rows = [{"event": "A", "n": str(i)} for i in range(5)] + [{"event": "B", "n": "b"}]
    picked = probes.sample_series(rows, 2)
    assert {r["event"] for r in picked} == {"A", "B"}
    assert probes.sample_series(rows, None) == rows
    assert probes.sample_series(rows, 3) == probes.sample_series(rows, 3)  # seeded: reproducible


def test_term_rejects_id_like_values():
    assert probes.term("toxic-screen") == "toxic-screen"
    assert probes.term("1000042") == "<other>"
    assert probes.term("d1ef0926-aaaa-bbbb-cccc-1234567890ab") == "<other>"
    assert probes.term(None) == "<null>"


def test_schema_probe_counts_and_separates_low_rate(paths):
    out = probes.probe_schema(paths)
    assert out["series_with_supplement"] == 3 and out["events_covered"] == 2
    assert out["series_rate"] == {"1hz": 1, "5hz": 2}
    assert out["records"] == 120
    assert out["quality_mix"]["gap_exceeded"] == 12
    snake = out["candidates"]["viper_snake_bite"]
    assert snake["casts"] == 21 and snake["casts_5hz"] == 14
    assert snake["pass"] is False  # 14 casts < the 30-cast floor, whatever the share
    assert out["verdict"] == "FAIL"
    assert "interpolated" in out["record_key_names"]


def test_schema_probe_passes_with_enough_casts(tmp_path):
    p = _paths(tmp_path, "big", casts_per_series=200, low_rate_series=0)
    out = probes.probe_schema(p)
    assert out["candidates"]["viper_snake_bite"]["casts_5hz"] >= 30
    assert out["verdict"] == "PASS"


def test_unmatched_candidate_is_inconclusive_not_fail(tmp_path, monkeypatch):
    monkeypatch.setitem(probes.CANDIDATES, "brimstone_incendiary", ("no-such-ability",))
    out = probes.probe_schema(_paths(tmp_path))
    assert "brimstone_incendiary" in out["candidates_without_id_match"]
    assert out["verdict"] == "INCONCLUSIVE"


def test_damage_probe_present_on_event(paths):
    out = probes.probe_damage(paths, progress=False)
    assert out["damage_events"] == 30  # 10 per feed x 3 feeds
    assert out["share_victim_xy_on_event"] == 1.0
    assert out["verdict"] == "PRESENT"
    assert out["xy_paths_on_event"]["target.state.position"] == 1.0
    assert "actor.state.damageSource" in out["source_like_nonnull_paths_on_event"]


def test_damage_probe_rebuilds_within_500ms(tmp_path):
    out = probes.probe_damage(_paths(tmp_path, "r", damage_has_position=False, rebuild_gap_ms=200), progress=False)
    assert out["share_victim_xy_on_event"] == 0.0
    assert out["share_rebuilt_within_500ms"] == 1.0
    assert out["rebuild_offset_ms"]["median"] == 200
    assert out["verdict"] == "RECONSTRUCTIBLE"


def test_damage_probe_fails_when_samples_are_too_far(tmp_path):
    out = probes.probe_damage(_paths(tmp_path, "f", damage_has_position=False, rebuild_gap_ms=900), progress=False)
    assert out["share_present_or_rebuilt"] == 0.0
    assert out["verdict"] == "FAIL"


def test_ingest_and_footprint(paths):
    ing = probes.probe_ingest(paths, max_series=2)
    assert len(ing["feeds"]) == 2 and ing["feeds"][0]["envelopes"] == 30
    fp = probes.probe_footprint(paths)
    assert fp["with_supplement"] == 3 and fp["events"] == 2
    assert fp["games_per_map"] == {"ascent": 2, "bind": 1}  # the two-session game counts once
    assert fp["sessions_invalid"] == 1


def test_runner_all_checks_output_has_no_ids(paths, monkeypatch, capsys):
    rc, printed, data = _run_all(paths, monkeypatch, capsys)
    assert rc == 0
    assert set(data) >= {"footprint", "ingest", "schema", "damage"}
    assert data["damage"]["verdict"] == "PRESENT"
    _assert_no_ids(printed)
    _assert_no_ids(json.dumps(data))
    # the id-keyed dict inside seriesState surfaces only as a sanitised name
    assert "seriesState.games[].byPlayer.<id>.position" in data["damage"]["position_like_paths_in_state"]


def test_runner_records_corrupt_input_by_class_only(tmp_path, monkeypatch, capsys):
    p = _paths(tmp_path, "c", corrupt_supplement=True)
    rc, printed, data = _run_all(p, monkeypatch, capsys, "--checks", "footprint,schema")
    assert rc == 1
    assert data["schema"]["error"] == "ScrubbedParseError"
    assert data["footprint"]["series"] == 3  # earlier checks are kept
    _assert_no_ids(printed)


def test_output_validator_flags_id_like_strings():
    assert run.id_like_paths({"a": 1, "b": ["toxic-screen", "ABILITY_1"], "c": 123456, "rule": "within 500 ms"}) == []
    assert run.id_like_paths({"k": "x 1000042"}) == ["k"]
    assert run.id_like_paths({"m": {"d1ef0926-aaaa-bbbb-cccc-1234567890ab": 1}}) == ["m.<id> (key)"]
    assert run.id_like_paths({"h": ["a3f9c1e07b"]}) == ["h[]"]  # dash-less hex id


def test_runner_rejects_unknown_check(paths, monkeypatch):
    monkeypatch.setenv("STL_DATA_DIR", str(paths.data_dir))
    monkeypatch.setenv("LANDFALL_DERIVED_DIR", str(paths.derived_dir))
    assert run.main(["--checks", "nope"]) == 2


def test_damage_probe_ignores_non_position_xy_on_target(tmp_path):
    # with no position on the event and samples too far away, the decoy target.state.view must not read as PRESENT
    out = probes.probe_damage(_paths(tmp_path, "v", damage_has_position=False, rebuild_gap_ms=900), progress=False)
    assert out["xy_paths_on_event"].get("target.state.view") == 1.0
    assert out["share_victim_xy_on_event"] == 0.0 and out["verdict"] == "FAIL"


def test_stale_carried_over_position_is_not_a_new_sample(tmp_path):
    """A victim x,y repeated unchanged at the damage time must not pass for a fresh sample (offset 0)."""
    import zstandard

    p = _paths(tmp_path, "s", n_series=1)

    def env(ms, events):
        return json.dumps({"id": "e", "occurredAt": f"2099-01-01T00:00:{ms // 1000:02d}.{ms % 1000:03d}Z", "events": events})

    victim = PLAYER_IDS[2]
    sample = {"type": "game-sampled-positions", "seriesStateDelta": {"games": [{"teams": [{"players": [
        {"id": victim, "position": {"x": 5.0, "y": 6.0}}]}]}]}}
    damage = {"type": "player-damaged-player", "target": {"type": "player", "id": victim}}
    lines = [env(0, [sample]), env(1000, [sample, damage])]  # same x,y again at the damage time: stale
    feed = p.data_dir / "val" / f"events_{series_id(0)}_grid.jsonl.zst"
    feed.write_bytes(zstandard.ZstdCompressor().compress(("\n".join(lines) + "\n").encode()))
    out = probes.probe_damage(p, progress=False)
    assert out["damage_events"] == 1
    assert out["position_samples_by_root"] == {"seriesStateDelta": 1}
    assert out["share_rebuilt_within_500ms"] == 0.0 and out["verdict"] == "FAIL"


def test_sampled_schema_run_is_inconclusive_not_fail(tmp_path):
    out = probes.probe_schema(_paths(tmp_path, "smp"), max_series=1)
    assert out["series_sampled"] == 1 and out["verdict"] == "INCONCLUSIVE"
