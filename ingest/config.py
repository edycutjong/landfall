"""Path configuration and the licence guards every entry point goes through.

The GRID data is licensed per participant and must never live in, or be written into, this
repository. Two directories matter:

* ``STL_DATA_DIR`` - the user's own clone of the official data starter (read-only).
* ``LANDFALL_DERIVED_DIR`` - where derived data (DuckDB store, calibration tables) is written.

Both are refused when they resolve inside the repository, so a mis-set variable fails loudly
instead of quietly putting licensed data where ``git add`` could reach it.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = "~/Data/stl-hackathon-2026-grid-starter"
DEFAULT_DERIVED_DIR = "~/Data/landfall-derived"
# Sub-paths of the official starter that landfall reads (starter README, "Repository layout").
STARTER_EXPECTED = ("val/series.csv", "val-ability-supplements", "meta/games.csv")


class ConfigError(RuntimeError):
    """A path is missing, malformed or unsafe for licensed data."""


def _resolve(raw: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(raw))).resolve()


def is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


@dataclass(frozen=True)
class Paths:
    data_dir: Path
    derived_dir: Path

    @property
    def series_csv(self) -> Path:
        return self.data_dir / "val" / "series.csv"

    @property
    def supplements_dir(self) -> Path:
        return self.data_dir / "val-ability-supplements"

    @property
    def meta_dir(self) -> Path:
        return self.data_dir / "meta"

    def feed(self, series_id: str) -> Path:
        return self.data_dir / "val" / f"events_{series_id}_grid.jsonl.zst"

    def supplement(self, series_id: str) -> Path:
        return self.supplements_dir / f"{series_id}.jsonl.zst"


def evidence_dir(env: dict[str, str] | None = None) -> Path:
    """Where aggregate evidence JSON is written and read: ``LANDFALL_EVIDENCE_DIR`` if set, else ``evidence/`` in the
    repo. ``make demo`` points it at the demo's own derived dir so a judge's demo run never rewrites the committed
    full-scope evidence (and never dirties their clone)."""
    env = os.environ if env is None else env
    raw = env.get("LANDFALL_EVIDENCE_DIR")
    return _resolve(raw) if raw else REPO_ROOT / "evidence"


SCOPES = ("full", "demo", "synthetic")
SELF_TEAM = "Cloud9 GC"                    # the self-scout tab's subject on GRID data
SYNTHETIC_SELF_TEAM = "Home (synthetic)"   # ... and on `make demo-synthetic`'s invented league (tests/fixtures/synth.py)


def scope_name(env: dict[str, str] | None = None) -> str:
    """``demo`` when the store was built by ``make demo`` (a rule-selected subset of the judge's GRID clone),
    ``synthetic`` when built by ``make demo-synthetic`` (invented data, no GRID file read), else ``full``."""
    env = os.environ if env is None else env
    raw = env.get("LANDFALL_SCOPE", "").lower()
    return raw if raw in SCOPES else "full"


def self_team(env: dict[str, str] | None = None) -> str:
    """The self-scout team's name: Cloud9 GC on GRID data; on synthetic data an invented team, so no invented number is
    ever shown under a real team's name."""
    return SYNTHETIC_SELF_TEAM if scope_name(env) == "synthetic" else SELF_TEAM


def read_dotenv(path: Path) -> dict[str, str]:
    """Minimal ``KEY=VALUE`` reader for ``.env`` (comments and blank lines skipped, quotes stripped)."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip("'\"")
    return out


def load_paths(env: dict[str, str] | None = None, *, repo_root: Path = REPO_ROOT,
               require_data: bool = True, create_derived: bool = True) -> Paths:
    """Resolve and validate both directories.

    With ``env=None`` the process environment is used, falling back to ``.env`` in the repo root for
    unset keys. Raises ConfigError when the data clone is missing or incomplete (if ``require_data``),
    when either directory sits inside the repository, or when the derived dir sits inside the data clone.
    """
    if env is None:
        env = {**read_dotenv(repo_root / ".env"), **os.environ}
    data_dir = _resolve(env.get("STL_DATA_DIR") or DEFAULT_DATA_DIR)
    derived_dir = _resolve(env.get("LANDFALL_DERIVED_DIR") or DEFAULT_DERIVED_DIR)

    if is_inside(data_dir, repo_root):
        raise ConfigError(
            "STL_DATA_DIR points inside this repository. Clone the GRID starter next to the "
            "project, not inside it, and point STL_DATA_DIR at that clone."
        )
    if is_inside(derived_dir, repo_root):
        raise ConfigError(
            "LANDFALL_DERIVED_DIR points inside this repository. Derived data contains licensed "
            "GRID data and must be written outside the repo (default ~/Data/landfall-derived)."
        )
    if is_inside(derived_dir, data_dir):
        raise ConfigError(
            "LANDFALL_DERIVED_DIR points inside the GRID starter clone. Keep the official clone untouched and "
            "write derived data to its own directory (default ~/Data/landfall-derived)."
        )
    if require_data:
        if not data_dir.is_dir():
            raise ConfigError(
                f"STL_DATA_DIR={data_dir} does not exist. Clone the official GRID data starter and "
                "set STL_DATA_DIR to it (see .env.example)."
            )
        missing = [p for p in STARTER_EXPECTED if not (data_dir / p).exists()]
        if missing:
            raise ConfigError(
                f"STL_DATA_DIR={data_dir} does not look like the GRID starter: missing {', '.join(missing)}."
            )
    if create_derived:
        derived_dir.mkdir(parents=True, exist_ok=True)
    return Paths(data_dir=data_dir, derived_dir=derived_dir)
