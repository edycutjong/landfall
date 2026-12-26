"""The coach card for one scope (ability x phase x map x side), computed from the derived store.

The league plan is recomputed here with the SAME code and the same row order as ``scripts/setups.py`` (``find_spots``
then ``greedy_cover``) so that every dot on the chart carries the label that produced the printed counts; the result is
checked against the stored product table (``plan_matches_store``) and the card refuses to draw if they differ.

Everything returned is an aggregate or a chart mark for the local app. Team ids never leave this module: an opponent is
addressed by an opaque key and shown under a display label (anonymous by default, see ``names``).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

import numpy as np

from ingest.config import scope_name, self_team
from model import selfscout
from model import setups as S

from .store import Store, evidence

# Placeables first: the utility Cloud9 said coaches ask for first (docs/SETUPS.md addendum B). For them a spot is where
# the player STOOD while placing the device, never where the device is.
ABILITIES = {
    "trapwire": {"label": "Trapwire", "agent": "Cypher", "kind": "placed"},
    "alarmbot": {"label": "Alarmbot", "agent": "Killjoy", "kind": "placed"},
    "shear": {"label": "Shear", "agent": "Vyse", "kind": "placed"},
    "trademark": {"label": "Trademark", "agent": "Chamber", "kind": "placed"},
    "shock-bolt": {"label": "Shock bolt", "agent": "Sova", "kind": "thrown"},
    "snake-bite": {"label": "Snake bite", "agent": "Viper", "kind": "thrown"},
}


def _placed(ability: str) -> bool:
    return ABILITIES[ability]["kind"] == "placed"


PHASES = {"post": "after the plant", "pre": "before the plant"}
SIDES = {"attacker": "Attack", "defender": "Defense"}
OPPONENT_FLOOR = 5          # rounds: below this an opponent's count is shown as "too few rounds", never as a share
OPPONENT_LIST = 14          # opponent chips offered per scope (most series first)
CENTRE_TOL_CM = 1.0


def _f(a: Any) -> np.ndarray:
    """A float array where a NULL is NaN. DuckDB's ``fetchnumpy`` returns a MaskedArray for a column with NULLs, and
    ``np.asarray(masked, dtype=float)`` would drop the mask and keep whatever sits under it."""
    return np.ma.filled(np.ma.asarray(a).astype(float), np.nan)


def _r(x: Any, nd: int = 3) -> float | None:
    if x is None:
        return None
    x = float(x)
    return None if not math.isfinite(x) else round(x, nd)


def team_key(team_id: str) -> str:
    return hashlib.sha256(f"landfall:{team_id}".encode()).hexdigest()[:10]


class Names:
    """Display labels for teams. ``LANDFALL_NAMES=real`` shows names from meta/teams.csv; the default ``anon`` shows
    "Opponent A, B, ..." ordered by series count (public media use anonymous labels unless the human clears names)."""

    def __init__(self, store: Store) -> None:
        self.mode = "real" if os.environ.get("LANDFALL_NAMES", "anon").lower() == "real" else "anon"
        rows = store.query("team_series")
        self.order = {r["team_id"]: i for i, r in enumerate(rows)}
        self.by_key = {team_key(r["team_id"]): r["team_id"] for r in rows}
        self.real = store.team_names() if self.mode == "real" else {}
        # Cloud9 GC is the subject of the self-scout tab, so it is always named; every other team stays anonymous
        self.c9 = store.cloud9_ids()
        self.c9_key = team_key(sorted(self.c9)[0]) if self.c9 else None

    @staticmethod
    def _letters(i: int) -> str:
        s = ""
        i += 1
        while i:
            i, rem = divmod(i - 1, 26)
            s = chr(65 + rem) + s
        return s

    def label(self, team_id: str) -> str:
        if team_id in self.c9:
            return self_team()
        if self.mode == "real" and team_id in self.real:
            return self.real[team_id]
        return f"Opponent {self._letters(self.order.get(team_id, len(self.order)))}"


def scopes(store: Store) -> dict[str, Any]:
    rows = store.query("scopes")
    out = []
    for r in rows:
        if r["ability"] not in ABILITIES:
            continue
        out.append({"ability": r["ability"], "phase": r["phase"], "map": r["map"], "side": r["side"],
                    "k": int(r["k"]), "heldout_hit": _r(r["heldout_hit"]), "heldout_units": int(r["heldout_units"]),
                    "heldout_series": int(r["heldout_series"]), "ladder": r["ladder"]})
    # default view: the placeable scope with the most held-out rounds (largest evidence base, not the best-looking rate)
    first = [s for s in out if _placed(s["ability"])] or [s for s in out if s["phase"] == "post"] or out
    default = max(first, key=lambda s: (s["heldout_units"], s["heldout_series"])) if first else None
    return {"scopes": out, "default": default, "abilities": ABILITIES, "phases": PHASES, "sides": SIDES}


def _placed_verdict(ability: str) -> dict[str, Any]:
    """Team against league for a placeable, from the date-ordered check of docs/PREPLANT.md with its corrected interval
    (14 abilities were tested). "untested" when this store never ran that check (the invented league)."""
    pp = _preplant()
    a = pp["main"]["per_ability"].get(ability) if pp else None
    if pp is None or not a or not a.get("bonferroni"):
        return {"reading": "untested"}
    b = a["bonferroni"]
    return {"reading": "unproven", "where": pp["where"],
            "n_test_rounds": a["n_test_rounds"], "n_test_series": a["n_test_series"], "n_abilities": len(pp["abilities"]),
            "team_minus_league": b["team_minus_league"], "team_minus_null": b["team_minus_null"],
            "hit_team": a["hit_team"]["rate"], "hit_league": a["hit_league"]["rate"]}


def _verdict(ability: str, phase: str) -> dict[str, Any]:
    if _placed(ability):
        return _placed_verdict(ability)
    v = evidence("setups")["verdict"][ability][phase]
    tl, tn = v["team_minus_league"], v["team_minus_null"]
    if v["supported"]:
        reading = "habit"
    elif tn["lo"] > 0:
        reading = "same_as_league"
    else:
        reading = "no_habit"
    return {"reading": reading, "n_test_rounds": v["n_test_rounds"], "n_test_series": v["n_test_series"],
            "team_minus_league": tl, "team_minus_null": tn, "hit_team": v["hit_team"]["rate"],
            "hit_league": v["hit_league"]["rate"]}


def _timing(ability: str, phase: str, mp: str, side: str) -> dict[str, Any] | None:
    t = evidence("timing")["cast_time"].get(ability, {}).get(phase)
    if not t:
        return None
    scope = next((s for s in t.get("scopes", []) if s["map"] == mp and s["side"] == side), None)
    pooled = {k: t[k] for k in ("n_casts", "n_series", "q1_s", "median_s", "q3_s") if k in t}
    return {"reference": t.get("reference"), "scope": scope, "pooled": pooled}


def _calibration() -> dict[str, Any]:
    c = evidence("calibration")
    out = {"verdict": c.get("p1b_gate", {}).get("verdict"), "abilities": {}}
    for a in c["abilities"].values():
        hb = a["heldout_B"]
        med = hb["comparators"].get("medrange", {})
        med = med.get("overall", med)
        out["abilities"][a["ability"]] = {"model_median_m": _r(hb["model"]["overall"]["median_m"], 2),
                                          "medrange_median_m": _r(med.get("median_m"), 2),
                                          "n": hb["model"]["overall"]["n"]}
    return out



def _close_pairs(stored: list[dict[str, Any]]) -> list[list[int]]:
    """Plan-spot pairs (0-based ranks) the pre-registered ladder counts as one area: centres no more than
    SEPARATION_FACTOR x the larger spread apart. Empty for a "spots" plan; lets the UI say which spots merge."""
    out = []
    for i, a in enumerate(stored):
        for b in stored[i + 1:]:
            d = math.hypot(float(a["cx"]) - float(b["cx"]), float(a["cy"]) - float(b["cy"]))
            if d <= S.SEPARATION_FACTOR * max(float(a["spread_cm"]), float(b["spread_cm"])):
                out.append([int(a["rank"]), int(b["rank"])])
    return out

def _circ_mean_deg(bx: np.ndarray, by: np.ndarray) -> float | None:
    ok = np.isfinite(bx) & np.isfinite(by)
    if not ok.any():
        return None
    ang = np.arctan2(by[ok], bx[ok])
    return float(np.degrees(np.arctan2(np.sin(ang).mean(), np.cos(ang).mean())))


def scope_card(store: Store, names: Names, ability: str, phase: str, mp: str, side: str,
               team: str | None = None) -> dict[str, Any]:
    if ability not in ABILITIES or phase not in PHASES or side not in SIDES:
        raise KeyError("unknown scope")
    params = {"ability": ability, "phase": phase, "map": mp, "side": side}
    card = store.query("league_card", params)
    if not card or card[0]["heldout_hit"] is None:
        raise LookupError("no held-out league card for this scope")
    card = card[0]
    stored = store.query("league_spots", params)

    d = store.numpy("scope_casts", {"ability": ability, "post_plant": phase == "post", "map": mp, "side": side})
    xy = np.column_stack((np.asarray(d["ox"], float), np.asarray(d["oy"], float)))
    team_ids = np.asarray(d["team_id"], dtype=object)
    series = np.asarray(d["series_row"], dtype=int)
    games = np.asarray(d["game_id"], dtype=object)
    rnd = np.asarray(d["round_seq"], dtype=int)
    units = list(zip(team_ids.tolist(), series.tolist(), games.tolist(), rnd.tolist(), strict=True))

    centres, lab = S.find_spots(xy, [u[1:] for u in units])
    counts = np.bincount(lab[lab >= 0], minlength=len(centres))
    usets: dict[tuple, set[int]] = {}
    for u, la in zip(units, lab.tolist(), strict=True):
        s = usets.setdefault(u, set())
        if la >= 0:
            s.add(int(la))
    plan = S.greedy_cover(usets, spot_weight={i: int(c) for i, c in enumerate(counts)}) if len(centres) else []
    matches = (len(plan) == len(stored) and all(
        int(sp) == int(st["spot_id"]) and abs(centres[sp][0] - st["cx"]) <= CENTRE_TOL_CM
        and abs(centres[sp][1] - st["cy"]) <= CENTRE_TOL_CM for sp, st in zip(plan, stored, strict=False))
        and S.covered(usets, plan) == int(card["m_units"]) and len(usets) == int(card["n_units"]))

    rank_of = {sp: i for i, sp in enumerate(plan)}
    plan_rank = np.array([rank_of.get(int(la), -1) for la in lab.tolist()], dtype=int)

    ref = _f(d["plant_t"] if phase == "post" else d["t_start_ms"])
    t_rel = (_f(d["t_ms"]) - ref) / 1000.0
    bx, by = np.asarray(d["bear_x"], float), np.asarray(d["bear_y"], float)

    spots = []
    for st in stored:
        sp = int(st["spot_id"])
        mem = np.flatnonzero(lab == sp)
        heading = _circ_mean_deg(bx[mem], by[mem]) if st["aim_spread_deg"] is not None else None
        spots.append({"rank": int(st["rank"]), "x": float(st["cx"]), "y": float(st["cy"]), "n_casts": int(st["n_casts"]),
                      "n_rounds": int(st["n_units"]), "n_series": int(st["n_series"]), "t_q1": _r(st["t_q1"], 1),
                      "t_q3": _r(st["t_q3"], 1), "spread_m": _r(st["spread_cm"] / 100.0, 1),
                      "aim_spread_deg": _r(st["aim_spread_deg"], 1), "lineup": bool(st["lineup"]),
                      "dt_dmg_med": _r(st["dt_dmg_med"], 1), "n_dmg": int(st["n_dmg"]),
                      "heading_deg": _r(heading, 1)})
    # how many rounds each spot ADDS in plan order (the greedy cover's marginal gain), so the ledger sums to M
    seen: set[tuple] = set()
    for s, sp in zip(spots, plan, strict=False):
        new = {u for u, ss in usets.items() if sp in ss} - seen
        s["adds_rounds"] = len(new)
        seen |= new

    opponents = []
    tally: dict[str, dict[str, Any]] = {}
    for u in usets:
        e = tally.setdefault(u[0], {"rounds": 0, "series": set()})
        e["rounds"] += 1
        e["series"].add(u[1])
    for tid, e in sorted(tally.items(), key=lambda kv: (-len(kv[1]["series"]), -kv[1]["rounds"], names.order.get(kv[0], 0))):
        opponents.append({"key": team_key(tid), "label": names.label(tid), "n_rounds": e["rounds"],
                          "n_series": len(e["series"])})
    opponents = opponents[:OPPONENT_LIST]

    focus = None
    is_team = np.zeros(len(units), dtype=bool)
    if team:
        tid = names.by_key.get(team)
        if tid is None:
            raise KeyError("unknown opponent")
        is_team = team_ids == tid
        tu = {u: s for u, s in usets.items() if u[0] == tid}
        m = sum(1 for s in tu.values() if s & set(plan))
        focus = {"key": team, "label": names.label(tid), "n_rounds": len(tu), "m_rounds": m,
                 "n_series": len({u[1] for u in tu}), "n_casts": int(is_team.sum()),
                 "per_spot": [sum(1 for s in tu.values() if sp in s) for sp in plan],
                 "enough": len(tu) >= OPPONENT_FLOOR, "floor": OPPONENT_FLOOR}

    order = np.argsort(np.where(np.isfinite(t_rel), t_rel, 1e9), kind="stable")
    # anonymous round index per cast (an integer, never the round or series id): lets the evidence-floor control
    # recount the rounds a shorter spot list still covers, exactly, in the browser
    unit_index = {u: i for i, u in enumerate(usets)}
    unit = np.array([unit_index[u] for u in units], dtype=int)
    casts = {"x": [round(float(v), 0) for v in xy[order, 0]], "y": [round(float(v), 0) for v in xy[order, 1]],
             "t": [None if not math.isfinite(v) else round(float(v), 1) for v in t_rel[order]],
             "spot": plan_rank[order].tolist(), "team": is_team[order].astype(int).tolist(),
             "unit": unit[order].tolist()}

    return {
        "scope": {**params, "ability_label": ABILITIES[ability]["label"], "agent": ABILITIES[ability]["agent"],
                  "kind": ABILITIES[ability]["kind"],
                  "phase_label": PHASES[phase], "side_label": SIDES[side]},
        "plan": {"k": int(card["k"]), "m_rounds": int(card["m_units"]), "n_rounds": int(card["n_units"]),
                 "n_series": int(card["n_series"]), "ladder": card["ladder"], "radius_m": S.SPOT_RADIUS_CM / 100.0,
                 "cover_target": S.COVER_TARGET, "close_pairs": _close_pairs(stored)},
        "heldout": {"hit": _r(card["heldout_hit"]), "lo": _r(card["heldout_lo"]), "hi": _r(card["heldout_hi"]),
                    "n_rounds": int(card["heldout_units"]), "n_series": int(card["heldout_series"])},
        "plan_matches_store": bool(matches),
        "spots": spots,
        "casts": casts,
        "n_casts": len(units),
        "n_in_plan_casts": int((plan_rank >= 0).sum()),
        "opponents": opponents,
        "focus": focus,
        "verdict": _verdict(ability, phase),
        "timing": _timing(ability, phase, mp, side),
        "calibration": _calibration(),
        "names": names.mode,
    }


def map_base(store: Store, mp: str) -> dict[str, Any]:
    """Map silhouette (1 m cells) + plant density (2 m cells), with view bounds trimmed to the 0.5-99.5% of mass so a
    stray coordinate cannot shrink the map."""
    cells = store.query("map_base", {"map": mp})
    if not cells:
        raise LookupError("unknown map")
    ix = np.array([c["ix"] for c in cells])
    iy = np.array([c["iy"] for c in cells])
    n = np.array([c["n"] for c in cells], dtype=float)
    keep = n >= 2   # a cell seen once is as likely noise as floor
    ix, iy, n = ix[keep], iy[keep], n[keep]

    def wq(v: np.ndarray, q: float) -> float:
        o = np.argsort(v)
        cw = np.cumsum(n[o]) / n.sum()
        return float(v[o][min(np.searchsorted(cw, q), len(v) - 1)])

    x0, x1, y0, y1 = wq(ix, 0.005), wq(ix, 0.995), wq(iy, 0.005), wq(iy, 0.995)
    inb = (ix >= x0 - 4) & (ix <= x1 + 4) & (iy >= y0 - 4) & (iy <= y1 + 4)
    lvl = np.log1p(n[inb])
    lvl = np.round(lvl / lvl.max() * 255).astype(int) if len(lvl) else lvl
    plants = store.query("map_plants", {"map": mp})
    areas = plant_areas([(p["ix"], p["iy"], int(p["n"])) for p in plants], cell_cm=200)
    return {"map": mp, "cell_cm": 100, "bounds_cm": [(x0 - 4) * 100, (y0 - 4) * 100, (x1 + 5) * 100, (y1 + 5) * 100],
            "cells": {"ix": ix[inb].tolist(), "iy": iy[inb].tolist(), "v": lvl.tolist()},
            "plants": {"cell_cm": 200, "ix": [p["ix"] for p in plants], "iy": [p["iy"] for p in plants],
                       "n": [int(p["n"]) for p in plants]},
            "plant_areas": areas}


def plant_areas(cells: list[tuple[int, int, int]], *, cell_cm: int, min_n: int = 2,
                min_share: float = 0.08) -> list[dict[str, Any]]:
    """Landmarks from the data, never from map art: connected groups (8-neighbour) of plant cells with >= ``min_n``
    plants, kept when they hold >= ``min_share`` of all plants. Numbered by plant count ("plant area 1" = most plants);
    the site letter is never guessed (ui.md: letters only from a site field or the human's callouts file)."""
    total = sum(n for _, _, n in cells)
    dense = {(ix, iy): n for ix, iy, n in cells if n >= min_n}
    seen: set[tuple[int, int]] = set()
    groups = []
    for start in dense:
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            c = stack.pop()
            comp.append(c)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    nb = (c[0] + dx, c[1] + dy)
                    if nb in dense and nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        n = sum(dense[c] for c in comp)
        if total and n / total >= min_share:
            x = sum((c[0] + 0.5) * cell_cm * dense[c] for c in comp) / n
            y = sum((c[1] + 0.5) * cell_cm * dense[c] for c in comp) / n
            groups.append({"x": round(x, 0), "y": round(y, 0), "n": n, "share": round(n / total, 3)})
    groups.sort(key=lambda g: -g["n"])
    for i, g in enumerate(groups):
        g["id"] = i + 1
    return groups


# ---------------------------------------------------------------- self-scout (Cloud9 GC): "what we give away"

def _scope_arrays(store: Store, ability: str, phase: str, mp: str, side: str) -> dict[str, Any]:
    d = store.numpy("scope_casts", {"ability": ability, "post_plant": phase == "post", "map": mp, "side": side})
    ref = _f(d["plant_t"] if phase == "post" else d["t_start_ms"])
    return {"xy": np.column_stack((np.asarray(d["ox"], float), np.asarray(d["oy"], float))),
            "team": np.asarray(d["team_id"], dtype=object), "series": np.asarray(d["series_row"], dtype=int),
            "game": np.asarray(d["game_id"], dtype=object), "rnd": np.asarray(d["round_seq"], dtype=int),
            "t_rel": (np.asarray(d["t_ms"], float) - ref) / 1000.0,
            "bx": np.asarray(d["bear_x"], float), "by": np.asarray(d["bear_y"], float)}


def scout_scopes(store: Store, names: Names) -> dict[str, Any]:
    """Every scope where Cloud9 GC has its own plan AND the league card exists, most of our rounds first."""
    if not names.c9:
        return {"team": None, "scopes": [], "default": None}
    out = []
    for tid in sorted(names.c9):
        for r in store.query("team_setups", {"team": tid}):
            if r["ability"] not in ABILITIES:
                continue
            out.append({"ability": r["ability"], "phase": r["phase"], "map": r["map"], "side": r["side"],
                        "k": int(r["k"]), "m_rounds": int(r["m_rounds"]), "n_rounds": int(r["n_rounds"]),
                        "n_series": int(r["n_series"]), "cover": _r(r["cover_share"]), "ladder": r["ladder"]})
    out.sort(key=lambda s: (-s["n_rounds"], -s["n_series"], s["ability"], s["phase"], s["map"], s["side"]))
    return {"team": {"key": names.c9_key, "label": self_team()}, "scopes": out, "default": out[0] if out else None,
            "floor": OPPONENT_FLOOR}


def scout_card(store: Store, names: Names, ability: str, phase: str, mp: str, side: str) -> dict[str, Any]:
    """The league card's screen with the team fixed to Cloud9 GC: OUR plan (the greedy cover of our rounds over the
    scope's team-blind spots, recomputed live and checked against the stored setup table), which of our spots are the
    league's too, and a leave-one-series-out check of whether our past spots read our next series better than the
    league's spots do (model/selfscout.py)."""
    base = scope_card(store, names, ability, phase, mp, side, None)   # validates the scope; league plan + verdict
    a = _scope_arrays(store, ability, phase, mp, side)
    keys = list(zip(a["series"].tolist(), a["game"].tolist(), a["rnd"].tolist(), strict=True))
    centres, lab = S.find_spots(a["xy"], keys)
    counts = np.bincount(lab[lab >= 0], minlength=len(centres))
    weight = {i: int(c) for i, c in enumerate(counts)}
    is_us = np.array([t in names.c9 for t in a["team"].tolist()], dtype=bool)
    ids_here = sorted({t for t in a["team"][is_us].tolist()})
    if len(ids_here) != 1:
        raise LookupError(f"no {self_team()} rounds in this scope")
    tid = ids_here[0]
    sel = np.flatnonzero(is_us)
    rsets = S.round_spot_sets([keys[i] for i in sel], lab[sel])
    if len(rsets) < 3:
        raise LookupError(f"too few {self_team()} rounds in this scope")
    plan = S.greedy_cover(rsets, spot_weight=weight)
    stored = store.query("team_spots", {"team": tid, "ability": ability, "phase": phase, "map": mp, "side": side})
    matches = (len(plan) == len(stored) and all(
        int(sp) == int(st["spot_id"]) and abs(centres[sp][0] - st["cx"]) <= CENTRE_TOL_CM
        and abs(centres[sp][1] - st["cy"]) <= CENTRE_TOL_CM for sp, st in zip(plan, stored, strict=False)))
    setup = next((r for r in store.query("team_setups", {"team": tid}) if (r["ability"], r["phase"], r["map"],
                  r["side"]) == (ability, phase, mp, side)), None)
    if setup is None:
        raise LookupError(f"no stored {self_team()} plan for this scope")
    matches = matches and S.covered(rsets, plan) == int(setup["m_rounds"]) and len(rsets) == int(setup["n_rounds"])

    league_ids = [int(r["spot_id"]) for r in store.query("league_spots", {"ability": ability, "phase": phase,
                                                                          "map": mp, "side": side})]
    rank_of = {sp: i for i, sp in enumerate(plan)}
    spots, seen = [], set()
    for st in stored:
        sp = int(st["spot_id"])
        mem = sel[lab[sel] == sp]
        heading = _circ_mean_deg(a["bx"][mem], a["by"][mem]) if st["aim_spread_deg"] is not None else None
        new = {u for u, ss in rsets.items() if sp in ss} - seen
        seen |= new
        spots.append({"rank": int(st["rank"]), "x": float(st["cx"]), "y": float(st["cy"]), "n_casts": int(st["n_casts"]),
                      "n_rounds": int(st["n_rounds"]), "n_series": int(st["n_series"]), "t_q1": _r(st["t_q1"], 1),
                      "t_q3": _r(st["t_q3"], 1), "spread_m": _r(st["spread_cm"] / 100.0, 1),
                      "aim_spread_deg": _r(st["aim_spread_deg"], 1), "lineup": bool(st["lineup"]),
                      "dt_dmg_med": _r(st["dt_dmg_med"], 1), "n_dmg": int(st["n_dmg"]), "heading_deg": _r(heading, 1),
                      "adds_rounds": len(new), "league_rank": league_ids.index(sp) if sp in league_ids else None})
    m_league = sum(1 for s in rsets.values() if s & set(league_ids))
    held = selfscout.leave_one_series_out(a["xy"], a["team"].tolist(), a["series"].tolist(), a["game"].tolist(),
                                          a["rnd"].tolist(), {tid})

    t_rel = a["t_rel"][sel]
    plan_rank = np.array([rank_of.get(int(la), -1) for la in lab[sel].tolist()], dtype=int)
    order = np.argsort(np.where(np.isfinite(t_rel), t_rel, 1e9), kind="stable")
    xy = a["xy"][sel]
    casts = {"x": [round(float(v), 0) for v in xy[order, 0]], "y": [round(float(v), 0) for v in xy[order, 1]],
             "t": [None if not math.isfinite(v) else round(float(v), 1) for v in t_rel[order]],
             "spot": plan_rank[order].tolist(), "team": [0] * len(order)}
    team_hit = held["team"]
    return {
        **base,
        "mode": "scout",
        "plan": {**base["plan"], "k": len(plan), "m_rounds": S.covered(rsets, plan), "n_rounds": len(rsets),
                 "n_series": len({u[0] for u in rsets}), "ladder": setup["ladder"],
                 "close_pairs": _close_pairs(stored)},
        "heldout": {"hit": _r(team_hit["rate"]) if team_hit else None,
                    "lo": _r(team_hit["lo"]) if team_hit else None, "hi": _r(team_hit["hi"]) if team_hit else None,
                    "n_rounds": held["n_rounds"], "n_series": held["n_series"]},
        "plan_matches_store": bool(matches and base["plan_matches_store"]),
        "spots": spots,
        "casts": casts,
        "n_casts": int(len(sel)),
        "n_in_plan_casts": int((plan_rank >= 0).sum()),
        "opponents": [],
        "focus": None,
        "scout": {"team": self_team(), "league_k": len(league_ids), "m_league": m_league, "n_rounds": len(rsets),
                  "shared_spots": sum(1 for s in spots if s["league_rank"] is not None),
                  "league_card": {"k": base["plan"]["k"], "m_rounds": base["plan"]["m_rounds"],
                                  "n_rounds": base["plan"]["n_rounds"], "heldout": base["heldout"]},
                  "heldout": {k: (v if not isinstance(v, float) else _r(v)) for k, v in held.items()}},
    }


# ---------------------------------------------------------------- habit view: team vs league (docs/PREPLANT.md)

# Labels for the 14 setup-utility abilities of the pre-plant check. Which of them the habit view shows is read from
# evidence/preplant.json "served" (the protocol's rule), never chosen here.
HABIT_LABELS = {
    "alarmbot": ("Alarmbot", "Killjoy"), "arc-rose": ("Arc rose", "Vyse"), "cyber-cage": ("Cyber cage", "Cypher"),
    "nanoswarm": ("Nanoswarm", "Killjoy"), "poison-cloud": ("Poison cloud", "Viper"), "razorvine": ("Razorvine", "Vyse"),
    "rendezvous": ("Rendezvous", "Chamber"), "shear": ("Shear", "Vyse"), "sonic-sensor": ("Sonic sensor", "Deadlock"),
    "spycam": ("Spycam", "Cypher"), "toxic-screen": ("Toxic screen", "Viper"), "trademark": ("Trademark", "Chamber"),
    "trapwire": ("Trapwire", "Cypher"), "turret": ("Turret", "Killjoy"),
}
HABIT_PHASE = "pre"


REPO_EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def _preplant() -> dict[str, Any] | None:
    """The pre-plant check's evidence for this store. ``make demo`` (a subset of the judge's GRID clone) does not run
    the check, so it falls back to the committed full-data result and says so (``where: full``). The synthetic scope
    never borrows real GRID figures."""
    try:
        return {**evidence("preplant"), "where": "store"}
    except FileNotFoundError:
        if scope_name() == "demo" and (REPO_EVIDENCE / "preplant.json").is_file():
            return {**json.loads((REPO_EVIDENCE / "preplant.json").read_text()), "where": "full"}
        return None


def _habit_check(pp: dict[str, Any], ability: str) -> dict[str, Any]:
    m, s50 = pp["main"], pp["sensitivity_cut50"]
    a, p = m["per_ability"][ability], m["primary"]
    ph = pp.get("posthoc", {}).get("abilities", {}).get(ability)
    cg = pp.get("context_gaps_random_folds", {})
    ctx = cg.get(ability, {}).get("team_minus_league")
    return {
        "where": pp.get("where", "store"), "full_series": pp.get("population", {}).get("series"),
        "context_gap": ctx["point"] if ctx else None,
        "gaps_total": len(m["per_ability"]),
        "gaps_smaller": sum(1 for k, v in m["per_ability"].items() if k in cg and v.get("team_minus_league")
                            and v["team_minus_league"]["point"] < cg[k]["team_minus_league"]["point"]),
        "posthoc": ({"cut50": {k: ph["cut50"][k] for k in ("cut_date", "n_test_rounds", "n_test_series")}
                     | {"team_minus_league": ph["cut50"]["team_minus_league"],
                        "corrected_above_zero": bool(ph["cut50"]["corrected"]["both_above_zero"])},
                     "corrected_100k_lo": min(x["team_minus_league"]["lo"] for x in ph["cut70_corrected_100k"])}
                    if ph else None),
        "ability": {"hit_team": a["hit_team"]["rate"], "hit_team_ci": a["hit_team"]["ci"],
                    "hit_league": a["hit_league"]["rate"],
                    "team_minus_league": a["team_minus_league"], "team_minus_null": a["team_minus_null"],
                    "corrected": a["bonferroni"], "n_rounds": a["n_test_rounds"], "n_series": a["n_test_series"],
                    "n_team_scopes": a["n_team_scopes"]},
        "pooled": {"n_abilities": len(pp["abilities"]), "team_minus_league": p["team_minus_league"],
                   "n_rounds": p["n_test_rounds"], "n_series": p["n_test_series"], "holds": m["holds"]},
        "cut50": {"team_minus_league": s50["primary"].get("team_minus_league"), "holds": s50["holds"]},
        "cut_date": m["cut_date"], "train_series": m["train_series"], "test_series": m["test_series"],
        "protocol": "docs/PREPLANT.md",
    }


def habit_scopes(store: Store, names: Names) -> dict[str, Any]:
    """Opponents with a stored pre-plant plan (>= OPPONENT_FLOOR rounds) for each ability the check let through."""
    pp = _preplant()
    served = [a for a in (pp or {}).get("served", []) if a in HABIT_LABELS]
    out = []
    for ab in served:
        for r in store.query("habit_plans", {"ability": ab, "floor": OPPONENT_FLOOR}):
            out.append({"ability": ab, "map": r["map"], "side": r["side"], "team": team_key(r["team_id"]),
                        "label": names.label(r["team_id"]), "k": int(r["k"]), "n_rounds": int(r["n_rounds"]),
                        "n_series": int(r["n_series"]), "cover": _r(r["cover_share"])})
    out.sort(key=lambda s: (-s["n_rounds"], -s["n_series"], s["ability"], s["map"], s["side"], s["team"]))
    labels = {a: {"label": HABIT_LABELS[a][0], "agent": HABIT_LABELS[a][1]} for a in served}
    return {"ran": pp is not None, "served": served, "abilities": labels,
            "scopes": out, "default": out[0] if out else None, "floor": OPPONENT_FLOOR,
            "min_spot_rounds": S.MIN_SPOT_ROUNDS}


def habit_card(store: Store, names: Names, ability: str, mp: str, side: str, team: str) -> dict[str, Any]:
    """One opponent's own pre-plant plan for a served setup-utility ability, beside the league's usual spots.

    The plan is the stored greedy cover of the team's rounds over the scope's team-blind spots (all series),
    recomputed live and checked against the stored table. The league plan is the same cover over every OTHER team's
    rounds, forced to the team plan's K (the pre-plant check's comparator). Spots with fewer than MIN_SPOT_ROUNDS of
    the team's rounds are hidden (the evidence floor) and the cover is recounted without them. The held-out line is
    the date-ordered check of docs/PREPLANT.md, pooled over every team's scopes of this ability."""
    pp = _preplant()
    if pp is None or ability not in pp.get("served", []) or ability not in HABIT_LABELS or side not in SIDES:
        raise KeyError("unknown habit scope")
    tid = names.by_key.get(team)
    if tid is None:
        raise KeyError("unknown opponent")
    phase = HABIT_PHASE
    q = {"ability": ability, "phase": phase, "map": mp, "side": side}
    setup = store.query("team_plan", {"team": tid, **q})
    if not setup or int(setup[0]["k"]) == 0:
        raise LookupError("no stored plan for this opponent here")
    setup = setup[0]
    a = _scope_arrays(store, ability, phase, mp, side)
    keys = list(zip(a["series"].tolist(), a["game"].tolist(), a["rnd"].tolist(), strict=True))
    centres, lab = S.find_spots(a["xy"], keys)
    counts = np.bincount(lab[lab >= 0], minlength=len(centres))
    weight = {i: int(c) for i, c in enumerate(counts)}
    is_team = a["team"] == tid
    sel = np.flatnonzero(is_team)
    rsets = S.round_spot_sets([keys[i] for i in sel], lab[sel])
    plan = S.greedy_cover(rsets, spot_weight=weight)
    stored = store.query("team_spots", {"team": tid, **q})
    matches = (len(plan) == len(stored) and all(
        int(sp) == int(st["spot_id"]) and abs(centres[sp][0] - st["cx"]) <= CENTRE_TOL_CM
        and abs(centres[sp][1] - st["cy"]) <= CENTRE_TOL_CM for sp, st in zip(plan, stored, strict=False))
        and S.covered(rsets, plan) == int(setup["m_rounds"]) and len(rsets) == int(setup["n_rounds"]))

    oth = np.flatnonzero(~is_team)
    lsets = S.round_spot_sets([(a["team"][i], *keys[i]) for i in oth], lab[oth])
    league = S.greedy_cover(lsets, k_fixed=len(plan), spot_weight=weight, pad_from=weight) if plan else []
    m_league = S.covered(rsets, league)

    kept = [st for st in stored if int(st["n_rounds"]) >= S.MIN_SPOT_ROUNDS]
    kept_ids = [int(st["spot_id"]) for st in kept]
    rank_of = {sp: i for i, sp in enumerate(kept_ids)}
    spots, seen = [], set()
    for i, st in enumerate(kept):
        sp = int(st["spot_id"])
        mem = sel[lab[sel] == sp]
        heading = _circ_mean_deg(a["bx"][mem], a["by"][mem]) if st["aim_spread_deg"] is not None else None
        new = {u for u, ss in rsets.items() if sp in ss} - seen
        seen |= new
        spots.append({"rank": i, "x": float(st["cx"]), "y": float(st["cy"]), "n_casts": int(st["n_casts"]),
                      "n_rounds": int(st["n_rounds"]), "n_series": int(st["n_series"]), "t_q1": _r(st["t_q1"], 1),
                      "t_q3": _r(st["t_q3"], 1), "spread_m": _r(st["spread_cm"] / 100.0, 1),
                      "aim_spread_deg": _r(st["aim_spread_deg"], 1), "lineup": bool(st["lineup"]),
                      "dt_dmg_med": None, "n_dmg": 0, "heading_deg": _r(heading, 1), "adds_rounds": len(new),
                      "league_rank": league.index(sp) if sp in league else None})
    m_kept = S.covered(rsets, kept_ids)

    t_rel = a["t_rel"][sel]
    plan_rank = np.array([rank_of.get(int(la), -1) for la in lab[sel].tolist()], dtype=int)
    order = np.argsort(np.where(np.isfinite(t_rel), t_rel, 1e9), kind="stable")
    xy = a["xy"][sel]
    casts = {"x": [round(float(v), 0) for v in xy[order, 0]], "y": [round(float(v), 0) for v in xy[order, 1]],
             "t": [None if not math.isfinite(v) else round(float(v), 1) for v in t_rel[order]],
             "spot": plan_rank[order].tolist(), "team": [0] * len(order)}
    chk = _habit_check(pp, ability)
    ab = chk["ability"]
    label = names.label(tid)
    n_series = len({u[0] for u in rsets})
    return {
        "scope": {**q, "ability_label": HABIT_LABELS[ability][0], "agent": HABIT_LABELS[ability][1],
                  "kind": "placed", "phase_label": PHASES[phase], "side_label": SIDES[side]},
        "plan": {"k": len(kept), "m_rounds": m_kept, "n_rounds": len(rsets), "n_series": n_series,
                 "ladder": setup["ladder"], "radius_m": S.SPOT_RADIUS_CM / 100.0, "cover_target": S.COVER_TARGET,
                 "close_pairs": _close_pairs(kept)},
        # the card's held-out block is the ability-level date-ordered check, never a per-team number
        "heldout": {"hit": ab["hit_team"], "lo": ab["hit_team_ci"][0], "hi": ab["hit_team_ci"][1],
                    "n_rounds": ab["n_rounds"], "n_series": ab["n_series"]},
        "plan_matches_store": bool(matches),
        "spots": spots,
        "casts": casts,
        "n_casts": int(len(sel)),
        "n_in_plan_casts": int((plan_rank >= 0).sum()),
        "opponents": [],
        "focus": None,
        "verdict": {"reading": "habit", "n_test_rounds": ab["n_rounds"], "n_test_series": ab["n_series"],
                    "team_minus_league": ab["team_minus_league"], "team_minus_null": ab["team_minus_null"],
                    "hit_team": ab["hit_team"], "hit_league": ab["hit_league"]},
        "timing": None,
        "calibration": _calibration(),
        "names": names.mode,
        "mode": "habit",
        "habit": {"team": {"key": team, "label": label}, "k_full": len(plan), "hidden": len(plan) - len(kept),
                  "m_full": S.covered(rsets, plan), "league_k": len(league), "m_league": m_league,
                  "shared_spots": sum(1 for s in spots if s["league_rank"] is not None),
                  "league_spots": [{"rank": i, "x": float(centres[sp][0]), "y": float(centres[sp][1]),
                                    "theirs": sp in kept_ids, "n_rounds": sum(1 for ss in lsets.values() if sp in ss),
                                    "team_rounds": sum(1 for ss in rsets.values() if sp in ss)}
                                   for i, sp in enumerate(league)],
                  "floor": S.MIN_SPOT_ROUNDS, "check": chk},
    }


# ---------------------------------------------------------------- canned views (make demo) + calibration page

def demo_views(store: Store, names: Names) -> dict[str, Any]:
    """Three views picked by rule from the store (seed-data.md): largest n first, never by K or by how good the
    numbers look. V1: the placeable scope with the most rounds of one opponent (>= the floor). V2: the calibration page
    for the thrown ability with the most post-plant rounds of one opponent. V3: the
    Cloud9 GC self-scout scope with the most of our rounds."""
    rows = [r for r in store.query("team_scope_rounds") if r["ability"] in ABILITIES]
    rivals = [r for r in rows if r["team_id"] not in names.c9 and int(r["n_rounds"]) >= OPPONENT_FLOOR]
    thrown = next((r for r in rivals if r["phase"] == "post" and not _placed(r["ability"])), None)
    v1 = next((r for r in rivals if _placed(r["ability"])), None) or thrown
    sc = scout_scopes(store, names)
    v3 = sc["default"]
    out: dict[str, Any] = {"rule": "V1 = placeable scope x opponent with the most rounds (>= 5); V2 = calibration of the "
                                   f"thrown ability with the most post-plant rounds of one opponent; V3 = "
                                   f"{self_team()}'s scope with the most of its own rounds. Ties: more "
                                   "series, then name order. Never chosen by K.", "views": []}
    if v1:
        team = team_key(v1["team_id"])
        out["views"].append({"id": "V1", "kind": "scout-opponent", "ability": v1["ability"], "phase": v1["phase"],
                             "map": v1["map"], "side": v1["side"], "team": team, "label": names.label(v1["team_id"]),
                             "n_rounds": int(v1["n_rounds"]), "n_series": int(v1["n_series"])})
    if thrown:
        out["views"].append({"id": "V2", "kind": "calibration", "ability": thrown["ability"]})
    if v3:
        out["views"].append({"id": "V3", "kind": "self-scout", "ability": v3["ability"], "phase": v3["phase"],
                             "map": v3["map"], "side": v3["side"], "n_rounds": v3["n_rounds"],
                             "n_series": v3["n_series"]})
    return out


def _ci(d: dict[str, Any] | None) -> list[float | None] | None:
    if not d or not d.get("median_ci"):
        return None
    return [_r(x, 2) for x in d["median_ci"]]


def calibration_page() -> dict[str, Any]:
    """The honesty exhibit: the throw model's held-out error against its baselines, and the coverage of the error
    ellipses (Gaussian vs conformal), straight from evidence/calibration.json and evidence/ellipse.json."""
    c = evidence("calibration")
    try:
        e = evidence("ellipse")["abilities"]
    except FileNotFoundError:
        e = {}
    out = {"gate": c.get("p1b_gate", {}).get("verdict"), "ran_at": c.get("ran_at"), "abilities": {}}
    for key, a in c["abilities"].items():
        hb = a["heldout_B"]
        rows = [{"id": "model", "label": "Throw model (pre-registered)", **_err(hb["model"]["overall"])}]
        for cid, label in (("medrange", "Constant range (baseline)"), ("prior", "Prior range (baseline)"),
                           ("aimray", "Aim ray to the floor")):
            cmp_ = hb["comparators"].get(cid)
            if cmp_:
                rows.append({"id": cid, "label": label, **_err(cmp_), "model_beats": cmp_.get("model_beats_with_ci")})
        if hb.get("placebo_reference"):
            rows.append({"id": "placebo", "label": "Placebo (time-shifted)", **_err(hb["placebo_reference"])})
        ev = a["evidence"]
        cov = []
        for est, ed in (e.get(key, {}).get("estimators") or {}).items():
            for rule in ("gaussian", "conformal"):
                r = ed["rules"].get(rule)
                if not r:
                    continue
                for lvl in ("68", "90"):
                    L = r["levels"][lvl]
                    cov.append({"estimator": est, "rule": rule, "nominal": L["nominal"], "observed": _r(L["observed"]),
                                "ci": [_r(x, 4) for x in L.get("ci") or []], "n": ed["scored_casts"],
                                "semi_major_m": L.get("semi_major_m_median"), "semi_minor_m": L.get("semi_minor_m_median")})
        out["abilities"][a["ability"]] = {
            "casts": a["casts_in_scope"], "series": a["series_with_casts"],
            "evidenced": ev["method_B"]["evidenced"], "yield": ev["method_B"]["yield"],
            "noise_floor_m": ev.get("noise_floor_B", {}).get("noise_floor_m"),
            "errors": rows, "coverage": cov,
            "gate": a.get("gate", {}).get("verdict"), "gate_rule": a.get("gate", {}).get("rule")}
    return out


def _err(d: dict[str, Any]) -> dict[str, Any]:
    return {"n": d.get("n"), "median_m": _r(d.get("median_m"), 2), "p80_m": _r(d.get("p80_m"), 2),
            "within_6m": _r(d.get("within_6m")), "median_ci": _ci(d)}
