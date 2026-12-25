"""Derived store: one DuckDB file in ``$LANDFALL_DERIVED_DIR`` (outside the repo, never committed, never uploaded).

Built from the per-series day-0 extracts (cached outside the repo) plus one extra pass over each ability supplement for
the cast velocity, which the day-0 extract did not keep. Casts are filtered by the exact day-0 rule
(``casts_in_scope``: 5 Hz, session-valid, quality ok with full numeric state, outside rolled-back rounds) and damage by
the exact day-0 enemy filter (``damage_by_actor``), so the calibration runs on the population the day-0 gates were
pre-registered on. Nothing here prints a value: ``build`` returns row counts only.

    uv run python -m ingest.store            # ~1-2 min on 8 processes once the day-0 extracts are cached
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from ingest.config import ConfigError, Paths, load_paths
from ingest.stream import iter_jsonl_zst
from scripts.day0.checks import casts_in_scope, damage_by_actor, load_games, series_rows
from scripts.day0.extract import load_or_extract
from scripts.day0.probes import _full_state, _num

STORE_VERSION = 1
FOOTPRINT_CELL_CM = 100  # 1 m cells (spec: the landing plane is the median observed z in the landing's 1 m cell)

SCHEMA = """
CREATE TABLE meta (key VARCHAR PRIMARY KEY, value VARCHAR);
CREATE TABLE series (series_row INTEGER PRIMARY KEY, rate VARCHAR, n_casts_scoped INTEGER, n_damage INTEGER);
CREATE TABLE games (game_id VARCHAR PRIMARY KEY, series_id VARCHAR, map VARCHAR, patch VARCHAR, session_valid BOOLEAN,
                    team1_id VARCHAR, team2_id VARCHAR);
CREATE TABLE casts (cast_id BIGINT PRIMARY KEY, series_row INTEGER, game_id VARCHAR, t_ms BIGINT, player_id VARCHAR,
                    team_id VARCHAR, side VARCHAR, ability VARCHAR, round_seq INTEGER, post_plant BOOLEAN,
                    ox DOUBLE, oy DOUBLE, oz DOUBLE, view_x DOUBLE, view_y DOUBLE, view_z DOUBLE,
                    vx DOUBLE, vy DOUBLE, vz DOUBLE, bear_x DOUBLE, bear_y DOUBLE);
CREATE TABLE damage (series_row INTEGER, game_id VARCHAR, actor_id VARCHAR, t_ms BIGINT, victim_x DOUBLE, victim_y DOUBLE);
CREATE TABLE rounds (series_row INTEGER, game_id VARCHAR, round_seq INTEGER, t_start_ms BIGINT);
CREATE TABLE wins (series_row INTEGER, game_id VARCHAR, round_seq INTEGER, team_id VARCHAR, side VARCHAR);
CREATE TABLE plants (series_row INTEGER, game_id VARCHAR, t_ms BIGINT, x DOUBLE, y DOUBLE);
"""

# a module constant built from constants only (no input reaches it)
FOOTPRINT_SQL = f"""
CREATE TABLE footprint AS
SELECT g.map, CAST(floor(c.ox / {FOOTPRINT_CELL_CM}) AS INTEGER) AS ix, CAST(floor(c.oy / {FOOTPRINT_CELL_CM}) AS INTEGER) AS iy,
       count(*) AS n, median(c.oz) AS z_med
FROM casts c JOIN games g USING (game_id)
WHERE g.map IS NOT NULL
GROUP BY 1, 2, 3;
"""  # noqa: S608

COLUMNS = {
    "casts": ("cast_id", "series_row", "game_id", "t_ms", "player_id", "team_id", "side", "ability", "round_seq",
              "post_plant", "ox", "oy", "oz", "view_x", "view_y", "view_z", "vx", "vy", "vz", "bear_x", "bear_y"),
    "damage": ("series_row", "game_id", "actor_id", "t_ms", "victim_x", "victim_y"),
    "rounds": ("series_row", "game_id", "round_seq", "t_start_ms"),
    "wins": ("series_row", "game_id", "round_seq", "team_id", "side"),
    "plants": ("series_row", "game_id", "t_ms", "x", "y"),
}


def store_path(paths: Paths) -> Path:
    return paths.derived_dir / "landfall.duckdb"


def read_velocities(paths: Paths, row: dict[str, str], *, label: str) -> dict[str, tuple[float, float, float]]:
    """grid_event_id -> caster velocity (cm/s) for casts with quality ok and a full numeric interpolated state."""
    out: dict[str, tuple[float, float, float]] = {}
    supp = (row.get("ability_supplement") or "").strip()
    if not supp:
        return out
    for rec in iter_jsonl_zst(paths.data_dir / supp, label=f"supplement {label}"):
        if rec.get("quality") != "ok" or not _full_state(rec):
            continue
        v = rec["interpolated"]["velocity"]
        if all(_num(v.get(k)) for k in ("x", "y", "z")):
            out[str(rec.get("grid_event_id"))] = (float(v["x"]), float(v["y"]), float(v["z"]))
    return out


def _int_or_none(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def series_tables(paths: Paths, i: int, row: dict[str, str], games: dict[str, dict[str, str]]) -> dict[str, Any]:
    """All derived rows of one series (in memory; the caller writes them to the store)."""
    ex = load_or_extract(paths, i, row)
    abilities = {c[3] for c in ex.casts}
    scoped = casts_in_scope(i, ex, games, abilities)
    raw = {c[12]: c for c in ex.casts}
    vel = read_velocities(paths, row, label=f"#{i}") if scoped else {}
    casts = []
    for k, c in enumerate(scoped):
        r = raw.get(c.gid)
        v = vel.get(c.gid)
        if r is None or v is None or r[8] is None:
            continue
        casts.append((i * 1_000_000 + k, i, c.game, c.t, c.player, c.team, c.side, c.ability, _int_or_none(c.round_seq),
                      c.post_plant, c.ox, c.oy, r[8], r[9], r[10], r[11], *v, c.bx, c.by))
    dmg = damage_by_actor(ex)
    damage = [(i, g, a, t, x, y) for (g, a), (ts, ps) in dmg.items() for t, (x, y) in zip(ts, ps, strict=True)]
    return {
        "rate": ex.rate,
        "n_scoped": len(scoped),
        "casts": casts,
        "damage": damage if casts else [],
        "rounds": [(i, g, _int_or_none(seq), t) for g, seq, t, _s in ex.rounds],
        "wins": [(i, g, _int_or_none(seq), team, side) for g, seq, team, side in ex.wins],
        "plants": [(i, g, t, x, y) for g, t, x, y in ex.plants],
    }


def _job(args: tuple[Paths, int, dict[str, str], dict[str, dict[str, str]]]) -> tuple[int, dict[str, Any]]:
    paths, i, row, games = args
    return i, series_tables(paths, i, row, games)


def _write_csv(path: Path, rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


def build(paths: Paths, *, workers: int = 8, limit: int | None = None, offset: int = 0,
          only: list[int] | None = None) -> dict[str, Any]:
    """(Re)build the store. Returns row counts and timings only. ``only`` restricts it to these series rows (the
    ``make demo`` subset); otherwise every series with a supplement (``offset``/``limit`` for smoke runs)."""
    import duckdb

    t0 = time.perf_counter()
    games = load_games(paths)
    if only is not None:
        keep = set(only)
        rows = [(i, r) for i, r in series_rows(paths) if i in keep]
    else:
        rows = series_rows(paths)[offset:]
        rows = rows[:limit] if limit else rows
    tmp = paths.derived_dir / "tmp-store"
    tmp.mkdir(parents=True, exist_ok=True)
    buckets: dict[str, list[tuple]] = {k: [] for k in COLUMNS}
    series_meta = []
    n_scoped = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for k, (i, t) in enumerate(pool.map(_job, [(paths, i, r, games) for i, r in rows], chunksize=4), 1):
            for name in COLUMNS:
                buckets[name].extend(t[name])
            series_meta.append((i, t["rate"], len(t["casts"]), len(t["damage"])))
            n_scoped += t["n_scoped"]
            if k % 100 == 0:
                print(f"[store] {k}/{len(rows)} series in {time.perf_counter() - t0:.0f}s", file=sys.stderr)
    t_read = time.perf_counter() - t0

    dest = store_path(paths)
    part = dest.with_suffix(".building")
    part.unlink(missing_ok=True)
    con = duckdb.connect(str(part))
    con.execute(SCHEMA)
    con.executemany("INSERT INTO meta VALUES (?, ?)", [("store_version", str(STORE_VERSION)),
                                                         ("built_at", time.strftime("%Y-%m-%d %H:%M"))])
    con.executemany("INSERT INTO series VALUES (?, ?, ?, ?)", series_meta)
    con.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (gid, g.get("series_id"), g.get("map") or None, g.get("patch") or None, g.get("session_valid") == "True",
         g.get("team1_id"), g.get("team2_id")) for gid, g in games.items()])
    for name, cols in COLUMNS.items():
        if not buckets[name]:
            continue
        f = tmp / f"{name}.csv"
        _write_csv(f, buckets[name])
        types = dict(con.execute(f"SELECT column_name, data_type FROM information_schema.columns "  # noqa: S608
                                 f"WHERE table_name = '{name}'").fetchall())
        spec = "{" + ", ".join(f"'{c}': '{types[c]}'" for c in cols) + "}"
        con.execute(f"INSERT INTO {name} SELECT * FROM read_csv('{f}', header=false, delim=',', columns={spec}, "  # noqa: S608
                    f"nullstr='', quote='\"')")
        f.unlink()
    con.execute(FOOTPRINT_SQL)
    counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: S608
              for t in ("series", "games", "casts", "damage", "rounds", "wins", "plants", "footprint")}
    total = round(time.perf_counter() - t0, 1)
    con.execute("INSERT INTO meta VALUES ('build_seconds', ?)", [str(total)])
    con.close()
    part.replace(dest)
    tmp.rmdir()
    return {"rows": counts, "series_read": len(rows), "casts_scoped_day0_rule": n_scoped,
            "casts_with_velocity_share": round(counts["casts"] / n_scoped, 4) if n_scoped else None,
            "read_seconds": round(t_read, 1),
            "total_seconds": total}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None, help="N series only (smoke runs)")
    ap.add_argument("--offset", type=int, default=0, help="skip the first N series (smoke runs)")
    a = ap.parse_args(argv)
    try:
        paths = load_paths()
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(build(paths, workers=a.workers, limit=a.limit, offset=a.offset), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
