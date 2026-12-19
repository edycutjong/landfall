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
    (tmp_path / "starter" / "val").mkdir(parents=True)
    env = {"STL_DATA_DIR": str(tmp_path / "starter"), "LANDFALL_DERIVED_DIR": str(tmp_path / "d")}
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


def test_derived_dir_inside_data_clone_is_refused(tmp_path):
    root = build_starter(tmp_path / "starter")
    env = {"STL_DATA_DIR": str(root), "LANDFALL_DERIVED_DIR": str(root / "cache")}
    with pytest.raises(ConfigError, match="inside the GRID starter clone"):
        load_paths(env, create_derived=False)


def test_symlink_into_repo_is_refused(tmp_path):
    link = tmp_path / "sneaky"
    link.symlink_to(REPO_ROOT / "docs")
    env = {"STL_DATA_DIR": str(tmp_path), "LANDFALL_DERIVED_DIR": str(link / "derived")}
    with pytest.raises(ConfigError, match="outside the repo"):
        load_paths(env, require_data=False, create_derived=False)


def test_relative_path_resolving_into_repo_is_refused(tmp_path, monkeypatch):
    monkeypatch.chdir(REPO_ROOT)
    env = {"STL_DATA_DIR": str(tmp_path), "LANDFALL_DERIVED_DIR": "./derived"}
    with pytest.raises(ConfigError, match="outside the repo"):
        load_paths(env, require_data=False, create_derived=False)


def test_dotenv_is_read_when_env_unset(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    data, derived = tmp_path / "data", tmp_path / "d"
    (repo / ".env").write_text(f"# comment\nSTL_DATA_DIR='{data}'\nLANDFALL_DERIVED_DIR={derived}\n")
    monkeypatch.delenv("STL_DATA_DIR", raising=False)
    monkeypatch.delenv("LANDFALL_DERIVED_DIR", raising=False)
    paths = load_paths(repo_root=repo, require_data=False, create_derived=False)
    assert paths.data_dir == (tmp_path / "data").resolve() and paths.derived_dir == (tmp_path / "d").resolve()
