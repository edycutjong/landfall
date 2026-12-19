import os
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "scripts" / "guard_no_data.py"
SECRET = "SYNTHETIC_PRIVATE_CONTENT_42"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ATTR_NOSYSTEM", "1")
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@example.com")
    return tmp_path


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def write_and_stage(repo, name, content=SECRET):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    git(repo, "add", "--", name)
    return path


def guard(repo, *args):
    return subprocess.run([sys.executable, str(GUARD), *args], cwd=repo, capture_output=True, text=True)


def test_clean_repo_passes(repo):
    write_and_stage(repo, "api/meta.py")
    result = guard(repo)
    assert result.returncode == 0
    assert result.stdout == result.stderr == ""


@pytest.mark.parametrize(
    "extension",
    ["zst", "zstd", "jsonl", "ndjson", "parquet", "sqlite", "sqlite3", "duckdb", "db", "csv", "tsv", "xls", "xlsx",
     "feather", "arrow", "ipynb", "lz4", "gz", "tgz", "tar", "zip", "7z", "xz", "bz2", "pkl", "pickle", "joblib",
     "npy", "npz", "h5", "hdf5", "pt", "pth", "onnx", "safetensors", "ckpt"],
)
def test_blocked_extensions(repo, extension):
    name = f"sample.{extension.upper()}"
    write_and_stage(repo, name)
    result = guard(repo)
    assert result.returncode == 1
    assert name in result.stdout
    assert "extension" in result.stdout.lower()
    assert SECRET not in result.stdout + result.stderr


@pytest.mark.parametrize("name", ["events.jsonl.zst", "events.CSV.txt", ".csv"])
def test_double_and_hidden_extensions_are_blocked(repo, name):
    write_and_stage(repo, name)
    result = guard(repo)
    assert result.returncode == 1
    assert name in result.stdout


@pytest.mark.parametrize(
    "component",
    ["stl-hackathon-2026-grid-starter", "landfall-derived", "derived", "meta", "val-ability-supplements", "META", "Derived"],
)
def test_blocked_path_components(repo, component):
    name = f"nested/{component}/file.txt"
    write_and_stage(repo, name)
    write_and_stage(repo, "api/meta.py")
    result = guard(repo)
    assert result.returncode == 1
    assert name in result.stdout
    assert component in result.stdout
    assert "api/meta.py" not in result.stdout
    assert SECRET not in result.stdout + result.stderr


def test_staged_size_uses_index_not_worktree(repo):
    name = "large.txt"
    path = repo / name
    with path.open("wb") as file:
        file.truncate(5_000_001)
    git(repo, "add", "--", name)
    path.write_text(SECRET)
    result = guard(repo)
    assert result.returncode == 1
    assert name in result.stdout
    assert "5 MB" in result.stdout
    assert SECRET not in result.stdout + result.stderr


def test_only_staged_size_is_checked(repo):
    path = write_and_stage(repo, "small.txt")
    with path.open("wb") as file:
        file.truncate(5_000_001)
    assert guard(repo).returncode == 0


def test_size_limit_is_exclusive(repo):
    with (repo / "boundary.txt").open("wb") as file:
        file.truncate(5_000_000)
    git(repo, "add", "--", "boundary.txt")
    assert guard(repo).returncode == 0


def test_all_checks_tracked_files_even_if_not_staged(repo):
    write_and_stage(repo, "private.jsonl")
    git(repo, "commit", "-qm", "synthetic fixture")
    assert guard(repo).returncode == 0
    result = guard(repo, "--all")
    assert result.returncode == 1
    assert "private.jsonl" in result.stdout
    assert SECRET not in result.stdout + result.stderr


def test_all_ignores_untracked_files(repo):
    (repo / "untracked.csv").write_text(SECRET)
    result = guard(repo, "--all")
    assert result.returncode == 0
    assert result.stdout == result.stderr == ""


def test_all_checks_size_of_tracked_blobs(repo):
    path = repo / "large.txt"
    with path.open("wb") as file:
        file.truncate(5_000_001)
    git(repo, "add", "--", "large.txt")
    git(repo, "commit", "-qm", "synthetic large blob")
    result = guard(repo, "--all")
    assert result.returncode == 1
    assert "large.txt" in result.stdout and "5 MB" in result.stdout


def test_only_paths_rules_and_hint_are_printed(repo):
    write_and_stage(repo, "derived/private.csv")
    write_and_stage(repo, "safe.txt")
    result = guard(repo)
    assert result.returncode == 1
    assert "derived/private.csv" in result.stdout
    assert "extension" in result.stdout.lower()
    assert "component" in result.stdout.lower()
    assert "hint" in result.stdout.lower()
    assert "safe.txt" not in result.stdout
    assert SECRET not in result.stdout + result.stderr


def test_special_characters_in_path_are_safely_reported(repo):
    name = "nested/line\nbreak.csv"
    write_and_stage(repo, name)
    result = guard(repo)
    assert result.returncode == 1
    assert '"nested/line\\nbreak.csv"' in result.stdout
    assert len(result.stdout.splitlines()) == 2
    assert SECRET not in result.stdout + result.stderr


def test_running_from_subdirectory_checks_whole_repo(repo):
    write_and_stage(repo, "private.csv")
    (repo / "nested").mkdir()
    result = guard(repo / "nested")
    assert result.returncode == 1
    assert "private.csv" in result.stdout
