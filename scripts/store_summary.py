"""Aggregate summary of the derived store -> ``evidence/store.json`` (counts only; no rows, ids or coordinates).

    uv run python -m scripts.store_summary
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from ingest.config import ConfigError, load_paths
from ingest.store import store_path
from model.evidence import CALIBRATED
from scripts.day0.checks import GATES

OUT = Path(__file__).resolve().parent.parent / "evidence" / "store.json"


def summary(con) -> dict:
    q = lambda sql, *a: con.execute(sql, list(a)).fetchall()  # noqa: E731
    rows = {t: q(f"SELECT count(*) FROM {t}")[0][0]  # noqa: S608 - fixed table names
            for t in ("series", "games", "casts", "damage", "rounds", "wins", "plants", "footprint")}
    rate = dict(q("SELECT rate, count(*) FROM series GROUP BY 1 ORDER BY 1"))
    per = {}
    for name in CALIBRATED:
        ab = GATES[name].ability
        n, s, g = q("SELECT count(*), count(DISTINCT series_row), count(DISTINCT game_id) FROM casts WHERE ability = ?", ab)[0]
        maps = q("SELECT count(DISTINCT g.map) FROM casts c JOIN games g USING (game_id) WHERE c.ability = ?", ab)[0][0]
        post = q("SELECT count(*) FROM casts WHERE ability = ? AND post_plant", ab)[0][0]
        per[name] = {"ability": ab, "casts": n, "series": s, "games": g, "maps": maps, "post_plant_casts": post}
    fp = q("SELECT count(DISTINCT map), count(*), median(n) FROM footprint")[0]
    return {
        "rows": rows,
        "series_by_rate": rate,
        "series_with_in_scope_casts": q("SELECT count(*) FROM series WHERE n_casts_scoped > 0")[0][0],
        "distinct_abilities": q("SELECT count(DISTINCT ability) FROM casts")[0][0],
        "calibrated_abilities": per,
        "footprint": {"maps": fp[0], "cells_1m": fp[1], "median_casts_per_cell": fp[2]},
        "scope_rule": "day-0 casts_in_scope: 5 Hz, session-valid, quality ok + full numeric state, outside rolled-back rounds",
    }


def main() -> int:
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    import duckdb

    con = duckdb.connect(str(store_path(paths)), read_only=True)
    res = summary(con)
    built = con.execute("SELECT value FROM meta WHERE key = 'built_at'").fetchone()[0]
    secs = con.execute("SELECT value FROM meta WHERE key = 'build_seconds'").fetchone()
    res["store_build_seconds_8_processes"] = float(secs[0]) if secs else None
    con.close()
    res["store_built_at"] = built
    res["ran_at"] = time.strftime("%Y-%m-%d %H:%M")
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
