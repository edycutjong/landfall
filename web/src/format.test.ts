import { describe, expect, it } from "vitest";
import type { Card, Focus } from "./api";
import { placePins } from "./Chart";
import { appearAt, clockMax, decisionSentence, elsewhereSentence, headline, heldoutInterval, heldoutSentence, interval, LOCK_MS, lockOn, nearestArea, opponentSentence, pct, plateTitle, pp, verdictShort, verdictSentence } from "./format";

// Synthetic card: every number below is made up for the test, not taken from GRID data.
function card(over: Partial<Card> = {}): Card {
  return {
    scope: { ability: "shock-bolt", phase: "post", map: "synthmap", side: "attacker", ability_label: "Shock bolt", agent: "Sova", phase_label: "after the plant", side_label: "Attack" },
    plan: { k: 2, m_rounds: 30, n_rounds: 120, n_series: 40, ladder: "spots", radius_m: 2.5, cover_target: 0.8 },
    heldout: { hit: 0.2, lo: 0.15, hi: 0.25, n_rounds: 120, n_series: 40 },
    plan_matches_store: true,
    spots: [],
    casts: { x: [], y: [], t: [], spot: [], team: [] },
    n_casts: 150,
    n_in_plan_casts: 40,
    opponents: [],
    focus: null,
    verdict: {
      reading: "same_as_league",
      n_test_rounds: 1000,
      n_test_series: 300,
      team_minus_league: { point: -0.011, lo: -0.03, hi: 0.009 },
      team_minus_null: { point: 0.026, lo: 0.01, hi: 0.042 },
      hit_team: 0.15,
      hit_league: 0.16,
    },
    timing: { reference: "plant", scope: { map: "synthmap", side: "attacker", n_casts: 150, n_series: 40, q1_s: 5.45, median_s: 12.95, q3_s: 21.61 }, pooled: { n_casts: 1, n_series: 1, q1_s: 1, median_s: 1, q3_s: 1 } },
    calibration: { verdict: "FAIL", abilities: {} },
    names: "anon",
    ...over,
  };
}

describe("number formatting", () => {
  it("formats shares, intervals and signed points", () => {
    expect(pct(0.15)).toBe("15.0%");
    expect(pct(null)).toBe("–");
    expect(interval(0.123, 0.178)).toBe("12.3–17.8%");
    expect(pp(-0.011)).toBe("−1.1 pp");
    expect(pp(0.026)).toBe("+2.6 pp");
    expect(pp(0)).toBe("0.0 pp");
  });
});

describe("naming ladder", () => {
  it("says 'Clear these K spots' only for K 1-3 with separated spots", () => {
    expect(headline(card())).toEqual({ lead: "Clear", k: 2, tail: "spots" });
    expect(headline(card({ plan: { ...card().plan, k: 1 } })).tail).toBe("spot");
    expect(headline(card({ plan: { ...card().plan, ladder: "one_area" } })).k).toBeNull();
    expect(headline(card({ plan: { ...card().plan, k: 0 } })).k).toBeNull();
  });
});

describe("decision sentence", () => {
  it("uses only payload numbers, one unit on the time range, and the cover share", () => {
    const s = decisionSentence(card());
    expect(s).toContain("(150 casts): half thrown 5.5–21.6 s after the plant, median 1");
    expect(s).toContain("Thrown from these 2 spots in 30 of the 120 rounds with a shock bolt thrown by attackers after the plant (25%, on the series used to pick them; 40 series). Clear them.");
    expect(s).not.toMatch(/s–\d/);
  });
  it("drops the instruction when the ladder says one area", () => {
    const s = decisionSentence(card({ plan: { ...card().plan, ladder: "one_area" } }));
    expect(s).toContain("Thrown from one area in 30 of the 120");
    expect(s).not.toContain("Clear them");
  });
  it("references round start before the plant", () => {
    expect(decisionSentence(card({ scope: { ...card().scope, phase: "pre" } }))).toContain("after round start");
  });
});

describe("verdict + opponent wording", () => {
  it("says the team's own spots did no better than the league's, without overstating shared location", () => {
    expect(verdictSentence(card())).toContain("did not catch measurably more of its held-out rounds than other teams' usual spots");
    expect(verdictSentence(card())).not.toContain("these league spots");
    expect(verdictSentence(card())).toContain("not by date");
    expect(verdictSentence(card())).not.toContain("next series");
    expect(verdictSentence(card())).not.toContain("everyone throws");
  });
  it("never gives a share below the evidence floor", () => {
    const f: Focus = { key: "k", label: "Opponent A", n_rounds: 3, n_series: 2, m_rounds: 1, n_casts: 4, per_spot: [1, 0], enough: false, floor: 5 };
    expect(opponentSentence(f)).toContain("too few to give a share");
    expect(opponentSentence(f)).not.toMatch(/%/);
    expect(opponentSentence({ ...f, n_rounds: 20, m_rounds: 5, enough: true })).toContain("5 of its 20 rounds with this ability (25%");
  });
  it("gives a short verdict line per reading and the held-out complement", () => {
    expect(verdictShort(card())).toContain("teams' own spots did not measurably beat the league's usual spots");
    expect(verdictShort(card({ verdict: { ...card().verdict, reading: "no_habit" } }))).toContain("no team habit");
    expect(elsewhereSentence(card())).toBe("In the other 80.0% of those rounds, no throw came from them.");
    // 65 of 448 held-out rounds = 14.51%: the API sends 0.145; the line and its complement must still add up to 100.
    const c145 = card({ heldout: { ...card().heldout, hit: 0.145, n_rounds: 448 } });
    expect(heldoutSentence(c145)).toContain("in 14.5% of 448");
    expect(elsewhereSentence(c145)).toBe("In the other 85.5% of those rounds, no throw came from them.");
  });
  it("never prints an interval nobody computed (under 5 series the API sends null)", () => {
    const c = card();
    const noCi = card({ heldout: { ...c.heldout, lo: null, hi: null, n_series: 3 } });
    expect(heldoutSentence(noCi)).toContain("no interval: 3 series, under the 5 a bootstrap needs");
    expect(heldoutSentence(noCi)).not.toMatch(/0\.0–0\.0%/);
    expect(heldoutInterval(c.heldout)).toMatch(/^95% interval \d/);
    expect(interval(null, 0.2)).toBe("no interval");
    expect(heldoutSentence(c)).toContain("spots picked by the same rule without that series");
  });
});

describe("placeables: where the player stood, no team habit", () => {
  const base = card();
  const trap = (over: Partial<Card> = {}) =>
    card({
      scope: { ...base.scope, ability: "alarmbot", ability_label: "Alarmbot", agent: "Killjoy", kind: "placed", phase: "pre", phase_label: "before the plant" },
      verdict: { ...base.verdict, reading: "unproven", where: "store", n_abilities: 14, team_minus_league: { point: 0.054, lo: -0.02, hi: 0.128 } },
      ...over,
    });
  it("never says thrown or clear", () => {
    for (const s of [headline(trap()).lead, decisionSentence(trap()), heldoutSentence(trap()), elsewhereSentence(trap()), plateTitle(trap(), null, 900, 900).decisionHead])
      expect(s).not.toMatch(/throw|clear/i);
    expect(headline(trap()).lead).toBe("Set up from");
    expect(decisionSentence(trap())).toContain("rounds with an alarmbot set up by attackers before the plant");
    expect(decisionSentence(trap())).toContain("Players stood here");
  });
  it("prints the corrected interval and claims no habit", () => {
    expect(verdictSentence(trap())).toContain("+5.4 pp [−2.0 pp, +12.8 pp], corrected for testing 14 abilities");
    expect(verdictSentence(trap())).toContain("no team habit is claimed");
    expect(verdictShort(trap())).toContain("no team habit is claimed");
  });
  it("prints no numbers when the check never ran on this data", () => {
    const u = trap({ verdict: { reading: "untested" } as Card["verdict"] });
    expect(verdictSentence(u)).toBe("");
    expect(verdictShort(u)).not.toMatch(/\d/);
  });
});

describe("plant clock", () => {
  it("maps throw time to reveal time and sends unknown times last", () => {
    expect(appearAt(0, 40, 1600)).toBe(0);
    expect(appearAt(20, 40, 1600)).toBe(800);
    expect(appearAt(99, 40, 1600)).toBe(1600);
    expect(appearAt(null, 40, 1600)).toBe(1600);
    expect(appearAt(-3, 40, 1600)).toBe(0);
  });
});

describe("clock length + landmarks", () => {
  it("takes the clock from the data's 95th percentile, rounded up to 10 s, never under 20 s", () => {
    expect(clockMax([1, 2, 3])).toBe(20);
    expect(clockMax(Array.from({ length: 100 }, (_, i) => i * 2))).toBe(190);
    expect(clockMax([null, NaN, -1])).toBe(20);
  });
  it("finds the nearest plant area in metres", () => {
    expect(nearestArea(0, 0, [{ id: 1, x: 1000, y: 0 }, { id: 2, x: 300, y: 400 }])).toEqual({ id: 2, m: 5 });
    expect(nearestArea(0, 0, [])).toBeNull();
  });
});

describe("pin layout", () => {
  const boxOf = (c: { x: number; y: number }, p: { dx: number; dy: number; left: boolean }, w: number) => {
    const x = c.x + p.dx;
    return p.left ? { x0: x - 16 - w, x1: x + 16, y0: c.y + p.dy - 16, y1: c.y + p.dy + 16 } : { x0: x - 16, x1: x + 16 + w, y0: c.y + p.dy - 16, y1: c.y + p.dy + 16 };
  };
  it("keeps labels of nearby spots from overlapping", () => {
    const centres = [
      { x: 400, y: 300 },
      { x: 430, y: 310 },
      { x: 415, y: 335 },
    ];
    const w = [100, 100, 100];
    const pins = placePins(centres, w, 18);
    const boxes = pins.map((p, i) => boxOf(centres[i], p, w[i]));
    for (let i = 0; i < boxes.length; i++)
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i];
        const b = boxes[j];
        expect(a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1).toBe(false);
      }
  });
  it("puts a lone spot's pin up and to the right", () => {
    const [p] = placePins([{ x: 100, y: 100 }], [80], 18);
    expect(p.dx).toBeGreaterThan(0);
    expect(p.dy).toBeLessThan(0);
    expect(p.left).toBe(false);
  });
});

describe("lockOn", () => {
  it("is off before the ring starts and after the pulse", () => {
    expect(lockOn(-1)).toBeNull();
    expect(lockOn(0)).toBeNull();
    expect(lockOn(LOCK_MS)).toBeNull();
    expect(lockOn(Number.NaN)).toBeNull();
  });
  it("contracts from wide onto the ring and fades out", () => {
    const early = lockOn(10)!;
    const late = lockOn(LOCK_MS - 10)!;
    expect(early.scale).toBeGreaterThan(3.2);
    expect(late.scale).toBeLessThan(1.01);
    expect(late.scale).toBeGreaterThanOrEqual(1);
    expect(lockOn(0.2 * LOCK_MS)!.opacity).toBeCloseTo(0.75, 5);
    expect(late.opacity).toBeLessThan(0.05);
  });
});

describe("plate title cartouche (a2a r04)", () => {
  it("names scope, provenance, the decision and its held-out check on a wide plate", () => {
    const two = [{}, {}] as Card["spots"];
    const t = plateTitle(card({ spots: two }), "Full scope", 1440, 900);
    expect(t.scopeLine).toBe("LEAGUE SPOTS · SYNTHMAP · SHOCK BOLT (SOVA) · ATTACKERS · POST-PLANT · FULL SCOPE");
    expect(t.decisionHead).toBe("Clear these 2");
    expect(t.decisionSub).toBe(`· ${pct(0.2, 1)} of 120 held-out rounds`);
  });
  it("never prints a held-out figure while the evidence floor is moved", () => {
    const t = plateTitle(card({ floorView: { floor: 8, k_full: 2, hidden: 1 } }), null, 1440, 900);
    expect(t.decisionSub).toBe("· held-out check withheld");
    expect(t.decisionSub).not.toMatch(/%/);
  });
  it("uses the short scope form when the long one would reach the zoom buttons", () => {
    const t = plateTitle(card(), "Demo scope", 1280, 420);
    expect(t.scopeLine).toBe("LEAGUE SPOTS · SYNTHMAP · SHOCK BOLT · ATT · POST-PLANT · DEMO SCOPE");
    expect(plateTitle(card(), "GRID data · full scope", 390, 300).scopeLine).toBe("SYNTHMAP · SHOCK BOLT · ATT · POST-PLANT · GRID DATA");
  });
  it("says 'this spot' for a one-spot plan and names the empty floor case", () => {
    expect(plateTitle(card({ spots: [{}] as Card["spots"] }), null, 1440, 900).decisionHead).toBe("Clear this spot");
    expect(plateTitle(card(), null, 1440, 900).decisionHead).toBe("No spot to clear");
    const one = card();
    expect(plateTitle({ ...one, spots: [], floorView: { floor: 9, k_full: 2, hidden: 2 } }, null, 1440, 900).decisionHead).toBe("No spot at floor 9");
  });
  it("keeps the one-area headline on a one_area scope instead of 'Clear these K'", () => {
    const c = card({ spots: [{}, {}] as Card["spots"] });
    const t = plateTitle({ ...c, plan: { ...c.plan, ladder: "one_area" } }, null, 1440, 900);
    expect(t.decisionHead).not.toMatch(/^Clear/);
  });
});
