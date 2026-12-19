"""Day-0 kill-test probes (docs/DAY0.md). Every function returns AGGREGATES ONLY.

Outputs are counts, rates, key NAMES and timings: no rows, no coordinates, no player, team or
series identifiers. That keeps the session that runs them (human or agent) on the right side of
the data licence: code reads the data, people and agents see aggregates.
"""

from __future__ import annotations

import csv
import re
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ingest.config import Paths
from ingest.stream import iter_jsonl_zst, key_paths

# Pre-registered candidate list (spec order) and the substring rules used to find each one's
# GRID ability id. Written before any data was read; the probe reports which ids each rule hit.
CANDIDATES: dict[str, tuple[str, ...]] = {
    "viper_snake_bite": ("snake",),
    "brimstone_incendiary": ("incendiary",),
    "kayo_frag": ("frag",),
    "raze_paint_shells": ("paint", "shell"),
    "sova_shock_bolt": ("shock",),
}
LOW_RATE_SPACING_MS = 700  # frame spacing above this marks a ~1 Hz series (supplement README)
SCHEMA_PASS_SHARE = 0.80   # check 1: share of candidate casts with quality ok + full interpolated state
VICTIM_HINT = re.compile(r"position|location|coord", re.I)
SOURCE_HINT = re.compile(r"abilit|weapon|damagetype|source|cause|item", re.I)


def read_series_index(paths: Paths) -> list[dict[str, str]]:
    with paths.series_csv.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def match_candidates(ability_ids: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name, needles in CANDIDATES.items():
        out[name] = sorted(a for a in ability_ids if any(n in a.lower() for n in needles))
    return out


def _full_state(rec: dict[str, Any]) -> bool:
    interp = rec.get("interpolated") or {}
    return all(isinstance(interp.get(k), dict) for k in ("position", "view", "velocity"))


def _spacing_ms(rec: dict[str, Any]) -> float | None:
    fb, fa = rec.get("frame_before"), rec.get("frame_after")
    if not (isinstance(fb, dict) and isinstance(fa, dict)):
        return None
    try:
        return float(fa["offset_ms"]) - float(fb["offset_ms"])
    except (KeyError, TypeError, ValueError):
        return None


def probe_schema(paths: Paths, *, max_series: int | None = None) -> dict[str, Any]:
    """Check 1: supplement schema completeness and quality mix, per candidate ability."""
    index = [r for r in read_series_index(paths) if (r.get("ability_supplement") or "").strip()]
    if max_series is not None:
        index = index[:max_series]
    keys: Counter[str] = Counter()
    quality: Counter[str] = Counter()
    by_ability: dict[str, Counter[str]] = defaultdict(Counter)
    series_rate: Counter[str] = Counter()
    n_records = 0
    for row in index:
        spacings: list[float] = []
        per_series: list[tuple[str, str, bool, bool]] = []
        for rec in iter_jsonl_zst(paths.data_dir / row["ability_supplement"]):
            n_records += 1
            if n_records <= 50:
                keys.update(set(key_paths(rec, max_depth=2)))
            sp = _spacing_ms(rec)
            if sp is not None:
                spacings.append(sp)
            per_series.append((rec.get("ability") or "<null>", rec.get("quality") or "<null>",
                               bool(rec.get("in_grid")), _full_state(rec)))
        low_rate = bool(spacings) and statistics.median(spacings) > LOW_RATE_SPACING_MS
        rate = "1hz" if low_rate else "5hz"
        series_rate[rate] += 1
        for ability, q, in_grid, full in per_series:
            quality[q] += 1
            c = by_ability[ability]
            c["casts"] += 1
            c[f"casts_{rate}"] += 1
            c["in_grid"] += in_grid
            if rate == "5hz":
                c["ok_full_5hz"] += (q == "ok" and full)
    matches = match_candidates(set(by_ability))
    candidates: dict[str, Any] = {}
    for name, ids in matches.items():
        tot = Counter()
        for a in ids:
            tot.update(by_ability[a])
        n5 = tot["casts_5hz"]
        share = (tot["ok_full_5hz"] / n5) if n5 else None
        candidates[name] = {
            "ability_ids": ids, "casts": tot["casts"], "casts_5hz": n5, "in_grid": tot["in_grid"],
            "ok_full_share_5hz": share,
            "pass": share is not None and share >= SCHEMA_PASS_SHARE,
        }
    return {
        "series_with_supplement": len(index),
        "series_rate": dict(series_rate),
        "records": n_records,
        "record_key_names": sorted(keys),
        "quality_mix": dict(quality),
        "abilities_seen": len(by_ability),
        "ability_cast_counts": {a: c["casts"] for a, c in sorted(by_ability.items(), key=lambda kv: -kv[1]["casts"])},
        "candidates": candidates,
        "verdict": "PASS" if any(c["pass"] for c in candidates.values()) else "FAIL",
        "threshold": f">= {SCHEMA_PASS_SHARE:.0%} of 5 Hz candidate casts with quality ok + interpolated position/view/velocity",
    }


def probe_damage(paths: Paths, *, max_series: int = 8) -> dict[str, Any]:
    """Check 2a: do player-damaged-player events carry a victim position and a source id?

    Reports, for a sample of feeds, how often each key path naming a position or a damage
    source is present on damage events (outside the bulky seriesState), plus the position-
    bearing key paths inside seriesState. Key names and shares only.
    """
    index = read_series_index(paths)[:max_series]
    n_events = 0
    event_paths: Counter[str] = Counter()
    state_paths: Counter[str] = Counter()
    for row in index:
        for env in iter_jsonl_zst(paths.data_dir / row["file"]):
            for ev in env.get("events") or []:
                if ev.get("type") != "player-damaged-player":
                    continue
                n_events += 1
                light = {k: v for k, v in ev.items() if k not in ("seriesState", "seriesStateDelta")}
                event_paths.update(set(key_paths(light, max_depth=5)))
                if n_events <= 200:
                    st = {"seriesState": ev.get("seriesState"), "seriesStateDelta": ev.get("seriesStateDelta")}
                    state_paths.update(p for p in set(key_paths(st, max_depth=8)) if VICTIM_HINT.search(p))

    def share(c: Counter[str], pred: re.Pattern[str], denom: int) -> dict[str, float]:
        return {p: round(n / denom, 4) for p, n in sorted(c.items()) if pred.search(p)} if denom else {}

    victim_on_target = {p: s for p, s in share(event_paths, VICTIM_HINT, n_events).items() if p.startswith("target")}
    return {
        "feeds_sampled": len(index),
        "damage_events": n_events,
        "position_paths_on_event": share(event_paths, VICTIM_HINT, n_events),
        "source_paths_on_event": share(event_paths, SOURCE_HINT, n_events),
        "position_paths_in_state_first200": sorted(state_paths),
        "victim_position_on_target": bool(victim_on_target),
        "note": "2a needs a victim (x,y) at event time, on the event or reconstructible within 500 ms.",
    }


def probe_ingest(paths: Paths, *, max_series: int = 3) -> dict[str, Any]:
    """Check 5: decompress + parse throughput per feed (seconds, MB compressed, envelopes)."""
    out = []
    for row in read_series_index(paths)[:max_series]:
        f = paths.data_dir / row["file"]
        t0 = time.perf_counter()
        n = sum(1 for _ in iter_jsonl_zst(f))
        out.append({"mb_compressed": round(f.stat().st_size / 1e6, 1), "envelopes": n,
                    "seconds": round(time.perf_counter() - t0, 2)})
    secs = [o["seconds"] for o in out]
    return {"feeds": out, "median_seconds_per_feed": statistics.median(secs) if secs else None}


def probe_footprint(paths: Paths) -> dict[str, Any]:
    """Index-level counts that need no feed: series with/without supplement, games per map."""
    index = read_series_index(paths)
    games = Path(paths.meta_dir / "games.csv")
    maps: Counter[str] = Counter()
    invalid = 0
    if games.exists():
        with games.open(encoding="utf-8", newline="") as fh:
            for g in csv.DictReader(fh):
                if g.get("title", "val") != "val":
                    continue
                maps[g.get("map") or "<none>"] += 1
                invalid += (str(g.get("session_valid", "")).lower() in ("false", "0"))
    return {
        "series": len(index),
        "with_supplement": sum(1 for r in index if (r.get("ability_supplement") or "").strip()),
        "games_per_map": dict(maps.most_common()),
        "games_session_invalid": invalid,
    }
