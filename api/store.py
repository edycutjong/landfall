"""Read-only access to the derived store (outside the repo) and the named queries in ``sql/``.

Every UI card is backed by a file in ``sql/`` that a person can open in DataGrip against the same DuckDB files; the API
loads and runs those same files, so there is one source of truth per card. Nothing here writes to the store.
"""

from __future__ import annotations

import csv
import json
import re
import threading
from functools import cache
from pathlib import Path
from typing import Any

import duckdb

from ingest.config import Paths, evidence_dir, load_paths, self_team

REPO = Path(__file__).resolve().parents[1]
SQL_DIR = REPO / "sql"
EVIDENCE_DIR = evidence_dir()


class StoreMissing(RuntimeError):
    """The derived store has not been built yet (``make store`` / ``make setups``)."""


@cache
def sql(name: str) -> str:
    path = SQL_DIR / f"{name}.sql"
    if not path.is_file() or path.parent != SQL_DIR:
        raise KeyError(name)
    return path.read_text()


def _norm(s: str | None) -> str:
    """Team-name comparison key: case, runs of spaces and spaces around the list separator never decide a match."""
    return " ".join((s or "").split()).casefold()


def evidence(name: str) -> dict[str, Any]:
    return json.loads((EVIDENCE_DIR / f"{name}.json").read_text())


class Store:
    """One DuckDB connection with ``lf`` (landfall.duckdb) and ``su`` (setups.duckdb) attached read-only."""

    def __init__(self, paths: Paths | None = None) -> None:
        self.paths = paths or load_paths(require_data=False, create_derived=False)
        lf = self.paths.derived_dir / "landfall.duckdb"
        su = self.paths.derived_dir / "setups.duckdb"
        missing = [p for p in (lf, su) if not p.is_file()]
        if missing:
            raise StoreMissing(", ".join(p.name for p in missing))
        self.con = duckdb.connect(":memory:")
        # paths come from the user's own config, quoted by DuckDB's literal rules (single quotes doubled)
        for alias, path in (("lf", lf), ("su", su)):
            quoted = str(path).replace("'", "''")
            self.con.execute(f"ATTACH '{quoted}' AS {alias} (READ_ONLY)")
        self._lock = threading.Lock()

    def query(self, name: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        with self._lock:
            cur = self.con.execute(sql(name), params or {})
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]

    def numpy(self, name: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            return self.con.execute(sql(name), params or {}).fetchnumpy()

    def team_names(self) -> dict[str, str]:
        """team_id -> display name from the starter's ``meta/teams.csv`` (read at runtime, never copied)."""
        path = self.paths.meta_dir / "teams.csv"
        if not path.is_file():
            return {}
        with path.open(newline="") as fh:
            return {r["team_id"]: (r.get("name") or r.get("title") or r["team_id"]) for r in csv.DictReader(fh)}

    def cloud9_ids(self) -> set[str]:
        """Cloud9 Game Changers team id(s), resolved from ``meta/teams.csv`` ``name`` + ``other_names`` (never from the
        broadcast ``teams`` string), the same rule as the day-0 check 3b. On the synthetic scope: the invented home
        team (``ingest.config.self_team``)."""
        path = self.paths.meta_dir / "teams.csv"
        if not path.is_file():
            return set()
        me = _norm(self_team())
        with path.open(newline="") as fh:
            return {t["team_id"] for t in csv.DictReader(fh) if t.get("title", "val") == "val" and (
                _norm(t.get("name")) == me
                or me in [_norm(x) for x in re.split(r"\s*;\s*", t.get("other_names") or "")])}
