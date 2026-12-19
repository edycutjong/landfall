from pathlib import Path

import pytest

from ingest.config import REPO_ROOT, ConfigError, load_paths
from tests.fixtures.synth import build_starter


def test_derived_dir_inside_repo_is_refused(tmp_path):
    env = {"STL_DATA_DIR": str(tmp_path), "LANDFALL_DERIVED_DIR": str(REPO_ROOT / "derived")}
    with pytest.raises(ConfigError, match="outside the repo"):
        load_paths(env, require_data=False, create_derived=False)


def test_data_dir_inside_repo_is_refused(tmp_path):
    env = {"STL_DATA_DIR": str(REPO_ROOT / "data"), "LANDFALL_DERIVED_DIR": str(tmp_path / "d")}
    with pytest.raises(ConfigError, match="inside this repository"):
        load_paths(env, require_data=False, create_derived=False)


def test_missing_data_dir_has_a_helpful_message(tmp_path):
    env = {"STL_DATA_DIR": str(tmp_path / "nope"), "LANDFALL_DERIVED_DIR": str(tmp_path / "d")}
    with pytest.raises(ConfigError, match="does not exist"):
        load_paths(env, create_derived=False)


def test_incomplete_starter_is_refused(tmp_path):
    (tmp_path / "val").mkdir()
    env = {"STL_DATA_DIR": str(tmp_path), "LANDFALL_DERIVED_DIR": str(tmp_path / "d")}
    with pytest.raises(ConfigError, match="does not look like the GRID starter"):
        load_paths(env, create_derived=False)


def test_valid_synthetic_starter_resolves(tmp_path):
    root = build_starter(tmp_path / "starter")
    env = {"STL_DATA_DIR": str(root), "LANDFALL_DERIVED_DIR": str(tmp_path / "derived")}
    paths = load_paths(env)
    assert paths.series_csv.exists()
    assert paths.derived_dir.is_dir()
    assert paths.feed("123") == root / "val" / "events_123_grid.jsonl.zst"


def test_tilde_and_env_vars_expand(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    env = {"STL_DATA_DIR": "~/x", "LANDFALL_DERIVED_DIR": "~/y"}
    paths = load_paths(env, require_data=False, create_derived=False)
    assert paths.data_dir == Path(tmp_path / "x").resolve()
