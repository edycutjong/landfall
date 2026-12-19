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
    assert [o["a"] for o in iter_jsonl_zst(f, limit=2)] == [1]  # line 2 is blank


def test_parse_error_never_echoes_line_content(tmp_path):
    f = _zst(tmp_path / "b.jsonl.zst", '{"ok": 1}\n{"name": "' + SECRET + '", broken\n')
    with pytest.raises(ScrubbedParseError) as info:
        list(iter_jsonl_zst(f))
    msg = str(info.value)
    assert "b.jsonl.zst:2" in msg
    assert SECRET not in msg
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
