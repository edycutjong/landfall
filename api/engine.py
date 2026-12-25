"""The coach card for one scope (ability x phase x map x side), computed from the derived store.

The league plan is recomputed here with the SAME code and the same row order as ``scripts/setups.py`` (``find_spots``
then ``greedy_cover``) so that every dot on the chart carries the label that produced the printed counts; the result is
checked against the stored product table (``plan_matches_store``) and the card refuses to draw if they differ.

Everything returned is an aggregate or a chart mark for the local app. Team ids never leave this module: an opponent is
addressed by an opaque key and shown under a display label (anonymous by default, see ``names``).
"""

from __future__ import annotations

import hashlib
import math
import os
from typing import Any

import numpy as np

from model import setups as S

from .store import Store, evidence

ABILITIES = {
    "shock-bolt": {"label": "Shock bolt", "agent": "Sova"},
    "snake-bite": {"label": "Snake bite", "agent": "Viper"},
}
PHASES = {"post": "after the plant", "pre": "before the plant"}
SIDES = {"attacker": "Attack", "defender": "Defense"}
OPPONENT_FLOOR = 5          # rounds: below this an opponent's count is shown as "too few rounds", never as a share
OPPONENT_LIST = 14          # opponent chips offered per scope (most series first)
CENTRE_TOL_CM = 1.0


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

    @staticmethod
    def _letters(i: int) -> str:
        s = ""
        i += 1
        while i:
            i, rem = divmod(i - 1, 26)
            s = chr(65 + rem) + s
        return s

    def label(self, team_id: str) -> str:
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
    # default view: the post-plant scope with the most held-out rounds (largest evidence base, not the best-looking rate)
    post = [s for s in out if s["phase"] == "post"] or out
    default = max(post, key=lambda s: (s["heldout_units"], s["heldout_series"])) if post else None
    return {"scopes": out, "default": default, "abilities": ABILITIES, "phases": PHASES, "sides": SIDES}


def _verdict(ability: str, phase: str) -> dict[str, Any]:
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

    ref = np.asarray(d["plant_t"] if phase == "post" else d["t_start_ms"], dtype=float)
    t_rel = (np.asarray(d["t_ms"], float) - ref) / 1000.0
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
    casts = {"x": [round(float(v), 0) for v in xy[order, 0]], "y": [round(float(v), 0) for v in xy[order, 1]],
             "t": [None if not math.isfinite(v) else round(float(v), 1) for v in t_rel[order]],
             "spot": plan_rank[order].tolist(), "team": is_team[order].astype(int).tolist()}

    return {
        "scope": {**params, "ability_label": ABILITIES[ability]["label"], "agent": ABILITIES[ability]["agent"],
                  "phase_label": PHASES[phase], "side_label": SIDES[side]},
        "plan": {"k": int(card["k"]), "m_rounds": int(card["m_units"]), "n_rounds": int(card["n_units"]),
                 "n_series": int(card["n_series"]), "ladder": card["ladder"], "radius_m": S.SPOT_RADIUS_CM / 100.0,
                 "cover_target": S.COVER_TARGET},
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
