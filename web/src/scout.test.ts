import { describe, expect, it } from "vitest";
import type { Card, Scout } from "./api";
import { halfRange, scoutHeadline, scoutOverlap, scoutReading, scoutSentence } from "./format";

// Synthetic numbers only (no GRID data).
function held(diff: { point: number; lo: number | null; hi: number | null }, n_series = 7): Scout["heldout"] {
  return { method: "leave-one-series-out", n_rounds: 35, n_series, series_skipped: 0, m_team: 15, m_league: 12, team: { rate: 0.43, lo: null, hi: null }, league: { rate: 0.34, lo: null, hi: null }, diff };
}
const sc = (shared: number): Scout => ({ team: "Cloud9 GC", league_k: 3, m_league: 15, n_rounds: 35, shared_spots: shared, league_card: { k: 3, m_rounds: 10, n_rounds: 40, heldout: { hit: 0.2, lo: 0.1, hi: 0.3, n_rounds: 40, n_series: 9 } }, heldout: held({ point: 0.09, lo: -0.03, hi: 0.17 }) });
function card(k: number, shared: number, ladder: "spots" | "one_area" = "spots"): Card {
  return {
    scope: { ability: "snake-bite", phase: "pre", map: "synthmap", side: "attacker", ability_label: "Snake bite", agent: "Viper", phase_label: "before the plant", side_label: "Attack" },
    plan: { k, m_rounds: 19, n_rounds: 35, n_series: 7, ladder, radius_m: 2.5, cover_target: 0.8 },
    spots: Array.from({ length: k }, (_, i) => ({ rank: i, league_rank: i < shared ? i : null })),
    scout: sc(shared),
  } as unknown as Card;
}

describe("self-scout wording", () => {
  it("headline names the spots we give away, or one area when downgraded", () => {
    expect(scoutHeadline(card(3, 2))).toEqual({ lead: "We give away", k: 3, tail: "spots" });
    expect(scoutHeadline(card(1, 0)).tail).toBe("spot");
    expect(scoutHeadline(card(3, 0, "one_area")).k).toBeNull();
  });
  it("overlap separates league spots from ours alone", () => {
    expect(scoutOverlap(card(3, 2), sc(2))).toBe("2 of the 3 are league spots (everyone throws there); 1 is ours alone.");
    expect(scoutOverlap(card(3, 3), sc(3))).toContain("we throw where everyone throws");
    expect(scoutOverlap(card(2, 0), sc(0))).toContain("ours alone");
  });
  it("sentence carries our m of n, series and the league's catch", () => {
    const s = scoutSentence(card(3, 2));
    expect(s).toContain("in 19 of our 35 rounds with a snake bite before the plant (54%, 7 series)");
    expect(s).toContain("The league's 3 spots already catch 15 of the same 35.");
  });
  it("reading follows the interval, never the point alone", () => {
    expect(scoutReading(held({ point: 0.2, lo: 0.05, hi: 0.3 })).tone).toBe("tell");
    expect(scoutReading(held({ point: -0.2, lo: -0.3, hi: -0.05 })).tone).toBe("league");
    expect(scoutReading(held({ point: 0.09, lo: -0.03, hi: 0.17 })).tone).toBe("even");
    expect(scoutReading(held({ point: 0.3, lo: null, hi: null }, 3)).text).toContain("too few series");
    expect(scoutReading(held({ point: 0, lo: 0, hi: 0 })).text).toContain("exactly the same rounds");
  });
  it("half range collapses equal quartiles", () => {
    expect(halfRange(29.2, 29.4)).toBe("29");
    expect(halfRange(3.6, 18.4)).toBe("4–18");
  });
});
