import { describe, expect, it } from "vitest";
import type { Card, CovRow, Scout } from "./api";
import { coverageSummary } from "./Calibration";
import { blurNote, decisionSentence, halfRange, headline, scoutHeadline, scoutOverlap, scoutReading, scoutSentence } from "./format";

// Synthetic numbers only (no GRID data).
function held(diff: { point: number; lo: number | null; hi: number | null }, n_series = 7, only: [number, number] = [5, 2]): Scout["heldout"] {
  return {
    method: "leave-one-series-out",
    n_rounds: 35,
    n_series,
    series_skipped: 0,
    m_team: 15,
    m_league: 12,
    only_team: only[0],
    only_league: only[1],
    team: { rate: 0.43, lo: null, hi: null },
    league: { rate: 0.34, lo: null, hi: null },
    diff,
  };
}
const sc = (shared: number, h = held({ point: 0.09, lo: -0.03, hi: 0.17 })): Scout => ({
  team: "Cloud9 GC",
  league_k: 3,
  m_league: 15,
  n_rounds: 35,
  shared_spots: shared,
  league_card: { k: 3, m_rounds: 10, n_rounds: 40, heldout: { hit: 0.2, lo: 0.1, hi: 0.3, n_rounds: 40, n_series: 9 } },
  heldout: h,
});
function card(k: number, shared: number, ladder: "spots" | "one_area" = "spots", close_pairs: number[][] = [], h?: Scout["heldout"]): Card {
  return {
    scope: { ability: "snake-bite", phase: "pre", map: "synthmap", side: "attacker", ability_label: "Snake bite", agent: "Viper", phase_label: "before the plant", side_label: "Attack" },
    plan: { k, m_rounds: 19, n_rounds: 35, n_series: 7, ladder, radius_m: 2.5, cover_target: 0.8, close_pairs },
    spots: Array.from({ length: k }, (_, i) => ({ rank: i, league_rank: i < shared ? i : null })),
    scout: sc(shared, h),
  } as unknown as Card;
}

describe("self-scout wording", () => {
  it("headline is the held-out verdict, never the in-sample plan", () => {
    expect(scoutHeadline(card(3, 2)).lead).toBe("No tell we can prove");
    expect(scoutHeadline(card(3, 2, "spots", [], held({ point: 0.2, lo: 0.05, hi: 0.3 }))).lead).toBe("Our habit gives us away");
    expect(scoutHeadline(card(3, 2, "spots", [], held({ point: 0, lo: 0, hi: 0 }, 7, [0, 0]))).lead).toBe("No tell we can prove");
    expect(scoutHeadline(card(3, 2)).k).toBeNull();
  });
  it("overlap separates league spots from ours", () => {
    expect(scoutOverlap(card(3, 2), sc(2))).toBe("2 of our 3 spots are also league spots; 1 is not in the league plan.");
    expect(scoutOverlap(card(3, 3), sc(3))).toBe("All 3 of our spots are also league spots.");
    expect(scoutOverlap(card(2, 0), sc(0))).toBe("None of our 2 spots is in the league plan.");
  });
  it("sentence is labelled in-sample and never predicts", () => {
    const s = scoutSentence(card(3, 2));
    expect(s).toContain("On the 7 series used to pick them, we threw from these 3 spots in 19 of our 35 rounds with a snake bite before the plant (54%).");
    expect(s).toContain("The league's 3 spots catch 15 of the same 35.");
    expect(s).not.toContain("would clear");
    expect(s).toContain("the held-out check above says whether it carries");
    // too few series: the sentence must not point at a check that could not run
    const few = scoutSentence(card(3, 2, "spots", [], held({ point: 0.3, lo: null, hi: null }, 3)));
    expect(few).toContain("too few of our series to check");
    expect(few).not.toContain("check above says");
  });
  it("reading follows the interval and the discordant rounds, never the point alone", () => {
    expect(scoutReading(held({ point: 0.2, lo: 0.05, hi: 0.3 })).tone).toBe("tell");
    expect(scoutReading(held({ point: -0.2, lo: -0.3, hi: -0.05 })).tone).toBe("league");
    const even = scoutReading(held({ point: 0.09, lo: -0.03, hi: 0.17 }));
    expect(even.tone).toBe("even");
    expect(even.text).toContain("anywhere from \u22123 to +17 points");
    expect(scoutReading(held({ point: 0.3, lo: null, hi: null }, 3)).text).toContain("under the 5 needed");
    expect(scoutReading(held({ point: 0, lo: 0, hi: 0 }, 7, [0, 0])).text).toContain("exactly the same 15 rounds");
    expect(scoutReading(held({ point: 0, lo: 0, hi: 0 }, 7, [0, 0])).text).toContain("not proof there is none");
    // the interval guard comes first: 3 series with no discordant rounds is still "too few to call", never certainty
    expect(scoutReading(held({ point: 0, lo: null, hi: null }, 3, [0, 0])).headline).toBe("Too few series to call");
    // equal totals with swapped rounds are NOT "the same rounds"
    expect(scoutReading(held({ point: 0, lo: -0.1, hi: 0.1 }, 7, [3, 3])).headline).toBe("No tell we can prove");
  });
  it("half range collapses equal quartiles", () => {
    expect(halfRange(29.2, 29.4)).toBe("29");
    expect(halfRange(3.6, 18.4)).toBe("4–18");
  });
});

describe("one-area wording names the pins it merged", () => {
  it("headline matches the pins", () => {
    expect(headline(card(3, 0)).lead).toBe("Clear");
    expect(headline(card(3, 0, "one_area", [[0, 1]])).lead).toBe("Spots 1 and 2 blur into one area");
    expect(headline(card(3, 0, "one_area", [[0, 1], [1, 2]])).lead).toBe("These 3 spots blur into one area");
    expect(headline(card(3, 0, "one_area", [])).lead).toBe("Thrown from one area");
    expect(blurNote(card(3, 0, "one_area", [[0, 1]]))).toContain("Spots 1 and 2 sit closer than twice their own spread");
    expect(blurNote(card(3, 0))).toBeNull();
    // only some spots blur: the sentence keeps all K spots and names the merged pair (never "the rest")
    expect(decisionSentence(card(3, 0, "one_area", [[1, 2]]))).toContain("Thrown from these 3 spots (2 and 3 count as one area) in 19 of the 35");
    const ss = scoutSentence(card(3, 0, "one_area", [[1, 2]]));
    expect(ss).toContain("from our 3 spots (spots 2 and 3 are too close to count apart) in 19 of our 35");
    expect(ss).not.toContain("the rest");
    expect(scoutSentence(card(3, 0, "one_area", [[0, 1], [1, 2]]))).toContain("from one area (our 3 spots are too close to count apart)");
  });
});

describe("calibration coverage sentence", () => {
  const row = (rule: string, nominal: number, ci: number[]): CovRow => ({ estimator: "ballistic", rule, nominal, observed: (ci[0] + ci[1]) / 2, ci, n: 100 }) as CovRow;
  it("is generated from the marks", () => {
    const rows = [row("gaussian", 0.68, [0.4, 0.5]), row("gaussian", 0.9, [0.85, 0.95]), row("conformal", 0.68, [0.6, 0.75]), row("conformal", 0.9, [0.86, 0.93])];
    expect(coverageSummary(rows)).toBe("Gaussian ellipses: 1 of 2 hold; conformal ones (sized on held-out errors): 2 of 2 hold.");
    expect(coverageSummary([])).toBe("");
  });
});

describe("degenerate interval", () => {
  it("never prints 'from 0 to 0'", () => {
    const r = scoutReading(held({ point: 0, lo: 0, hi: 0 }, 7, [2, 2]));
    expect(r.headline).toBe("No tell we can prove");
    expect(r.text).toContain("same number of rounds (15 of 35 in all); 2 rounds swapped each way");
    expect(r.text).not.toContain("0 to 0");
    expect(r.text).toContain("cannot size the uncertainty");
    expect(r.text).toContain("not proof there is none");
  });
});
