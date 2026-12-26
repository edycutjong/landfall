import { describe, expect, it } from "vitest";
import type { Card, Spot } from "./api";
import { FLOOR_DEFAULT, applyFloor, floorSentence } from "./floor";

function spot(rank: number, n: number): Spot {
  return { rank, x: 0, y: 0, n_casts: n, n_rounds: n, n_series: 3, t_q1: null, t_q3: null, spread_m: 1, aim_spread_deg: null, lineup: false, dt_dmg_med: null, n_dmg: 0, heading_deg: null, adds_rounds: 0 };
}

// 3 spots: A (rounds 0-5), B (rounds 4-6, overlaps A on 4,5), C (rounds 7-8). 9 rounds in all, team owns rounds 0 and 7.
function card(): Card {
  const spots = [spot(0, 6), spot(1, 3), spot(2, 2)];
  const unit = [0, 1, 2, 3, 4, 5, 4, 5, 6, 7, 8];
  const sp = [0, 0, 0, 0, 0, 0, 1, 1, 1, 2, 2];
  const team = [1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0];
  return {
    plan: { k: 3, m_rounds: 9, n_rounds: 9, n_series: 4, ladder: "spots", radius_m: 2.5, cover_target: 0.8, close_pairs: [[1, 2], [0, 1]] },
    heldout: { hit: 0.2, lo: 0.1, hi: 0.3, n_rounds: 50, n_series: 10 },
    spots,
    casts: { x: unit.map(() => 0), y: unit.map(() => 0), t: unit.map(() => 1), spot: sp, team, unit },
    n_casts: unit.length,
    n_in_plan_casts: unit.length,
    focus: { key: "a", label: "A", n_rounds: 2, n_series: 1, m_rounds: 2, n_casts: 2, per_spot: [1, 0, 1], enough: false, floor: 5 },
  } as unknown as Card;
}

describe("applyFloor", () => {
  it("is the identity when no spot is under the floor", () => {
    const c = card();
    expect(applyFloor(c, 2)).toBe(c);
    expect(applyFloor(c, 2).floorView).toBeUndefined();
  });

  it("hides spots under the floor, re-ranks, and recounts covered rounds exactly", () => {
    const out = applyFloor(card(), 3);
    expect(out.spots.map((s) => s.n_rounds)).toEqual([6, 3]);
    expect(out.spots.map((s) => s.rank)).toEqual([0, 1]);
    expect(out.casts.spot).toEqual([0, 0, 0, 0, 0, 0, 1, 1, 1, -1, -1]);
    expect(out.plan.k).toBe(2);
    expect(out.plan.m_rounds).toBe(7); // rounds 0-6; rounds 7 and 8 only had the hidden spot
    expect(out.plan.n_rounds).toBe(9); // N never moves
    expect(out.n_in_plan_casts).toBe(9);
    expect(out.floorView).toEqual({ floor: 3, k_full: 3, hidden: 1 });
  });

  it("counts new rounds per spot in plan order so the ledger still sums to M", () => {
    const out = applyFloor(card(), 3);
    expect(out.spots.map((s) => s.adds_rounds)).toEqual([6, 1]);
    expect(out.spots.reduce((a, s) => a + s.adds_rounds, 0)).toBe(out.plan.m_rounds);
  });

  it("recounts the focused team's rounds and drops the hidden spot's per-spot count", () => {
    const out = applyFloor(card(), 3);
    expect(out.focus?.per_spot).toEqual([1, 0]);
    expect(out.focus?.m_rounds).toBe(1); // the team's round 7 had only the hidden spot
  });

  it("remaps the merged-pin pairs and drops pairs that lost a pin", () => {
    expect(applyFloor(card(), 3).plan.close_pairs).toEqual([[0, 1]]);
  });

  it("can hide every spot, and says so", () => {
    const out = applyFloor(card(), 15);
    expect(out.spots).toHaveLength(0);
    expect(out.plan.k).toBe(0);
    expect(out.plan.m_rounds).toBe(0);
    expect(floorSentence(out, 15, card())).toMatch(/No spot of the plan was thrown in 15 rounds/);
  });

  it("does nothing without per-cast round indices, so it can never guess a count", () => {
    const c = card();
    delete c.casts.unit;
    expect(applyFloor(c, 5)).toBe(c);
  });

  it("states honestly what a floor that hides nothing means", () => {
    const c = card();
    expect(floorSentence(c, 2, c)).toMatch(/hides nothing/);
    expect(floorSentence(applyFloor(c, 3), 3, c)).toMatch(/1 of 3 spots was thrown in fewer than 3 rounds and is hidden/);
    expect(FLOOR_DEFAULT).toBe(3);
    expect(floorSentence(c, 2, c)).toMatch(/at least 2 rounds/); // the smallest spot of this fixture has 2 rounds
    expect(floorSentence(applyFloor(c, 3), 3, c)).toMatch(/under the 80% stopping target \(the plan stops at 80% or 3 spots/);
  });
});

// Seeded randomized invariants: 200 random plans, every floor 3..15.
function lcg(seed: number) {
  let x = seed >>> 0;
  return () => ((x = (Math.imul(x, 1664525) + 1013904223) >>> 0) / 2 ** 32);
}

describe("applyFloor invariants (seeded random plans)", () => {
  it("k, M, N and the ledger sums hold at every floor, and raising the floor never adds rounds", () => {
    const rnd = lcg(26122026);
    for (let t = 0; t < 200; t++) {
      const nUnits = 5 + Math.floor(rnd() * 60);
      const nSpots = 1 + Math.floor(rnd() * 3);
      const unit: number[] = [];
      const sp: number[] = [];
      const team: number[] = [];
      for (let i = 0; i < nUnits * 2; i++) {
        unit.push(Math.floor(rnd() * nUnits));
        sp.push(rnd() < 0.15 ? -1 : Math.floor(rnd() * nSpots));
        team.push(rnd() < 0.3 ? 1 : 0);
      }
      const seenRounds = new Set<number>();
      const spots = Array.from({ length: nSpots }, (_, r) => {
        const rs = new Set(unit.filter((_, i) => sp[i] === r));
        const s = spot(r, rs.size);
        s.adds_rounds = [...rs].filter((u) => !seenRounds.has(u)).length;
        rs.forEach((u) => seenRounds.add(u));
        return s;
      });
      const covered = new Set(unit.filter((_, i) => sp[i] >= 0)).size;
      const c = {
        plan: { k: nSpots, m_rounds: covered, n_rounds: nUnits, n_series: 3, ladder: "spots", radius_m: 2.5, cover_target: 0.8, close_pairs: [] },
        heldout: { hit: 0.2, lo: 0.1, hi: 0.3, n_rounds: 9, n_series: 3 },
        spots,
        casts: { x: unit.map(() => 0), y: unit.map(() => 0), t: unit.map(() => 1), spot: sp, team, unit },
        n_casts: unit.length,
        n_in_plan_casts: sp.filter((r) => r >= 0).length,
        focus: null,
      } as unknown as Card;
      let prev = Infinity;
      for (let f = 3; f <= 15; f++) {
        const out = applyFloor(c, f);
        expect(out.plan.k).toBe(spots.filter((s) => s.n_rounds >= f).length);
        expect(out.plan.n_rounds).toBe(nUnits);
        expect(out.spots.reduce((a, s) => a + s.adds_rounds, 0)).toBe(out.plan.m_rounds);
        expect(out.plan.m_rounds).toBeLessThanOrEqual(prev);
        expect(out.plan.m_rounds).toBeLessThanOrEqual(covered);
        out.spots.forEach((s, i) => expect(s.rank).toBe(i));
        prev = out.plan.m_rounds;
      }
    }
  });
});
