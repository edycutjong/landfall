import { describe, expect, it } from "vitest";
import type { Card, Habit, Spot } from "./api";
import { habitCall, habitCover, habitHeadline, habitHeldHeading, habitHeldoutCaption, habitHeldoutDetail, habitHeldoutFirst, habitLimits, hasOwnSpot, ppEnd, ppRange } from "./habit";

const iv = (point: number, lo: number, hi: number) => ({ point, lo, hi });

function habit(over: Partial<Habit> = {}): Habit {
  return {
    team: { key: "k1", label: "Opponent C" },
    k_full: 2,
    hidden: 0,
    m_full: 40,
    league_k: 2,
    m_league: 25,
    shared_spots: 1,
    league_spots: [],
    floor: 3,
    check: {
      where: "store",
      full_series: 723,
      context_gap: 0.078,
      gaps_total: 14,
      gaps_smaller: 14,
      posthoc: { cut50: { cut_date: "2025-08-31", n_test_rounds: 2817, n_test_series: 103, team_minus_league: iv(0.016, 0.002, 0.032), corrected_above_zero: false }, corrected_100k_lo: 0.003 },
      ability: {
        hit_team: 0.728,
        hit_team_ci: [0.686, 0.771],
        hit_league: 0.68,
        team_minus_league: iv(0.048, 0.017, 0.078),
        team_minus_null: iv(0.103, 0.075, 0.132),
        corrected: { level: 0.99643, team_minus_league: iv(0.048, 0.004, 0.088), team_minus_null: iv(0.103, 0.063, 0.143), both_above_zero: true },
        n_rounds: 3143,
        n_series: 99,
        n_team_scopes: 108,
      },
      pooled: { n_abilities: 14, team_minus_league: iv(0.019, 0.003, 0.036), n_rounds: 16262, n_series: 142, holds: true },
      cut50: { team_minus_league: iv(0.004, -0.009, 0.015), holds: false },
      cut_date: "2026-04-03",
      train_series: 507,
      test_series: 216,
      protocol: "docs/PREPLANT.md",
    },
    ...over,
  };
}

const spot = (rank: number, league_rank: number | null): Spot => ({
  rank, x: 0, y: 0, n_casts: 10, n_rounds: 8, n_series: 4, t_q1: 9, t_q3: 20, spread_m: 1, aim_spread_deg: null, lineup: false,
  dt_dmg_med: null, n_dmg: 0, heading_deg: null, adds_rounds: 4, league_rank,
});

function card(spots: Spot[], h: Habit = habit()): Card {
  return { plan: { k: spots.length, m_rounds: 40, n_rounds: 50, n_series: 9 }, spots, habit: h, scope: { ability_label: "Toxic screen" } } as unknown as Card;
}

describe("habit copy", () => {
  it("formats signed point ends and ranges", () => {
    expect(ppEnd(0.017)).toBe("+1.7");
    expect(ppEnd(-0.009)).toBe("−0.9");
    expect(ppEnd(0.0001)).toBe("0.0");
    expect(ppRange(-0.009, 0.015)).toBe("−0.9 to +1.5 pp");
  });

  it("headline: own spots vs league spots, and 'this 1 spot'", () => {
    const own = card([spot(0, 0), spot(1, null)]);
    expect(hasOwnSpot(own)).toBe(true);
    expect(habitHeadline(own)).toEqual({ lead: "Opponent C sets up from", these: "these", k: 2, tail: "spots" });
    expect(habitHeadline(card([spot(0, 0)]))).toEqual({ lead: "Opponent C sets up where the league does:", these: "this", k: 1, tail: "spot" });
    expect(habitHeadline(card([])).k).toBeNull();
  });

  it("call: names spots outside the league's usual ones (never 'theirs alone'), timing as the middle half", () => {
    expect(habitCall(card([spot(0, 0), spot(1, null)]))).toBe("Spot 2 is not one of the league's 2 usual spots (8 of their rounds; half its casts come 9–20 s after round start).");
    expect(habitCall(card([spot(0, 0)]))).toBe("Their spot is among the league's usual spots (spot 1: half its casts come 9–20 s after round start): prepare the standard answer.");
    expect(habitCall(card([spot(0, null), spot(1, null)]))).toBe("Spots 1 and 2 are not among the league's 2 usual spots (8 and 8 of their rounds).");
    const also = habit({ league_spots: [{ rank: 0, x: 0, y: 0, theirs: true, n_rounds: 30, team_rounds: 40 }, { rank: 1, x: 0, y: 0, theirs: false, n_rounds: 9, team_rounds: 18 }] });
    expect(habitCall(card([spot(0, 0), spot(1, null)], also))).toMatch(/\. They also cast from the league's other usual spot in 18 rounds\.$/);
    expect(habitCall(card([spot(0, 0)]))).not.toMatch(/alone|their own/);
    expect(habitCall(card([]))).toBe("");
  });

  it("cover: says which rounds count and that their count is in-sample", () => {
    const t = habitCover(card([spot(0, 0), spot(1, null)], habit({ hidden: 1 })));
    expect(t).toContain("Their 2 spots were the origin in 40 of the 50 rounds in which they cast toxic screen before the plant (9 series); the league's usual 2 spots in 25.");
    expect(t).toContain("flatters them");
    expect(t).toContain("1 spot under 3 of their rounds is hidden.");
  });

  it("held-out block: pooled, never this team, with both intervals, n and the cut", () => {
    const h = habit();
    expect(habitHeldHeading(h)).toBe("Does the habit last? All teams together, not Opponent C alone");
    expect(habitHeldoutCaption(h, "Toxic screen")).toBe("of later toxic screen rounds came from the casting team's own earlier spots; the league's usual spots got 68.0%");
    expect(habitHeldoutFirst(h)).toContain("over 108 team, map and side cases; there is no later-series figure for Opponent C alone");
    const d = habitHeldoutDetail(h);
    expect(d).toContain("+4.8 pp, 95% interval +1.7 to +7.8 pp; corrected for 14 abilities +0.4 to +8.8 pp");
    expect(d).toContain("3,143 rounds · 99 series");
    expect(d).toContain("507 series up to 2026-04-03, scored on the 216 after it.");
    expect(d).not.toContain("demo subset");
    expect(habitHeldoutDetail(habit({ check: { ...h.check, where: "full" } }))).toContain("Run on the full data (723 series with these casts), not on this demo subset.");
    expect(habitHeldoutFirst(habit({ check: { ...h.check, where: "full" } }))).toMatch(/^Full-data check, not this demo subset\. /);
  });

  it("limits: stability check, shrinking gaps, the 50% cut, the post-hoc line, origin not device", () => {
    const [a, b, c, d] = habitLimits(habit(), "Toxic screen", "Viper");
    expect(a).toBe("A stability check, not a confirmation: an earlier look had already seen these series. We tested 14 setup abilities, picked by a written rule; only Toxic screen passed.");
    expect(b).toBe("14 of the 14 team-vs-league gaps were smaller on later series than in that look (Toxic screen: +7.8 pp then, +4.8 pp now). Pooled over all 14, the edge is +1.9 pp (+0.3 to +3.6 pp), and with a 50% cut it is +0.4 pp (−0.9 to +1.5 pp), which would not hold.");
    expect(c).toBe("Checked after the result: at the 50% cut Toxic screen alone is +1.6 pp (+0.2 to +3.2 pp, 2,817 rounds), and its corrected interval includes 0; with 100,000 bootstrap draws the corrected lower bound at the main cut is +0.3 pp.");
    expect(d).toBe("The feed records where Viper stood at the cast, not where the device went.");
    expect(habitLimits(habit({ check: { ...habit().check, posthoc: null } }), "X", "Y")).toHaveLength(3);
    expect(habitLimits(habit(), "X", "Y").join(" ")).not.toMatch(/validated|confirmed|proves/i);
  });
});
