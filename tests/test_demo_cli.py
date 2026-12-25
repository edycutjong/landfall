import os
import socket
from pathlib import Path

import pytest

from ingest.config import REPO_ROOT
from scripts import demo


@pytest.fixture(autouse=True)
def isolated_demo(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "read_dotenv", lambda _: {})
    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("LANDFALL_DEMO_DIR", str(tmp_path / "demo"))

    def no_pipeline(*args, **kwargs):
        pytest.fail("the demo pipeline must not start")

    monkeypatch.setattr(demo, "select", no_pipeline)


def test_missing_data_directory(tmp_path, capsys):
    assert demo.main([]) == 2
    error = capsys.readouterr().err
    assert "STL_DATA_DIR" in error
    assert str(tmp_path / "missing") in error


def test_busy_port_after_validating_data(tmp_path, monkeypatch, capsys):
    starter = tmp_path / "starter"
    (starter / "val").mkdir(parents=True)
    (starter / "meta").mkdir()
    (starter / "val-ability-supplements").mkdir()
    (starter / "val" / "series.csv").touch()
    (starter / "meta" / "games.csv").touch()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        monkeypatch.setenv("PORT", str(port))
        assert demo.main([]) == 2
        assert "STL_DATA_DIR" in capsys.readouterr().err
        monkeypatch.setenv("STL_DATA_DIR", str(starter))
        assert demo.main([]) == 3
        error = capsys.readouterr().err
        assert str(port) in error
        assert "never falls back" in error


def test_default_demo_directory_is_outside_repo():
    assert demo.DEFAULT_DEMO_DIR == "~/Data/landfall-derived/demo"
    default = Path(os.path.expanduser(demo.DEFAULT_DEMO_DIR))
    assert default.is_relative_to(Path(os.path.expanduser("~/Data/landfall-derived")))
    assert not default.is_relative_to(REPO_ROOT)


def test_help_lists_public_options(capsys):
    with pytest.raises(SystemExit) as exc:
        demo.main(["--help"])
    assert exc.value.code == 0
    output = capsys.readouterr().out
    for option in ("--workers", "--exit-when-served", "--record"):
        assert option in output



def test_record_without_data_is_a_config_error_not_a_traceback(tmp_path, monkeypatch, capsys):
    """Found by the J6 dry run: --record with no starter clone used to exit 1 with a traceback."""
    from scripts import demo

    monkeypatch.setenv("STL_DATA_DIR", str(tmp_path / "no-data"))
    assert demo.main(["--record", str(tmp_path / "no-demo")]) == 2
    assert "STL_DATA_DIR" in capsys.readouterr().err
