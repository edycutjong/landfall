"""Day-0 checks 1b/2/3 and the extractor, on synthetic real-shaped data (no GRID data needed)."""

import json
import math
import random
from collections import Counter

import zstandard

from ingest.config import load_paths
from scripts.day0 import checks
from scripts.day0.extract import Extract, extract_series

GAME = "game-a"
GATE = checks.GATES["sova_shock_bolt"]
AB = GATE.ability


def _games(valid="True", score=(1, 1)):
    return {GAME: {"series_id": "s-a", "game_id": GAME, "map": "ascent", "session_valid": valid,
                   "team1_id": "t-1", "team2_id": "t-2", "team1_score": str(score[0]), "team2_score": str(score[1])}}


def _cast(t, player="p-1", ability=AB, ox=0.0, oy=0.0, bearing=0.0, gid=None):
    dx, dy = math.cos(bearing), math.sin(bearing)
    return (GAME, t, player, ability, True, True, ox, oy, 100.0, dx, dy, -0.1, gid or f"ev-{t}")


def _extract_with_evidence(n_casts=40, hit=True, seed=1):
    """Casts at varied origins; when ``hit``, the caster damages a victim at the predicted landing 2 s later."""
    rng = random.Random(seed)
    ex = Extract(rate="5hz")
    ex.rounds = [(GAME, 1, 0, "r1"), (GAME, 2, 10_000_000, "r2")]
    ex.wins = [(GAME, 1, "t-1", "attacker"), (GAME, 2, "t-2", "attacker")]
    for k in range(n_casts):
        t = 1_000 + k * 60_000
        b = rng.uniform(0, 2 * math.pi)
        ox, oy = rng.uniform(-5000, 5000), rng.uniform(-5000, 5000)
        ex.casts.append(_cast(t, ox=ox, oy=oy, bearing=b))
        ex.cast_side[f"ev-{t}"] = ("attacker", "t-1")
        if hit:
            lx = ox + GATE.range_m * 100 * math.cos(b) + rng.uniform(-150, 150)
            ly = oy + GATE.range_m * 100 * math.sin(b) + rng.uniform(-150, 150)
            for j in range(3):  # three hits on one victim
                ex.damage.append((GAME, t + 1_000 + 500 * j, "p-1", "v-1", ox, oy, lx + 20 * j, ly))
    return ex


def test_attribution_finds_evidence_and_placebos_stay_low():
    ex = _extract_with_evidence(n_casts=150)
    res = checks.check_attribution({0: ex}, _games())
    c = res["candidates"]["sova_shock_bolt"]
    assert c["casts_in_scope"] == 150
    assert c["evidenced_casts_A"] == 150
    assert c["pass_2b"] is True
    assert c["placebo_ratio"]["jitter"] <= 0.2
    assert c["placebo_ratio"]["rotate"] <= 0.2
    assert c["2c_noise_floor_m"] is not None and c["2c_noise_floor_m"] < 1.0
    assert res["verdict_2b"] == "PASS"


def test_no_damage_means_no_evidence():
    res = checks.check_attribution({0: _extract_with_evidence(hit=False)}, _games())
    assert res["candidates"]["sova_shock_bolt"]["evidenced_casts_A"] == 0
    assert res["verdict"] == "FAIL"


def test_damage_outside_window_or_radius_is_not_attributed():
    ex = Extract(rate="5hz")
    ex.casts = [_cast(1_000)]
    # too early (before dt_min), too late (after dt_max), wrong place (25 m off the predicted landing), other actor
    ex.damage = [(GAME, 1_100, "p-1", "v", 0, 0, 2000.0, 0.0), (GAME, 1_000 + 20_000, "p-1", "v", 0, 0, 2000.0, 0.0),
                 (GAME, 2_000, "p-1", "v", 0, 0, 2000.0, 2500.0), (GAME, 2_000, "p-other", "v", 0, 0, 2000.0, 0.0)]
    cl = checks.casts_in_scope(0, ex, _games(), {AB})
    assert checks._attribute(cl, checks.damage_by_actor(ex), GATE) == {}


def test_shared_damage_goes_to_latest_cast():
    ex = Extract(rate="5hz")
    ex.casts = [_cast(1_000, gid="a"), _cast(2_000, gid="b")]
    ex.damage = [(GAME, 3_500, "p-1", "v", 0, 0, 2000.0, 0.0)]
    cl = checks.casts_in_scope(0, ex, _games(), {AB})
    att = checks._attribute(cl, checks.damage_by_actor(ex), GATE)
    assert list(att) == [1]


def test_scope_excludes_1hz_invalid_and_bad_quality():
    ex = _extract_with_evidence(n_casts=5)
    assert len(checks.casts_in_scope(0, ex, _games(valid="False"), {AB})) == 0
    ex.rate = "1hz"
    assert len(checks.casts_in_scope(0, ex, _games(), {AB})) == 0
    ex.rate = "5hz"
    ex.casts = [c[:4] + (False,) + c[5:] for c in ex.casts]
    assert len(checks.casts_in_scope(0, ex, _games(), {AB})) == 0


def test_post_plant_flag_uses_round_plant_time():
    ex = Extract(rate="5hz")
    ex.rounds = [(GAME, 1, 0, "r1")]
    ex.plants = [(GAME, 5_000, 0.0, 0.0)]
    ex.casts = [_cast(4_000, gid="pre"), _cast(6_000, gid="post")]
    cl = checks.casts_in_scope(0, ex, _games(), {AB})
    assert [c.post_plant for c in cl] == [False, True]


def test_round_integrity_pass_and_conflict():
    ex = _extract_with_evidence(n_casts=1)
    assert checks.check_round_integrity({0: ex}, _games())["verdict"] == "PASS"
    ex.wins.append((GAME, 2, "t-1", "defender"))  # second winner for round 2
    res = checks.check_round_integrity({0: ex}, _games())
    assert res["games_with_conflicting_round_winner"] == 1
    assert res["verdict"] == "FAIL"


def test_clusters_two_spots_pass_and_null_reported():
    ex = Extract(rate="5hz")
    ex.rounds = [(GAME, r, r * 100_000, f"r{r}") for r in range(1, 41)]
    rng = random.Random(3)
    for r in range(1, 41):
        cx = 0.0 if r % 2 else 3000.0
        t = r * 100_000 + 10
        ex.casts.append(_cast(t, ox=cx + rng.gauss(0, 40), oy=rng.gauss(0, 40), gid=f"c{r}"))
    games = {GAME: {**_games()[GAME]}}
    # the same casts on a second map
    ex2 = Extract(rate="5hz", rounds=[("game-b",) + r[1:] for r in ex.rounds],
                  casts=[("game-b",) + c[1:] for c in ex.casts])
    games["game-b"] = {**games[GAME], "game_id": "game-b", "map": "bind"}
    res = checks.check_clusters({0: ex, 1: ex2}, games)
    assert res["per_ability_map"][AB]["ascent"]["clusters_5r"] == 2
    assert "null_clusters_5r" in res["per_ability_map"][AB]["ascent"]
    assert res["real_vs_null_summary"]["ability_map_pairs"] == 2
    assert res["verdict"] == "PASS"


def _feed_line(t, events):
    return json.dumps({"occurredAt": f"2099-01-01T00:00:{t:02d}.000Z", "events": events})


def test_extract_reads_real_shaped_feed_and_reversals(tmp_path):
    root = tmp_path / "starter"
    (root / "val").mkdir(parents=True)
    (root / "meta").mkdir()
    (root / "val-ability-supplements").mkdir()
    (root / "val" / "series.csv").write_text("series_id,event,file,ability_supplement\n")
    (root / "meta" / "games.csv").write_text("title\n")
    pos = {"x": 100.0, "y": 200.0}
    feed = [
        _feed_line(1, [{"type": "game-started-round", "actor": {"id": GAME},
                        "target": {"id": "r1", "state": {"sequenceNumber": 1}}}]),
        _feed_line(2, [{"type": "game-started-round", "actor": {"id": GAME},
                        "target": {"id": "rX", "state": {"sequenceNumber": 2}}}]),
        _feed_line(3, [{"type": "game-!started-round", "actor": {"id": GAME}, "target": {"id": "rX"}}]),
        _feed_line(4, [{"type": "player-used-ability", "id": "ev-1",
                        "actor": {"id": "p-1", "state": {"side": "attacker", "teamId": "t-1"}}}]),
        _feed_line(5, [{"type": "player-damaged-player",
                        "actor": {"id": "p-1", "state": {"game": {"position": pos}}, "stateDelta": {"game": {"id": "s1"}}},
                        "target": {"id": "v-1", "state": {"game": {"position": pos}}}}]),
        _feed_line(6, [{"type": "player-completed-plantBomb",
                        "actor": {"id": "p-1", "state": {"game": {"position": pos}}, "stateDelta": {"game": {"id": "s1"}}}}]),
        _feed_line(7, [{"type": "team-won-round", "actor": {"id": "t-1", "state": {"side": "attacker"},
                                                             "stateDelta": {"game": {"id": "s1"}}},
                        "target": {"state": {"sequenceNumber": 1}}}]),
    ]
    supp = [json.dumps({"game_id": GAME, "grid_event_id": "ev-1", "in_grid": True, "player_id": "p-1",
                        "occurred_at": "2099-01-01T00:00:04.000Z", "ability": "snake-bite", "quality": "ok",
                        "frame_before": {"offset_ms": -100}, "frame_after": {"offset_ms": 100},
                        "interpolated": {k: {"x": 1.0, "y": 2.0, "z": 3.0} for k in ("position", "view", "velocity")}})]
    z = zstandard.ZstdCompressor()
    (root / "val" / "f.jsonl.zst").write_bytes(z.compress(("\n".join(feed) + "\n").encode()))
    (root / "val-ability-supplements" / "s.jsonl.zst").write_bytes(z.compress((supp[0] + "\n").encode()))
    paths = load_paths({"STL_DATA_DIR": str(root), "LANDFALL_DERIVED_DIR": str(tmp_path / "derived")})
    ex = extract_series(paths, {"file": "val/f.jsonl.zst", "ability_supplement": "val-ability-supplements/s.jsonl.zst"},
                        label="#1")
    assert ex.rate == "5hz"
    assert [r[3] for r in ex.rounds] == ["r1"] and ex.reversed_rounds == 1
    assert ex.cast_side == {"ev-1": ("attacker", "t-1")}
    assert len(ex.damage) == 1 and ex.damage[0][6:8] == (100.0, 200.0)
    assert ex.void == [(GAME, ex.void[0][1], ex.void[0][2])] and ex.void[0][1] < ex.void[0][2]
    assert ex.plants == [(GAME, ex.plants[0][1], 100.0, 200.0)]
    assert ex.wins == [(GAME, 1, "t-1", "attacker")]
    assert ex.casts[0][3] == "snake-bite" and ex.casts[0][4] is True


def test_first_damage_must_come_within_flight_window():
    ex = Extract(rate="5hz")
    ex.casts = [_cast(1_000)]
    # inside dt window (<= 3.0 s) but first damage at +3.0 s exactly is allowed; push the gate: use a pool ability
    pool = checks.GATES["viper_snake_bite"]
    ex.casts = [_cast(1_000, ability=pool.ability)]
    ex.damage = [(GAME, 1_000 + 6_000, "p-1", "v", 0, 0, 1500.0, 0.0)]  # in the 8 s window, after first_max 4 s
    cl = checks.casts_in_scope(0, ex, _games(), {pool.ability})
    assert checks._attribute(cl, checks.damage_by_actor(ex), pool) == {}
    ex.damage.insert(0, (GAME, 1_000 + 2_000, "p-1", "v", 0, 0, 1500.0, 0.0))
    assert len(checks._attribute(cl, checks.damage_by_actor(ex), pool)[0]) == 2


def test_self_and_same_side_damage_is_not_evidence():
    ex = Extract(rate="5hz")
    ex.casts = [_cast(1_000)]
    hit = (GAME, 2_000, "p-1")
    ex.damage = [hit + ("p-1", 0, 0, 2000.0, 0.0, "attacker", "attacker"),      # self
                 hit + ("mate", 0, 0, 2000.0, 0.0, "attacker", "attacker"),     # same side
                 hit + ("enemy", 0, 0, 2000.0, 0.0, "attacker", "defender")]    # counts
    stats = Counter()
    dmg = checks.damage_by_actor(ex, stats)
    assert stats == {"self": 1, "same_side": 1, "kept": 1}
    att = checks._attribute(checks.casts_in_scope(0, ex, _games(), {AB}), dmg, GATE)
    assert len(att[0]) == 1


def test_rolled_back_round_window_is_dropped():
    ex = Extract(rate="5hz")
    ex.rounds = [(GAME, 1, 0, "r1")]
    ex.void = [(GAME, 500, 5_000)]   # a reversed round start at 500 ms, reversed at 5 s
    ex.casts = [_cast(1_000, gid="in-void"), _cast(6_000, gid="after")]
    ex.damage = [(GAME, 2_000, "p-1", "v", 0, 0, 2000.0, 0.0, "attacker", "defender")]
    cl = checks.casts_in_scope(0, ex, _games(), {AB})
    assert [c.t for c in cl] == [6_000]
    stats = Counter()
    checks.damage_by_actor(ex, stats)
    assert stats == {"rolled_back_round": 1}
