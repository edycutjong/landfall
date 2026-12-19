import pytest
import zstandard

from ingest.stream import ScrubbedParseError, iter_jsonl_zst, key_paths

SECRET = "SECRET_PLAYER_NAME_42"


def _zst(path, text):
    path.write_bytes(zstandard.ZstdCompressor().compress(text.encode()))
    return path


def test_streams_objects_and_honours_limit(tmp_path):
    f = _zst(tmp_path / "a.jsonl.zst", '{"a": 1}\n\n{"a": 2}\n{"a": 3}\n')
    assert [o["a"] for o in iter_jsonl_zst(f)] == [1, 2, 3]
    assert [o["a"] for o in iter_jsonl_zst(f, limit=2)] == [1, 2]  # limit counts objects, not lines


def test_parse_error_never_echoes_line_content(tmp_path):
    f = _zst(tmp_path / "events_9000042_grid.jsonl.zst", '{"ok": 1}\n{"name": "' + SECRET + '", broken\n')
    with pytest.raises(ScrubbedParseError) as info:
        list(iter_jsonl_zst(f, label="feed #4"))
    msg = str(info.value)
    assert msg.startswith("feed #4:2:")
    assert SECRET not in msg and "9000042" not in msg  # neither the line nor the id-bearing file name
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_non_object_line_is_rejected_without_content(tmp_path):
    f = _zst(tmp_path / "c.jsonl.zst", f'["{SECRET}"]\n')
    with pytest.raises(ScrubbedParseError) as info:
        list(iter_jsonl_zst(f))
    assert SECRET not in str(info.value)


def test_key_paths_yield_names_never_values():
    obj = {"target": {"state": {"position": {"x": 123.4}}}, "events": [{"id": SECRET}]}
    paths = set(key_paths(obj))
    assert "target.state.position.x" in paths
    assert "events[].id" in paths
    assert not any(SECRET in p or "123.4" in p for p in paths)


def test_missing_file_and_bad_frames_are_scrubbed(tmp_path):
    with pytest.raises(ScrubbedParseError) as info:
        list(iter_jsonl_zst(tmp_path / "events_9000042_grid.jsonl.zst", label="feed #1"))
    assert "9000042" not in str(info.value) and "FileNotFoundError" in str(info.value)
    bad = tmp_path / "9000043.jsonl.zst"
    bad.write_bytes(b"not a zstd frame " + SECRET.encode())
    with pytest.raises(ScrubbedParseError) as info:
        list(iter_jsonl_zst(bad, label="supplement #2"))
    assert SECRET not in str(info.value) and "9000043" not in str(info.value)


def test_invalid_utf8_is_scrubbed(tmp_path):
    f = tmp_path / "x.jsonl.zst"
    f.write_bytes(zstandard.ZstdCompressor().compress(b'{"a": "\xff\xfe ' + SECRET.encode() + b'"}\n'))
    with pytest.raises(ScrubbedParseError) as info:
        list(iter_jsonl_zst(f))
    assert SECRET not in str(info.value)


def test_id_keyed_dicts_print_as_placeholders():
    obj = {"players": {"1000042": {"kills": 1}, "d1ef0926-aaaa-bbbb-cccc-1234567890ab": {}}, "seriesStateDelta": {}}
    paths = set(key_paths(obj))
    assert "players.<id>.kills" in paths and "seriesStateDelta" in paths
    assert not any("1000042" in p or "d1ef0926" in p for p in paths)
