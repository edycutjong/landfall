"""Day-0 kill-test probes (docs/DAY0.md). Every function returns AGGREGATES ONLY.

Outputs are counts, rates, sanitised key NAMES, validated game terms (ability ids, map names) and
timings: no rows, no coordinates, no player, team or series identifiers. Feeds are referred to by
ordinal ("feed #3"), never by file name. ``scripts/day0/run.py`` re-checks every output string
before anything is printed or written.
"""

from __future__ import annotations

import bisect
import csv
import random
import re
import statistics
import time
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from ingest.config import Paths
from ingest.stream import iter_jsonl_zst, key_paths, looks_like_id, safe_key

# Pre-registered candidate list (spec order) and the substring rules used to find each one's GRID
# ability id. Fixed before any data was read; the probe reports which ids each rule matched.
CANDIDATES: dict[str, tuple[str, ...]] = {
    "viper_snake_bite": ("snake",),
    "brimstone_incendiary": ("incendiary",),
    "kayo_frag": ("frag",),
    "raze_paint_shells": ("paint", "shell"),
    # was ("shock",), which also matched Breach's aftershock; fixed 2026-12-25 from the matched-id list,
    # before any attribution run (docs/DAY0.md)
    "sova_shock_bolt": ("shock-bolt",),
}
LOW_RATE_SPACING_MS = 700   # median frame spacing above this marks a ~1 Hz series (supplement README)
SCHEMA_PASS_SHARE = 0.80    # check 1: share of a candidate's 5 Hz casts with quality ok + full numeric state
SCHEMA_MIN_CASTS = 30       # check 1: a share on fewer 5 Hz casts than this is not a pass (same floor as check 3)
VICTIM_PASS_SHARE = 0.80    # check 2a: share of damage events with a victim x,y present or rebuilt within 500 ms
RECONSTRUCT_MS = 500
POSITION_HINT = re.compile(r"position|location|coord", re.I)
SOURCE_HINT = re.compile(r"abilit|weapon|damagetype|source|cause|item", re.I)
_TERM = re.compile(r"[A-Za-z][A-Za-z0-9 _'/-]{0,39}")


def term(s: object) -> str:
    """A game term (ability id, quality flag, map name) if it looks like one, else a placeholder."""
    t = str(s) if s is not None else "<null>"
    if t in ("<null>", "<none>") or (_TERM.fullmatch(t) and not looks_like_id(t)):
        return t
    return "<other>"


def read_series_index(paths: Paths) -> list[dict[str, str]]:
    with paths.series_csv.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def sample_series(rows: list[dict[str, str]], n: int | None) -> list[dict[str, str]]:
    """Deterministic round-robin across ``event`` strata, so a sample never comes from one event only."""
    if n is None or n >= len(rows):
        return list(rows)
    strata: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        strata[r.get("event", "")].append(r)
    rng = random.Random(0)  # noqa: S311 - sampling, not crypto; fixed seed for reproducibility
    order = []
    for k in sorted(strata):
        bucket = list(strata[k])
        rng.shuffle(bucket)
        order.append(bucket)
    out: list[dict[str, str]] = []
    i = 0
    while len(out) < n:
        for bucket in order:
            if i < len(bucket) and len(out) < n:
                out.append(bucket[i])
        i += 1
    return out


def _num(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _xy(d: object) -> bool:
    return isinstance(d, dict) and _num(d.get("x")) and _num(d.get("y"))


def _xyz(d: object) -> bool:
    return _xy(d) and _num(d.get("z"))  # type: ignore[union-attr]


def match_candidates(ability_ids: set[str]) -> dict[str, list[str]]:
    return {name: sorted(a for a in ability_ids if any(n in a.lower() for n in needles))
            for name, needles in CANDIDATES.items()}


def _full_state(rec: dict[str, Any]) -> bool:
    interp = rec.get("interpolated") or {}
    return all(_xyz(interp.get(k)) for k in ("position", "view", "velocity"))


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
    rows = [r for r in read_series_index(paths) if (r.get("ability_supplement") or "").strip()]
    index = sample_series(rows, max_series)
    keys: Counter[str] = Counter()
    quality: Counter[str] = Counter()
    by_ability: dict[str, Counter[str]] = defaultdict(Counter)
    series_rate: Counter[str] = Counter()
    n_records = 0
    for i, row in enumerate(index, start=1):
        spacings: list[float] = []
        per_series: list[tuple[str, str, bool, bool]] = []
        for j, rec in enumerate(iter_jsonl_zst(paths.data_dir / row["ability_supplement"], label=f"supplement #{i}")):
            n_records += 1
            if j < 20:
                keys.update(set(key_paths(rec, max_depth=2)))
            sp = _spacing_ms(rec)
            if sp is not None:
                spacings.append(sp)
            per_series.append((term(rec.get("ability")), term(rec.get("quality")),
                               rec.get("in_grid") is True, _full_state(rec)))
        rate = ("1hz" if statistics.median(spacings) > LOW_RATE_SPACING_MS else "5hz") if spacings else "unknown"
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
    pooled = Counter()
    for name, ids in matches.items():
        tot: Counter[str] = Counter()
        for a in ids:
            tot.update(by_ability[a])
        pooled.update(tot)
        n5 = tot["casts_5hz"]
        share = round(tot["ok_full_5hz"] / n5, 4) if n5 else None
        candidates[name] = {
            "ability_ids": ids, "casts": tot["casts"], "casts_5hz": n5, "in_grid": tot["in_grid"],
            "ok_full_share_5hz": share,
            "pass": share is not None and n5 >= SCHEMA_MIN_CASTS and share >= SCHEMA_PASS_SHARE,
        }
    unmatched = [n for n, c in candidates.items() if not c["ability_ids"]]
    if any(c["pass"] for c in candidates.values()):
        verdict = "PASS"
    elif unmatched or len(index) < len(rows):
        verdict = "INCONCLUSIVE"  # a wrong id rule, or a sampled run, must not read as a kill-test FAIL
    else:
        verdict = "FAIL"
    return {
        "series_with_supplement": len(rows),
        "series_sampled": len(index),
        "events_covered": len({r.get("event", "") for r in index}),
        "series_rate": dict(series_rate),
        "records": n_records,
        "record_key_names": sorted(keys),
        "quality_mix": dict(quality),
        "abilities_seen": len(by_ability),
        "casts_with_unreadable_ability_id": by_ability["<other>"]["casts"] if "<other>" in by_ability else 0,
        "ability_cast_counts": {a: c["casts"] for a, c in sorted(by_ability.items(), key=lambda kv: -kv[1]["casts"])},
        "candidates": candidates,
        "candidates_without_id_match": unmatched,
        "pooled_ok_full_share_5hz": round(pooled["ok_full_5hz"] / pooled["casts_5hz"], 4) if pooled["casts_5hz"] else None,
        "verdict": verdict,
        "rule": (f"PASS if >= 1 candidate has >= {SCHEMA_MIN_CASTS} casts in 5 Hz series and >= {SCHEMA_PASS_SHARE:.0%} "
                 "of them have quality ok + numeric interpolated position/view/velocity; INCONCLUSIVE if none passes "
                 "and a candidate matched no ability id or the run was sampled"),
    }


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _ms(ts: object) -> int | None:
    if not isinstance(ts, str):
        return None
    try:
        return (datetime.fromisoformat(ts.replace("Z", "+00:00")) - _EPOCH) // timedelta(milliseconds=1)
    except (ValueError, TypeError):
        return None


def _players(state: object) -> Iterator[dict]:
    """Player dicts at the documented path ``games[].teams[].players[]`` of a (partial) series state."""
    if not isinstance(state, dict):
        return
    for g in state.get("games") or []:
        for tm in (g.get("teams") or []) if isinstance(g, dict) else []:
            for pl in (tm.get("players") or []) if isinstance(tm, dict) else []:
                if isinstance(pl, dict):
                    yield pl


def _entity_xy(ent: object) -> Iterator[tuple[str, tuple[float, float], str]]:
    """(id, (x, y), where) for an actor/target/player dict: own ``position``, ``state.position`` or ``stateDelta.position``."""
    if not isinstance(ent, dict) or not isinstance(ent.get("id"), str):
        return
    for where, holder in (("position", ent), ("state", ent.get("state")), ("stateDelta", ent.get("stateDelta"))):
        pos = holder.get("position") if isinstance(holder, dict) else None
        if _xy(pos):
            yield ent["id"], (float(pos["x"]), float(pos["y"])), where


def _xy_paths(obj: Any, prefix: str = "", depth: int = 6) -> Iterator[str]:
    """Sanitised paths of dicts holding a numeric x,y (names only)."""
    if depth < 0 or not isinstance(obj, dict):
        return
    for k, v in obj.items():
        p = f"{prefix}.{safe_key(k)}" if prefix else safe_key(k)
        if _xy(v):
            yield p
        elif isinstance(v, dict):
            yield from _xy_paths(v, p, depth - 1)


def _scalar_paths(obj: Any, prefix: str = "", depth: int = 5) -> Iterator[str]:
    """Sanitised paths of NON-NULL scalar leaves (names only)."""
    if depth < 0 or not isinstance(obj, dict):
        return
    for k, v in obj.items():
        p = f"{prefix}.{safe_key(k)}" if prefix else safe_key(k)
        if isinstance(v, dict):
            yield from _scalar_paths(v, p, depth - 1)
        elif v is not None and v != "" and not isinstance(v, list):
            yield p


def probe_damage(paths: Paths, *, max_series: int = 8, progress: bool = True, heartbeat: int = 250_000) -> dict[str, Any]:
    """Check 2a: does each player-damaged-player event give the victim's x,y at event time?

    Either on the event itself (a numeric x,y at a ``target`` path ending in ``position``), or rebuilt from
    the victim's nearest position SAMPLE within 500 ms. A sample is a (player, time) at which that player's
    x,y CHANGED, read from actor/target (``position``/``state``/``stateDelta``) and from the documented
    ``games[].teams[].players[]`` path of ``seriesStateDelta`` and ``seriesState``; an unchanged, carried-over
    position is not a new sample, so a stale value cannot pass for a fresh one. Reports shares, offset
    percentiles and sanitised key names; never values or ids.
    """
    index = sample_series(read_series_index(paths), max_series)
    n_events = on_event = on_event_changed = rebuilt = 0
    offsets: list[int] = []
    xy_paths: Counter[str] = Counter()
    source_paths: Counter[str] = Counter()
    state_paths: Counter[str] = Counter()
    sample_roots: Counter[str] = Counter()
    for i, row in enumerate(index, start=1):
        t0 = time.perf_counter()
        samples: dict[str, list[int]] = defaultdict(list)
        last_xy: dict[str, tuple[float, float]] = {}
        pending: list[tuple[str, int]] = []
        feed_damage = 0
        for n_env, env in enumerate(iter_jsonl_zst(paths.data_dir / row["file"], label=f"feed #{i}"), start=1):
            if progress and n_env % heartbeat == 0:
                print(f"[day0] damage: feed #{i}/{len(index)} {n_env:,} envelopes, {time.perf_counter() - t0:.0f}s")
            t = _ms(env.get("occurredAt"))
            for ev in env.get("events") or []:
                victim_changed = False
                if t is not None:
                    found = [(pid, xy, f"{root}.{where}") for root in ("actor", "target")
                             for pid, xy, where in _entity_xy(ev.get(root))]
                    for root in ("seriesStateDelta", "seriesState"):
                        found += [(pid, xy, root) for pl in _players(ev.get(root)) for pid, xy, _ in _entity_xy(pl)]
                    tgt_id = (ev.get("target") or {}).get("id") if isinstance(ev.get("target"), dict) else None
                    for pid, xy, root in found:
                        if last_xy.get(pid) != xy:
                            last_xy[pid] = xy
                            samples[pid].append(t)
                            sample_roots[root] += 1
                            victim_changed |= pid == tgt_id
                if ev.get("type") != "player-damaged-player":
                    continue
                n_events += 1
                feed_damage += 1
                light = {k: v for k, v in ev.items() if k not in ("seriesState", "seriesStateDelta")}
                source_paths.update({p for p in set(_scalar_paths(light)) if SOURCE_HINT.search(p)})
                paths_here = set(_xy_paths(light))
                xy_paths.update(paths_here)
                if feed_damage <= 50:
                    st = {"seriesState": ev.get("seriesState"), "seriesStateDelta": ev.get("seriesStateDelta")}
                    state_paths.update(p for p in set(key_paths(st, max_depth=8)) if POSITION_HINT.search(p))
                if any(p.startswith("target") and p.endswith("position") for p in paths_here):
                    on_event += 1
                    on_event_changed += victim_changed
                else:
                    tgt = ev.get("target") or {}
                    tid = tgt.get("id") if isinstance(tgt, dict) else None
                    if isinstance(tid, str) and t is not None:
                        pending.append((tid, t))
        for times in samples.values():
            times.sort()
        for tid, t in pending:
            times = samples.get(tid)
            if not times:
                continue
            k = bisect.bisect_left(times, t)
            best = min(abs(times[j] - t) for j in (k - 1, k) if 0 <= j < len(times))
            if best <= RECONSTRUCT_MS:
                rebuilt += 1
                offsets.append(best)
        if progress:
            print(f"[day0] damage: feed #{i}/{len(index)} read in {time.perf_counter() - t0:.1f}s")

    def shares(c: Counter[str]) -> dict[str, float]:
        return {p: round(v / n_events, 4) for p, v in sorted(c.items())} if n_events else {}

    covered = (on_event + rebuilt) / n_events if n_events else 0.0
    if n_events == 0:
        verdict = "INCONCLUSIVE"
    elif on_event / n_events >= VICTIM_PASS_SHARE:
        verdict = "PRESENT"
    elif covered >= VICTIM_PASS_SHARE:
        verdict = "RECONSTRUCTIBLE"
    else:
        verdict = "FAIL"
    offsets.sort()
    return {
        "feeds_sampled": len(index),
        "events_covered": len({r.get("event", "") for r in index}),
        "damage_events": n_events,
        "share_victim_xy_on_event": round(on_event / n_events, 4) if n_events else None,
        "share_of_those_with_changed_xy": round(on_event_changed / on_event, 4) if on_event else None,
        "share_rebuilt_within_500ms": round(rebuilt / n_events, 4) if n_events else None,
        "share_present_or_rebuilt": round(covered, 4) if n_events else None,
        "rebuild_offset_ms": ({"median": statistics.median(offsets), "p90": offsets[int(0.9 * (len(offsets) - 1))]}
                              if offsets else None),
        "position_samples_by_root": dict(sample_roots),
        "xy_paths_on_event": shares(xy_paths),
        "source_like_nonnull_paths_on_event": shares(source_paths),
        "position_like_paths_in_state": sorted(state_paths),
        "verdict": verdict,
        "rule": (f"PRESENT if >= {VICTIM_PASS_SHARE:.0%} of damage events carry a numeric victim x,y (a target path ending "
                 f"in position); RECONSTRUCTIBLE if present-or-rebuilt (victim's nearest changed-position sample within "
                 f"{RECONSTRUCT_MS} ms) >= {VICTIM_PASS_SHARE:.0%}; else FAIL"),
    }


def probe_ingest(paths: Paths, *, max_series: int = 3) -> dict[str, Any]:
    """Throughput PROXY for check 5: decompress + parse of whole feeds (MB/s). Not the demo-subset rule itself."""
    out = []
    for i, row in enumerate(sample_series(read_series_index(paths), max_series), start=1):
        f = paths.data_dir / row["file"]
        t0 = time.perf_counter()
        n = sum(1 for _ in iter_jsonl_zst(f, label=f"feed #{i}"))
        secs = time.perf_counter() - t0
        mb = f.stat().st_size / 1e6
        out.append({"mb_compressed": round(mb, 1), "envelopes": n, "seconds": round(secs, 2),
                    "mb_per_s_compressed": round(mb / secs, 2) if secs else None})
    secs = [o["seconds"] for o in out]
    return {"feeds": out, "median_seconds_per_feed": statistics.median(secs) if secs else None,
            "note": "proxy only: whole feeds, no subset rule or filter; run first so the OS cache does not flatter it"}


def probe_footprint(paths: Paths) -> dict[str, Any]:
    """Index-level counts that need no feed: series with/without supplement, distinct games per map."""
    index = read_series_index(paths)
    games_csv = paths.meta_dir / "games.csv"
    maps: Counter[str] = Counter()
    seen: set[tuple[str, str]] = set()
    invalid_sessions = 0
    if games_csv.exists():
        with games_csv.open(encoding="utf-8", newline="") as fh:
            for g in csv.DictReader(fh):
                if g.get("title", "val") != "val":
                    continue
                invalid_sessions += str(g.get("session_valid", "")).strip().lower() in ("false", "0")
                key = (g.get("series_id", ""), g.get("game_id", ""))
                if key in seen:  # a game listed once per feed session
                    continue
                seen.add(key)
                maps[term(g.get("map") or "<none>")] += 1
    return {
        "series": len(index),
        "with_supplement": sum(1 for r in index if (r.get("ability_supplement") or "").strip()),
        "events": len({r.get("event", "") for r in index}),
        "games_per_map": dict(maps.most_common()),
        "sessions_invalid": invalid_sessions,
    }


EVENT_TYPES_OF_INTEREST = (
    "player-damaged-player", "player-killed-player", "player-used-ability", "game-started-round",
    "game-ended-round", "team-won-round", "player-completed-plantBomb", "round-ended-freezetime",
)
_ENUM_HINT = re.compile(r"abilit|weapon|type|source|cause|item|side|name|damage|amount|mitigated|code", re.I)


def probe_events(paths: Paths, *, max_series: int = 4) -> dict[str, Any]:
    """Schema discovery for the feed events the later checks join on (key NAMES only, plus non-null shares).

    For each event type of interest: count, the sanitised key paths outside ``seriesState``/``seriesStateDelta``
    with their non-null share, and for enum-like leaves (name matches ``_ENUM_HINT``) the most common validated
    game terms or, for numbers, only the share that is numeric. Also the key names under a full state's
    ``games[].segments[]`` (VALORANT rounds) and ``games[].map``. Never values that could be ids or coordinates.
    """
    index = sample_series(read_series_index(paths), max_series)
    type_counts: Counter[str] = Counter()
    paths_nonnull: dict[str, Counter[str]] = defaultdict(Counter)
    enum_terms: dict[str, Counter[str]] = defaultdict(Counter)
    numeric_leaf: dict[str, Counter[str]] = defaultdict(Counter)
    segment_keys: Counter[str] = Counter()
    map_keys: Counter[str] = Counter()
    full_states = 0
    for i, row in enumerate(index, start=1):
        for env in iter_jsonl_zst(paths.data_dir / row["file"], label=f"feed #{i}"):
            for ev in env.get("events") or []:
                et = term(ev.get("type"))
                type_counts[et] += 1
                st = ev.get("seriesState")
                if isinstance(st, dict) and full_states < 6 and env.get("includesFullState") is not False:
                    for g in st.get("games") or []:
                        if isinstance(g, dict) and g.get("segments"):
                            full_states += 1
                            segment_keys.update(set(key_paths({"segments": g.get("segments")}, max_depth=5)))
                            map_keys.update(set(key_paths({"map": g.get("map")}, max_depth=3)))
                            break
                if et not in EVENT_TYPES_OF_INTEREST:
                    continue
                light = {k: v for k, v in ev.items() if k not in ("seriesState", "seriesStateDelta")}
                paths_nonnull[et].update(set(_scalar_paths(light, depth=6)))
                for p, v in _leaves(light):
                    if not _ENUM_HINT.search(p.rsplit(".", 1)[-1]):
                        continue
                    if isinstance(v, bool):
                        enum_terms[f"{et}:{p}"][str(v)] += 1
                    elif isinstance(v, int | float):
                        numeric_leaf[et][p] += 1
                    elif isinstance(v, str):
                        enum_terms[f"{et}:{p}"][term(v)] += 1

    return {
        "feeds_sampled": len(index),
        "event_type_counts": dict(type_counts.most_common(60)),
        "nonnull_share_by_type": {
            et: {p: round(c / type_counts[et], 3) for p, c in sorted(cs.items())} for et, cs in paths_nonnull.items()
        },
        "enum_terms": {k: dict(c.most_common(12)) for k, c in sorted(enum_terms.items())},
        "numeric_enumlike_leaves": {et: sorted(c) for et, c in numeric_leaf.items()},
        "segment_key_names": sorted(segment_keys),
        "map_key_names": sorted(map_keys),
        "full_states_inspected": full_states,
    }


def _leaves(obj: Any, prefix: str = "", depth: int = 6) -> Iterator[tuple[str, Any]]:
    if depth < 0 or not isinstance(obj, dict):
        return
    for k, v in obj.items():
        p = f"{prefix}.{safe_key(k)}" if prefix else safe_key(k)
        if isinstance(v, dict):
            yield from _leaves(v, p, depth - 1)
        elif not isinstance(v, list) and v is not None:
            yield p, v


def probe_killsource(paths: Paths, *, max_series: int = 60) -> dict[str, Any]:
    """Which kill-source names appear under ``stateDelta.round.weaponKills`` of player-killed-player events
    (game terms: weapon or ability names), and the damage-per-event histogram of player-damaged-player
    (from the delta of ``actor.stateDelta.round.damageDealt``). Aggregates only."""
    index = sample_series(read_series_index(paths), max_series)
    kill_src: Counter[str] = Counter()
    kills = 0
    dmg_hist: Counter[str] = Counter()
    edges = (1, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 1000)
    for i, row in enumerate(index, start=1):
        prev: dict[tuple[str, str], float] = {}
        for env in iter_jsonl_zst(paths.data_dir / row["file"], label=f"feed #{i}"):
            for ev in env.get("events") or []:
                et = ev.get("type")
                if et == "player-killed-player":
                    kills += 1
                    wk = (((ev.get("actor") or {}).get("stateDelta") or {}).get("round") or {}).get("weaponKills")
                    if isinstance(wk, dict):
                        kill_src.update(term(k) for k in wk)
                    else:
                        kill_src["<none>"] += 1
                elif et == "player-damaged-player":
                    a = ev.get("actor") or {}
                    rnd = ((a.get("state") or {}).get("round") or {})
                    key = (str(a.get("id")), str(rnd.get("id")))
                    tot = rnd.get("damageDealt")
                    if not _num(tot):
                        dmg_hist["<none>"] += 1
                        continue
                    d = float(tot) - prev.get(key, 0.0)
                    prev[key] = float(tot)
                    lab = next((f"<={e}" if e < 1000 else "<=1k" for e in edges if d <= e), ">1k")
                    dmg_hist[lab if d > 0 else "<=0"] += 1
    return {
        "feeds_sampled": len(index),
        "kills": kills,
        "kill_source_names": dict(kill_src.most_common()),
        "damage_per_event_hist": dict(dmg_hist),
    }
