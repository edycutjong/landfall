import { describe, expect, it } from "vitest";
import type { Card, Habit, Spot } from "./api";
import { habitCover, habitHeadline, habitHeldoutCaption, habitHeldoutDetail, habitLimits, hasOwnSpot, ppEnd, ppRange } from "./habit";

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
    floor: 3,
    check: {
      ability: {
        hit_team: 0.728,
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
  return { plan: { k: spots.length, m_rounds: 40, n_rounds: 50, n_series: 9 }, spots, habit: h } as unknown as Card;
}

describe("habit copy", () => {
  it("formats signed point ends and ranges", () => {
    expect(ppEnd(0.017)).toBe("+1.7");
    expect(ppEnd(-0.009)).toBe("−0.9");
    expect(ppEnd(0.0001)).toBe("0.0");
    expect(ppRange(-0.009, 0.015)).toBe("−0.9 to +1.5 pp");
  });

  it("says 'sets up from these K spots' only when a spot is the team's own", () => {
    const own = card([spot(0, 0), spot(1, null)]);
    expect(hasOwnSpot(own)).toBe(true);
    expect(habitHeadline(own)).toEqual({ lead: "Opponent C sets up from", k: 2, tail: "spots" });
    const shared = card([spot(0, 0)]);
    expect(habitHeadline(shared)).toEqual({ lead: "Opponent C sets up where the league does:", k: 1, tail: "spot" });
    expect(habitHeadline(card([])).k).toBeNull();
  });

  it("labels the team's count as in-sample and reports hidden spots", () => {
    const t = habitCover(card([spot(0, 0), spot(1, null)], habit({ hidden: 1 })));
    expect(t).toContain("Their 2 spots were the origin in 40 of their 50 rounds; the league's usual 2 spots in 25.");
    expect(t).toContain("flatters them");
    expect(t).toContain("1 spot under 3 of their rounds is hidden.");
  });

  it("states the held-out check with both intervals, n and the cut", () => {
    const h = habit();
    expect(habitHeldoutCaption(h)).toBe("of later rounds had a throw from a team's own earlier spots, vs 68.0% from the league's");
    const d = habitHeldoutDetail(h);
    expect(d).toContain("+4.8 pp, 95% interval +1.7 to +7.8 pp; corrected for 14 abilities +0.4 to +8.8 pp");
    expect(d).toContain("3,143 rounds · 99 series, every team pooled");
    expect(d).toContain("507 series up to 2026-04-03, scored on the 216 after it");
  });

  it("prints the stability limit, the pooled edge and the 50% cut", () => {
    const [a, b, c] = habitLimits(habit(), "Toxic screen", "Viper");
    expect(a).toMatch(/^A stability check, not a confirmation\. Toxic screen is the one of 14 setup abilities/);
    expect(b).toBe("Pooled over all 14, the edge on later series is +1.9 pp (+0.3 to +3.6 pp), and with a 50% cut it is +0.4 pp (−0.9 to +1.5 pp), which would not hold.");
    expect(c).toBe("The origin is where Viper stood when casting, not where the device ended up.");
    expect(habitLimits(habit(), "X", "Y").join(" ")).not.toMatch(/validated|confirmed|proves/i);
  });
});
