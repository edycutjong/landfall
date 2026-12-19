"""Synthetic stand-in for the GRID data starter, built in a temp dir at test time.

Every value is invented. It mirrors only the documented LAYOUT and field names (starter README,
supplement README), so the pipeline can be tested in CI without the licensed data.
"""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

import zstandard

ABILITIES = ["snake-bite", "incendiary", "fragment", "paint-shells", "shock-bolt", "toxic-screen"]


def _write_zst(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(r) + "\n" for r in rows).encode()
    path.write_bytes(zstandard.ZstdCompressor().compress(data))


def _vec(rng: random.Random, scale: float = 1000.0) -> dict[str, float]:
    return {"x": rng.uniform(-scale, scale), "y": rng.uniform(-scale, scale), "z": rng.uniform(0, 300)}


def _frame(rng: random.Random, offset_ms: int) -> dict:
    return {"offset_ms": offset_ms, "position": _vec(rng), "view": _vec(rng, 1.0), "velocity": _vec(rng, 500)}


def build_starter(root: Path, *, n_series: int = 3, casts_per_series: int = 40, low_rate_series: int = 1,
                  damage_has_position: bool = True, seed: int = 7) -> Path:
    """Write a tiny fake starter under ``root`` and return its path."""
    rng = random.Random(seed)
    series_rows, game_rows = [], []
    for s in range(n_series):
        sid = f"9{s:06d}"
        low = s < low_rate_series
        spacing = 1000 if low else 200
        sup = []
        for c in range(casts_per_series):
            q = "ok" if c % 10 else "gap_exceeded"
            before = -rng.randint(1, spacing - 1)
            sup.append({
                "series_id": sid, "game_id": f"g{s}", "grid_event_id": f"e{s}-{c}", "in_grid": c % 7 != 0,
                "occurred_at": f"2025-01-01T00:{c // 60:02d}:{c % 60:02d}.000Z", "player_id": f"p{c % 10}",
                "ability": ABILITIES[c % len(ABILITIES)], "slot": "ABILITY_1", "charges_consumed": 1,
                "frame_before": _frame(rng, before), "frame_after": _frame(rng, before + spacing),
                "interpolated": {"weight": 0.5, "position": _vec(rng), "view": _vec(rng, 1.0), "velocity": _vec(rng)},
                "quality": q,
            })
        _write_zst(root / "val-ability-supplements" / f"{sid}.jsonl.zst", sup)
        envs = []
        for e in range(30):
            target: dict = {"type": "player", "id": f"p{e % 10}", "state": {"health": 50}}
            if damage_has_position:
                target["state"]["position"] = {"x": 1.0, "y": 2.0}
            ev_type = "player-damaged-player" if e % 3 == 0 else "player-used-ability"
            envs.append({"id": f"env{e}", "correlationId": "c", "occurredAt": "2025-01-01T00:00:00.000Z",
                         "seriesId": sid, "sequenceNumber": e + 1,
                         "events": [{"id": f"ev{e}", "type": ev_type, "action": ev_type.split("-")[1],
                                     "actor": {"type": "player", "id": "p0", "state": {"damageSource": "x"}},
                                     "target": target, "seriesState": {"games": [{"map": {"name": "m"}}]},
                                     "seriesStateDelta": {}, "includesFullState": False}]})
        _write_zst(root / "val" / f"events_{sid}_grid.jsonl.zst", envs)
        series_rows.append({"series_id": sid, "event": "Synthetic Cup", "stage": "Groups",
                            "scheduled_start": "2025-01-01T00:00:00Z", "teams": "Team A vs Team B",
                            "file": f"val/events_{sid}_grid.jsonl.zst",
                            "ability_supplement": f"val-ability-supplements/{sid}.jsonl.zst"})
        game_rows.append({"title": "val", "series_id": sid, "game_id": f"g{s}", "map": ["ascent", "bind"][s % 2],
                          "session_valid": "true"})
    for name, rows in (("val/series.csv", series_rows), ("meta/games.csv", game_rows)):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return root
