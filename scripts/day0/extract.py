"""Day-0 extract: one pass over a series' feed + ability supplement into compact in-memory tables.

The tables are cached as one pickle per series under ``$LANDFALL_DERIVED_DIR/day0/extract/`` (outside the
repo, never committed, never printed). Nothing here prints a value: callers aggregate.

Field paths were learned from the day-0 ``events`` probe (key names only):
- ``player-used-ability``: ``id`` (= supplement ``grid_event_id``), ``actor.id``, ``actor.state.side``,
  ``actor.state.teamId``.
- ``game-started-round``: ``actor.id`` (game), ``target.id`` (round segment), ``target.state.sequenceNumber``.
- ``team-won-round``: ``actor.id`` (team), ``actor.state.side``, ``target.state.sequenceNumber``.
- ``player-completed-plantBomb``: ``actor.state.game.position``.
- ``player-damaged-player``: ``actor``/``target`` ``.id``, ``.state.game.position``, ``.state.side``.
The ``stateDelta.game.id`` on player and team events is a short per-entity state id, NOT the game id (the first
full run joined 0% of damage events on it). Feeds carry one game at a time, so wins, plants and damage take the
game id of the latest ``game-started-round`` in the stream (100% of round starts join ``meta/games.csv``).
A ``-!`` in an event type reverses an earlier event of the same kind (starter README); reversed round starts
and round wins are removed.
"""

from __future__ import annotations

import pickle
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ingest.config import Paths
from ingest.stream import iter_jsonl_zst
from scripts.day0.probes import LOW_RATE_SPACING_MS, _full_state, _ms, _num, _spacing_ms, _xy

EXTRACT_VERSION = 3  # v2: game id from the current round start; v3: damage sides + rolled-back round windows


@dataclass
class Extract:
    rate: str = "unknown"                      # "5hz" | "1hz" | "unknown" (median supplement frame spacing)
    # casts: (game_id, t_ms, player_id, ability, ok_full, in_grid, ox, oy, oz, dx, dy, dz, grid_event_id)
    casts: list[tuple] = field(default_factory=list)
    cast_side: dict[str, tuple[str, str]] = field(default_factory=dict)   # grid_event_id -> (side, team_id)
    rounds: list[tuple] = field(default_factory=list)    # (game_id, seq, t_start_ms, segment_id)
    wins: list[tuple] = field(default_factory=list)      # (game_id, seq, team_id, side)
    plants: list[tuple] = field(default_factory=list)    # (game_id, t_ms, x, y)  x/y None if absent
    # damage: (game_id, t_ms, actor_id, target_id, ax, ay, tx, ty, actor_side, target_side)
    damage: list[tuple] = field(default_factory=list)
    void: list[tuple] = field(default_factory=list)      # (game_id, t_from, t_to): a rolled-back round's window
    reversed_rounds: int = 0
    reversed_wins: int = 0
    feed_seconds: float = 0.0


def _get(d: Any, *keys: str) -> Any:
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def _pos(ent: Any) -> tuple[float | None, float | None]:
    p = _get(ent, "state", "game", "position")
    return (float(p["x"]), float(p["y"])) if _xy(p) else (None, None)


def extract_series(paths: Paths, row: dict[str, str], *, label: str) -> Extract:
    import time

    ex = Extract()
    spacings: list[float] = []
    supp = (row.get("ability_supplement") or "").strip()
    if supp:
        for rec in iter_jsonl_zst(paths.data_dir / supp, label=f"supplement {label}"):
            sp = _spacing_ms(rec)
            if sp is not None:
                spacings.append(sp)
            t = _ms(rec.get("occurred_at"))
            if t is None:
                continue
            ok_full = rec.get("quality") == "ok" and _full_state(rec)
            interp = rec.get("interpolated") or {}
            pos, view = interp.get("position") or {}, interp.get("view") or {}
            vals = [pos.get("x"), pos.get("y"), pos.get("z"), view.get("x"), view.get("y"), view.get("z")]
            nums = tuple(float(v) if _num(v) else None for v in vals)
            ex.casts.append((str(rec.get("game_id")), t, str(rec.get("player_id")), str(rec.get("ability")),
                             ok_full, rec.get("in_grid") is True, *nums, str(rec.get("grid_event_id"))))
    if spacings:
        ex.rate = "1hz" if statistics.median(spacings) > LOW_RATE_SPACING_MS else "5hz"

    t0 = time.perf_counter()
    cur_game = "None"
    for env in iter_jsonl_zst(paths.data_dir / row["file"], label=f"feed {label}"):
        t_env = _ms(env.get("occurredAt"))
        for ev in env.get("events") or []:
            et = ev.get("type")
            if not isinstance(et, str):
                continue
            t = _ms(ev.get("occurredAt")) or t_env
            if et == "player-used-ability":
                side, team = _get(ev, "actor", "state", "side"), _get(ev, "actor", "state", "teamId")
                if isinstance(ev.get("id"), str):
                    ex.cast_side[ev["id"]] = (str(side), str(team))
            elif et == "game-started-round" and t is not None:
                seq = _get(ev, "target", "state", "sequenceNumber")
                cur_game = str(_get(ev, "actor", "id"))
                ex.rounds.append((cur_game, seq, t, str(_get(ev, "target", "id"))))
            elif et == "game-!started-round":
                seg = str(_get(ev, "target", "id"))
                for k in range(len(ex.rounds) - 1, -1, -1):
                    if ex.rounds[k][3] == seg:
                        if t is not None:  # everything recorded since the reversed start belongs to no round
                            ex.void.append((ex.rounds[k][0], ex.rounds[k][2], t))
                        del ex.rounds[k]
                        ex.reversed_rounds += 1
                        break
            elif et == "team-won-round":
                ex.wins.append((cur_game, _get(ev, "target", "state", "sequenceNumber"),
                                str(_get(ev, "actor", "id")), str(_get(ev, "actor", "state", "side"))))
            elif et == "team-!won-round":
                g = cur_game
                seq = _get(ev, "target", "state", "sequenceNumber")
                for k in range(len(ex.wins) - 1, -1, -1):
                    if ex.wins[k][0] == g and ex.wins[k][1] == seq:
                        del ex.wins[k]
                        ex.reversed_wins += 1
                        break
            elif et == "player-completed-plantBomb" and t is not None:
                x, y = _pos(ev.get("actor"))
                ex.plants.append((cur_game, t, x, y))
            elif et == "player-damaged-player" and t is not None:
                ax, ay = _pos(ev.get("actor"))
                tx, ty = _pos(ev.get("target"))
                ex.damage.append((cur_game, t, str(_get(ev, "actor", "id")), str(_get(ev, "target", "id")), ax, ay, tx, ty,
                                  str(_get(ev, "actor", "state", "side")), str(_get(ev, "target", "state", "side"))))
    ex.feed_seconds = time.perf_counter() - t0
    return ex


def cache_path(paths: Paths, row_number: int) -> Path:
    return paths.derived_dir / "day0" / "extract" / f"v{EXTRACT_VERSION}-row{row_number:04d}.pkl"


def load_or_extract(paths: Paths, row_number: int, row: dict[str, str], *, refresh: bool = False) -> Extract:
    """Cached extract for the series at ``row_number`` of ``val/series.csv`` (cache lives outside the repo)."""
    p = cache_path(paths, row_number)
    if p.exists() and not refresh:
        with p.open("rb") as fh:
            return pickle.load(fh)  # noqa: S301 - our own cache file, written below
    ex = extract_series(paths, row, label=f"#{row_number}")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        pickle.dump(ex, fh, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(p)
    return ex
