"""Synthetic stand-in for the GRID data starter, built in a temp dir at test time.

Every value is invented. It mirrors only the documented LAYOUT and field names (starter README,
supplement README), with realistic id SHAPES (numeric strings, UUIDs) so tests can prove that no
id ever reaches the probes' output.
"""

from __future__ import annotations

import csv
import json
import math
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


# ==================================================================================================================
# Synthetic LEAGUE for `make demo-synthetic`: a whole fake starter rich enough for the real pipeline (extract -> store
# -> setups -> timing -> calibrate -> ellipse -> app) to produce cards. Every map, team, player, cast, round, plant
# and damage event below is INVENTED. The two maps are invented two-site layouts (rectangles), not any real map.
# Teams throw from a few recurring spots part of the time (league-wide habits + each team's own), at spot-typical
# times after the plant, and from anywhere near the site the rest of the time. Habit strength is modest, but the
# synthetic verdicts are not matched to evidence/: the post-plant cards read 'same as league', and both pre-plant cards
# read as a team habit, which the real data did not support (docs/SETUPS.md).
# ==================================================================================================================

SYNTH_HOME_TEAM = "Home (synthetic)"
SYNTH_EVENT = "Synthetic League 2099"
SYNTH_TEAMS = (SYNTH_HOME_TEAM, "Synthetic Alpha", "Synthetic Bravo", "Synthetic Charlie", "Synthetic Delta",
               "Synthetic Echo", "Synthetic Foxtrot", "Synthetic Golf")
SYNTH_ABILITIES = {"shock-bolt": (20.0, 4.5, 0.2, 3.0), "snake-bite": (15.0, 3.5, 0.4, 4.0)}  # range, radius, dt window
P_LEAGUE_SPOT = 0.17      # share of a cast's origins drawn from the league-wide habit spots
# ... from the casting team's own spot: weak on purpose, so the every-team post-plant verdict is not a team habit
# (synthetic: same_as_league; real post-plant snake bite: no_habit, docs/SETUPS.md); the home team's own habit is
# stronger (P_HOME_SPOT) for the self-scout tab
P_TEAM_SPOT = 0.03
P_HOME_SPOT = 0.22
SPOT_SIGMA_M = 0.8
P_EVIDENCED = 0.35        # share of casts followed by enemy damage near where the throw came down


class SynthMap:
    """An invented two-site layout. ``rects``: (x0, y0, x1, y1, floor_z_cm, traffic weight), metres."""

    def __init__(self, name: str, rects: list[tuple], sites: dict[str, tuple[float, float, float]],
                 att_spawn: tuple[float, float], def_spawn: tuple[float, float]) -> None:
        self.name, self.rects, self.sites, self.att, self.dfn = name, rects, sites, att_spawn, def_spawn
        self._w = [(r[2] - r[0]) * (r[3] - r[1]) * r[5] for r in rects]

    def contains(self, x: float, y: float) -> bool:
        return any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in self.rects)

    def floor(self, x: float, y: float) -> float:
        return max((r[4] for r in self.rects if r[0] <= x <= r[2] and r[1] <= y <= r[3]), default=0.0)

    def sample(self, rng: random.Random) -> tuple[float, float]:
        r = rng.choices(self.rects, weights=self._w)[0]
        return rng.uniform(r[0], r[2]), rng.uniform(r[1], r[3])

    def near_site(self, rng: random.Random, site: str, side: str, rmin: float, rmax: float,
                  tries: int = 400) -> tuple[float, float]:
        """A walkable point rmin..rmax m from the site centre, on the side's own approach (closer to its spawn)."""
        cx, cy, _ = self.sites[site]
        home = self.att if side == "attacker" else self.dfn
        d_site = math.hypot(cx - home[0], cy - home[1])
        for _ in range(tries):
            a, d = rng.uniform(0, 2 * math.pi), rng.uniform(rmin, rmax)
            x, y = cx + d * math.cos(a), cy + d * math.sin(a)
            if self.contains(x, y) and math.hypot(x - home[0], y - home[1]) < d_site + 4.0:
                return x, y
        return cx, cy


SYNTH_PLACEABLES = ("trapwire", "alarmbot", "shear", "trademark")   # before the plant only

SYNTH_MAPS = (
    SynthMap("meridian", [
        (-40, -46, 38, -36, 0, 0.5),      # attacker spawn
        (-38, -36, -28, 6, 0, 1.6),       # A main
        (-46, -26, -38, -12, 0, 0.8),     # A lobby
        (-40, 6, -20, 22, 60, 2.6),       # A site
        (-20, 9, -5, 14, 30, 1.6),        # A link
        (-5, -34, 5, 32, 30, 1.4),        # mid lane
        (-9, -6, 9, 6, 30, 1.8),          # mid court
        (5, 10, 22, 15, 30, 1.6),         # B link
        (22, 8, 40, 26, 0, 2.6),          # B site
        (29, -36, 37, 8, 0, 1.6),         # B main
        (37, -28, 46, -16, 0, 0.8),       # B lobby
        (-32, 22, -24, 38, 60, 1.0),      # A defender link
        (25, 26, 33, 38, 0, 1.0),         # B defender link
        (-32, 38, 33, 46, 30, 0.5),       # defender spawn
    ], {"A": (-30.0, 14.0, 60.0), "B": (31.0, 17.0, 0.0)}, att_spawn=(0.0, -41.0), def_spawn=(0.0, 42.0)),
    SynthMap("saltworks", [
        (-44, -40, -30, 30, 0, 0.5),      # attacker spawn (west)
        (-30, 18, 8, 26, 0, 1.6),         # A long
        (8, 14, 26, 34, 80, 2.6),         # A site (north-east)
        (-30, -6, 12, 2, 40, 1.4),        # mid hall
        (12, -10, 22, 4, 40, 1.2),        # mid exit
        (-30, -34, 6, -26, 0, 1.6),       # B long
        (6, -40, 26, -20, 0, 2.6),        # B site (south-east)
        (-12, -26, -4, -6, 20, 1.0),      # B connector
        (-8, 2, 0, 18, 40, 1.0),          # A connector
        (26, -30, 34, 30, 40, 0.9),       # defender rotate
        (34, -16, 44, 16, 40, 0.5),       # defender spawn (east)
    ], {"A": (17.0, 24.0, 80.0), "B": (16.0, -30.0, 0.0)}, att_spawn=(-37.0, -5.0), def_spawn=(39.0, 0.0)),
)


def _cm(v: float) -> float:
    return round(v * 100.0, 1)


def _unit(rng: random.Random, bear: float, pitch_deg: float) -> dict[str, float]:
    p = math.radians(pitch_deg)
    return {"x": round(math.cos(bear) * math.cos(p), 5), "y": round(math.sin(bear) * math.cos(p), 5),
            "z": round(math.sin(p), 5)}


def _spots(rng: random.Random, m: SynthMap, site: str, side: str, phase: str, ability: str, n: int,
           taken: list[tuple[float, float]], *, min_sep: float = 7.0) -> list[dict]:
    rng_ab = SYNTH_ABILITIES[ability][0]
    out = []
    for _ in range(200):
        if len(out) == n:
            break
        x, y = m.near_site(rng, site, side, 6.0, rng_ab + 6.0)
        if all(math.hypot(x - a, y - b) >= min_sep for a, b in taken):
            taken.append((x, y))
            t0 = rng.uniform(2.0, 24.0) if phase == "post" else rng.uniform(4.0, 40.0)
            out.append({"x": x, "y": y, "t0": t0, "t1": t0 + rng.uniform(2.5, 6.0), "aim": rng.uniform(0.0, 2.5)})
    return out


def build_league(root: Path, *, n_series: int = 60, rounds_per_game: int = 20, seed: int = 2099) -> Path:
    """Write the synthetic league starter under ``root``; returns ``root``. Deterministic for a given seed."""
    rng = random.Random(seed)
    uid = lambda: str(uuid.UUID(int=rng.getrandbits(128)))  # noqa: E731
    team_ids = [str(71000 + 37 * i) for i in range(len(SYNTH_TEAMS))]
    players = {t: [str(5200000 + 11 * (k * 5 + j)) for j in range(5)] for k, t in enumerate(team_ids)}
    # habit spots: league-wide (shared by every team) and per team, per (map, site, side, phase, ability)
    league: dict[tuple, list[dict]] = {}
    own: dict[tuple, list[dict]] = {}
    for m in SYNTH_MAPS:
        for site in m.sites:
            for side in ("attacker", "defender"):
                for phase in ("pre", "post"):
                    for ab in SYNTH_ABILITIES:
                        taken: list[tuple[float, float]] = []
                        league[(m.name, site, side, phase, ab)] = _spots(rng, m, site, side, phase, ab, 3, taken)
                        for t in team_ids:
                            own[(t, m.name, site, side, phase, ab)] = _spots(rng, m, site, side, phase, ab, 1,
                                                                             taken, min_sep=4.0)
    # placeables (docs/SETUPS.md addendum B) draw from their own generator, so the thrown abilities stay as they were
    prng = random.Random(seed + 1)
    puid = lambda: str(uuid.UUID(int=prng.getrandbits(128)))  # noqa: E731
    placed: dict[tuple, list[tuple[float, float]]] = {}
    for m in SYNTH_MAPS:
        for side in ("attacker", "defender"):
            for ab in SYNTH_PLACEABLES:
                pts = [m.near_site(prng, site, side, 4.0, 18.0) for site in m.sites for _ in range(2)]
                placed[(m.name, side, ab)] = pts
                for t in team_ids:
                    placed[(t, m.name, side, ab)] = [m.near_site(prng, prng.choice(list(m.sites)), side, 4.0, 18.0)]
    pairs = [(a, b) for i, a in enumerate(team_ids) for b in team_ids[i + 1:]]
    rng.shuffle(pairs)
    series_rows, game_rows, team_rows = [], [], []
    for s in range(n_series):
        sid = f"{4400000 + 13 * s}"
        t1, t2 = pairs[s % len(pairs)]
        if s % 3 == 0 and team_ids[0] not in (t1, t2):   # the home team plays a few more series than the rest
            t2 = team_ids[0]
        base_ms = 4_070_908_800_000 + s * 86_400_000   # 2099-01-01 + s days
        envs: list[tuple[int, dict]] = []
        sup: list[tuple[int, str]] = []
        maps = list(SYNTH_MAPS)
        rng.shuffle(maps)
        for gk, m in enumerate(maps):
            gid = f"{6600000 + 29 * (2 * s + gk)}"
            g0 = base_ms + gk * 3_600_000
            score = {t1: 0, t2: 0}
            for seq in range(1, rounds_per_game + 1):
                att, dfn = (t1, t2) if seq <= rounds_per_game // 2 else (t2, t1)
                side_of = {att: "attacker", dfn: "defender"}
                rs = g0 + (seq - 1) * 110_000
                envs.append((rs, {"type": "game-started-round", "actor": {"type": "game", "id": gid},
                                  "target": {"type": "round", "id": uid(), "state": {"sequenceNumber": seq}}}))
                site = rng.choice(list(m.sites))
                planted = rng.random() < 0.62
                tp = rs + int(rng.uniform(55, 95) * 1000) if planted else None
                if planted:
                    cx, cy, _ = m.sites[site]
                    px, py = cx + rng.gauss(0, 2.2), cy + rng.gauss(0, 2.2)
                    envs.append((tp, {"type": "player-completed-plantBomb",
                                      "actor": {"type": "player", "id": players[att][rng.randrange(5)],
                                                "state": {"side": "attacker", "teamId": att,
                                                          "game": {"position": {"x": _cm(px), "y": _cm(py)}}}},
                                      "target": {"type": "game", "id": gid}}))
                for team in (att, dfn):
                    side = side_of[team]
                    for ab, (gate_rng, _rad, dtmin, dtmax) in SYNTH_ABILITIES.items():
                        caster = players[team][0 if ab == "shock-bolt" else 1]
                        for phase in ("pre", "post") if planted else ("pre",):
                            n_casts = rng.choices((0, 1, 2), weights=(0.3, 0.5, 0.2))[0]
                            for _ in range(n_casts):
                                p_own = P_HOME_SPOT if team == team_ids[0] else P_TEAM_SPOT
                                u = rng.random()
                                spot = None
                                if u < P_LEAGUE_SPOT:
                                    spot = rng.choices(league[(m.name, site, side, phase, ab)], weights=(5, 3, 2))[0]
                                elif u < P_LEAGUE_SPOT + p_own:
                                    spot = own[(team, m.name, site, side, phase, ab)][0]
                                if spot:
                                    x, y = rng.gauss(spot["x"], SPOT_SIGMA_M), rng.gauss(spot["y"], SPOT_SIGMA_M)
                                    if not m.contains(x, y):
                                        x, y = spot["x"], spot["y"]
                                    dt = rng.uniform(spot["t0"], spot["t1"])
                                    jitter = spot["aim"]
                                    speed = 15.0
                                else:
                                    x, y = m.near_site(rng, site, side, 3.0, gate_rng + 8.0)
                                    dt = rng.uniform(1.5, 32.0) if phase == "post" else rng.uniform(3.0, 50.0)
                                    jitter = 9.0
                                    speed = rng.uniform(0, 520)
                                if phase == "post":
                                    t = tp + int(dt * 1000)
                                else:
                                    t = rs + 30_000 + int(dt * 1000)
                                    if tp is not None and t >= tp:
                                        t = tp - rng.randint(300, 4000)
                                cx, cy, _ = m.sites[site]
                                bear = math.atan2(cy - y, cx - x) + math.radians(rng.gauss(0, jitter))
                                view = _unit(rng, bear, rng.uniform(8, 32))
                                z = m.floor(x, y) + 120.0
                                hv = rng.uniform(0, 2 * math.pi)
                                vel = {"x": round(speed * math.cos(hv), 1), "y": round(speed * math.sin(hv), 1),
                                       "z": 0.0}
                                pos = {"x": _cm(x), "y": _cm(y), "z": round(z, 1)}
                                gev = uid()
                                before = -rng.randint(10, 190)
                                sup.append((t, json.dumps({
                                    "series_id": sid, "game_id": gid, "grid_event_id": gev, "in_grid": True,
                                    "occurred_at": _iso(t), "player_id": caster, "ability": ab, "slot": "ABILITY_1",
                                    "charges_consumed": 1,
                                    "frame_before": {"offset_ms": before, "position": pos, "view": view, "velocity": vel},
                                    "frame_after": {"offset_ms": before + 200, "position": pos, "view": view,
                                                    "velocity": vel},
                                    "interpolated": {"weight": 0.5, "position": pos, "view": view, "velocity": vel},
                                    "quality": "ok" if rng.random() < 0.96 else "gap_exceeded"})))
                                envs.append((t, {"id": gev, "type": "player-used-ability",
                                                 "actor": {"type": "player", "id": caster,
                                                           "state": {"side": side, "teamId": team}},
                                                 "target": {"type": "ability", "id": ab}}))
                                if rng.random() < P_EVIDENCED:   # enemy hurt near where the throw came down
                                    r_land = min(max(rng.gauss(gate_rng * 0.92, 3.0), 4.0), gate_rng + 12)
                                    lx = x + r_land * math.cos(bear) + rng.gauss(0, 1.2)
                                    ly = y + r_land * math.sin(bear) + rng.gauss(0, 1.2)
                                    enemy = dfn if team == att else att
                                    envs.append((t + int(rng.uniform(dtmin + 0.1, dtmax - 0.2) * 1000),
                                                 _damage(players[team][0 if ab == "shock-bolt" else 1], side, x, y,
                                                         players[enemy][rng.randrange(5)], side_of[enemy], lx, ly)))
                for team in (att, dfn):
                    for j, ab in enumerate(SYNTH_PLACEABLES):
                        if prng.random() > 0.55:
                            continue
                        side, u = side_of[team], prng.random()
                        if u < 0.68:
                            hx, hy = (prng.choices(placed[(m.name, side, ab)], weights=(5, 2, 4, 1))[0] if u < 0.5
                                      else placed[(team, m.name, side, ab)][0])
                            x, y = prng.gauss(hx, SPOT_SIGMA_M), prng.gauss(hy, SPOT_SIGMA_M)
                            if not m.contains(x, y):
                                x, y = hx, hy
                        else:
                            x, y = m.near_site(prng, prng.choice(list(m.sites)), side, 3.0, 24.0)
                        t = rs + int(prng.uniform(6, 40) * 1000)   # always before the earliest plant (55 s)
                        view, gev = _unit(prng, prng.uniform(-math.pi, math.pi), 5.0), puid()
                        still = {"x": 0.0, "y": 0.0, "z": 0.0}
                        pos = {"x": _cm(x), "y": _cm(y), "z": round(m.floor(x, y) + 120.0, 1)}
                        state = {"position": pos, "view": view, "velocity": still}
                        who = players[team][1 + j]
                        sup.append((t, json.dumps({
                            "series_id": sid, "game_id": gid, "grid_event_id": gev, "in_grid": True,
                            "occurred_at": _iso(t), "player_id": who, "ability": ab, "slot": "ABILITY_1",
                            "charges_consumed": 1, "frame_before": {"offset_ms": -100, **state},
                            "frame_after": {"offset_ms": 100, **state}, "interpolated": {"weight": 0.5, **state},
                            "quality": "ok"})))
                        envs.append((t, {"id": gev, "type": "player-used-ability",
                                         "actor": {"type": "player", "id": who, "state": {"side": side, "teamId": team}},
                                         "target": {"type": "ability", "id": ab}}))
                # gunfights all over the map: the map's walkable silhouette comes from where victims stood
                for _ in range(rng.randint(18, 24)):
                    a_team = rng.choice((att, dfn))
                    v_team = dfn if a_team == att else att
                    ax, ay = m.sample(rng)
                    vx, vy = m.sample(rng)
                    envs.append((rs + rng.randint(25_000, 105_000),
                                 _damage(players[a_team][rng.randrange(2, 5)], side_of[a_team], ax, ay,
                                         players[v_team][rng.randrange(5)], side_of[v_team], vx, vy)))
                winner = att if (planted and rng.random() < 0.6) or (not planted and rng.random() < 0.3) else dfn
                score[winner] += 1
                envs.append((rs + 108_000, {"type": "team-won-round",
                                            "actor": {"type": "team", "id": winner, "state": {"side": side_of[winner]}},
                                            "target": {"type": "round", "id": uid(), "state": {"sequenceNumber": seq}}}))
            game_rows.append({"title": "val", "series_id": sid, "game_id": gid, "map": m.name, "patch": "99.01",
                              "session": "1", "session_valid": "True", "team1_id": t1, "team2_id": t2,
                              "team1_score": score[t1], "team2_score": score[t2]})
        envs.sort(key=lambda e: e[0])
        lines = []
        for k, (t, ev) in enumerate(envs, 1):
            ev = {"id": ev.pop("id", None) or uid(), "action": ev["type"].split("-")[1], "occurredAt": _iso(t), **ev,
                  "seriesState": {}, "seriesStateDelta": {}, "includesFullState": False}
            lines.append(json.dumps({"id": uid(), "correlationId": uid(), "occurredAt": _iso(t), "seriesId": sid,
                                     "sequenceNumber": k, "events": [ev]}))
        _write_zst(root / "val" / f"events_{sid}_grid.jsonl.zst", lines)
        _write_zst(root / "val-ability-supplements" / f"{sid}.jsonl.zst", [x for _, x in sorted(sup)])
        names = {t: n for t, n in zip(team_ids, SYNTH_TEAMS, strict=True)}
        series_rows.append({"series_id": sid, "event": SYNTH_EVENT, "stage": "Regular season",
                            "scheduled_start": _iso(base_ms), "teams": f"{names[t1]} vs {names[t2]}",
                            "file": f"val/events_{sid}_grid.jsonl.zst",
                            "ability_supplement": f"val-ability-supplements/{sid}.jsonl.zst"})
    for t, n in zip(team_ids, SYNTH_TEAMS, strict=True):
        team_rows.append({"team_id": t, "name": n, "title": "val", "other_names": ""})
    for name, rows in (("val/series.csv", series_rows), ("meta/games.csv", game_rows), ("meta/teams.csv", team_rows)):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    (root / "SYNTHETIC.txt").write_text("Every file in this folder is invented by tests/fixtures/synth.py "
                                        "(build_league). It is not GRID data.\n", encoding="utf-8")
    return root


def _iso(ms: int) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


def _damage(actor: str, a_side: str, ax: float, ay: float, victim: str, v_side: str, vx: float, vy: float) -> dict:
    def ent(pid: str, side: str, x: float, y: float) -> dict:
        return {"type": "player", "id": pid, "state": {"side": side, "game": {"position": {"x": _cm(x), "y": _cm(y)}}}}

    return {"type": "player-damaged-player", "actor": ent(actor, a_side, ax, ay), "target": ent(victim, v_side, vx, vy)}
