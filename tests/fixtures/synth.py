"""Synthetic stand-in for the GRID data starter, built in a temp dir at test time.

Every value is invented. It mirrors only the documented LAYOUT and field names (starter README,
supplement README), with realistic id SHAPES (numeric strings, UUIDs) so tests can prove that no
id ever reaches the probes' output.
"""

from __future__ import annotations

import csv
import json
import random
import uuid
from pathlib import Path

import zstandard

ABILITIES = ["snake-bite", "incendiary", "fragment", "paint-shells", "shock-bolt", "toxic-screen"]
PLAYER_IDS = [str(1000040 + i) for i in range(10)]  # numeric strings, like GRID ids
TEAM_NAMES = ("Synthetic Alpha", "Synthetic Bravo")
EVENT_NAME = "Synthetic Cup 2099"


def series_id(s: int) -> str:
    return f"{9000000 + s}"


def _write_zst(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(zstandard.ZstdCompressor().compress("".join(line + "\n" for line in lines).encode()))


def _vec(rng: random.Random, scale: float = 1000.0) -> dict[str, float]:
    return {"x": rng.uniform(-scale, scale), "y": rng.uniform(-scale, scale), "z": rng.uniform(0, 300)}


def _frame(rng: random.Random, offset_ms: int) -> dict:
    return {"offset_ms": offset_ms, "position": _vec(rng), "view": _vec(rng, 1.0), "velocity": _vec(rng, 500)}


def _ts(ms: int) -> str:
    return f"2099-01-01T00:{ms // 60000:02d}:{(ms // 1000) % 60:02d}.{ms % 1000:03d}Z"


def build_starter(root: Path, *, n_series: int = 3, casts_per_series: int = 40, low_rate_series: int = 1,
                  damage_has_position: bool = True, rebuild_gap_ms: int = 200, corrupt_supplement: bool = False,
                  seed: int = 7) -> Path:
    """Write a tiny fake starter under ``root`` and return its path.

    With ``damage_has_position=False`` the victim's x,y is absent from damage events but appears in a
    position-sample envelope ``rebuild_gap_ms`` later (so it is rebuildable iff the gap is <= 500 ms).
    """
    rng = random.Random(seed)
    series_rows, game_rows = [], []
    for s in range(n_series):
        sid = series_id(s)
        spacing = 1000 if s < low_rate_series else 200
        sup = []
        for c in range(casts_per_series):
            before = -rng.randint(1, spacing - 1)
            sup.append(json.dumps({
                "series_id": sid, "game_id": f"{8000000 + s}", "grid_event_id": str(uuid.UUID(int=rng.getrandbits(128))),
                "in_grid": c % 7 != 0, "occurred_at": _ts(c * 1000), "player_id": PLAYER_IDS[c % 10],
                "ability": ABILITIES[c % len(ABILITIES)], "slot": "ABILITY_1", "charges_consumed": 1,
                "frame_before": _frame(rng, before), "frame_after": _frame(rng, before + spacing),
                "interpolated": {"weight": 0.5, "position": _vec(rng), "view": _vec(rng, 1.0), "velocity": _vec(rng)},
                "quality": "ok" if c % 10 else "gap_exceeded",
            }))
        if corrupt_supplement:
            sup.insert(5, '{"player_id": "' + PLAYER_IDS[3] + '", broken')
        _write_zst(root / "val-ability-supplements" / f"{sid}.jsonl.zst", sup)
        envs = []
        for e in range(30):
            t = e * 2000
            victim = PLAYER_IDS[e % 10]
            # a decoy x,y that is NOT a position (aim): must never count as the victim's position
            target: dict = {"type": "player", "id": victim, "state": {"health": 50, "view": {"x": 0.1, "y": 0.9}}}
            if damage_has_position:
                target["state"]["position"] = {"x": rng.uniform(-900, 900), "y": rng.uniform(-900, 900)}
            ev_type = "player-damaged-player" if e % 3 == 0 else "player-used-ability"
            envs.append(json.dumps({
                "id": str(uuid.UUID(int=rng.getrandbits(128))), "correlationId": str(uuid.UUID(int=rng.getrandbits(128))),
                "occurredAt": _ts(t), "seriesId": sid, "sequenceNumber": len(envs) + 1,
                "events": [{"id": str(uuid.UUID(int=rng.getrandbits(128))), "type": ev_type, "action": ev_type.split("-")[1],
                            "actor": {"type": "player", "id": PLAYER_IDS[0], "state": {"damageSource": "synthetic"}},
                            "target": target,
                            # an id-KEYED dict, the shape that would leak ids through naive key printing
                            "seriesState": {"games": [{"map": {"name": "m"},
                                                           "byPlayer": {victim: {"kills": 1,
                                                                                 "position": {"x": 0.0, "y": 0.0}}}}]},
                            "seriesStateDelta": {}, "includesFullState": False}],
            }))
            if not damage_has_position and ev_type == "player-damaged-player":
                envs.append(json.dumps({
                    "id": str(uuid.UUID(int=rng.getrandbits(128))), "correlationId": "c", "occurredAt": _ts(t + rebuild_gap_ms),
                    "seriesId": sid, "sequenceNumber": len(envs) + 1,
                    "events": [{"id": str(uuid.UUID(int=rng.getrandbits(128))), "type": "game-sampled-positions",
                                "action": "sampled", "actor": {"type": "game", "id": "g"}, "target": {"type": "game", "id": "g"},
                                "seriesStateDelta": {"games": [{"teams": [{"players": [
                                    {"id": victim, "position": {"x": 1.5, "y": -2.5}}]}]}]},
                                "seriesState": {}, "includesFullState": False}],
                }))
        _write_zst(root / "val" / f"events_{sid}_grid.jsonl.zst", envs)
        series_rows.append({"series_id": sid, "event": EVENT_NAME if s % 2 == 0 else "Synthetic Open 2099",
                            "stage": "Groups", "scheduled_start": "2099-01-01T00:00:00Z",
                            "teams": f"{TEAM_NAMES[0]} vs {TEAM_NAMES[1]}",
                            "file": f"val/events_{sid}_grid.jsonl.zst",
                            "ability_supplement": f"val-ability-supplements/{sid}.jsonl.zst"})
        game_rows.append({"title": "val", "series_id": sid, "game_id": f"{8000000 + s}", "map": ["ascent", "bind"][s % 2],
                          "session": "1", "session_valid": "true"})
    # one game listed in two feed sessions (second session invalid): must count once per map
    game_rows.append({**game_rows[0], "session": "2", "session_valid": "false"})
    for name, rows in (("val/series.csv", series_rows), ("meta/games.csv", game_rows)):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return root
