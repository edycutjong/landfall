import { describe, expect, it } from "vitest";
import { staticPath, withTeam, type SavedCard } from "./api";

// the same cases as tests/test_export_static.py: the exporter names the files, this function asks for them
describe("hosted demo file names", () => {
  it("does not depend on the order of the query", () => {
    expect(staticPath("/api/scope?side=attacker&map=X", "/landfall/")).toBe("/landfall/api/scope/X.attacker.json");
    expect(staticPath("/api/scope?map=X&side=attacker", "/landfall/")).toBe("/landfall/api/scope/X.attacker.json");
  });
  it("names plain calls and unusual characters like the exporter", () => {
    expect(staticPath("/api/scopes", "/")).toBe("/api/scopes.json");
    expect(staticPath("/api/scope?ability=a&phase=post&map=M+1&side=attacker&team=A", "/")).toBe("/api/scope/a.M_1.post.attacker.A.json");
  });
});

describe("saved opponent", () => {
  const saved = { focus: null, casts: { x: [1, 2, 3], y: [1, 2, 3], t: [1, 2, 3], spot: [0, 0, 1], team: [0, 0, 0] }, by_team: { "opponent-a": { focus: { key: "opponent-a", n_rounds: 2 }, casts: [0, 2] } } } as unknown as SavedCard;
  it("marks the opponent's casts and counts on the league card, and leaves the league card alone", () => {
    expect(withTeam(saved, "opponent-a").casts.team).toEqual([1, 0, 1]);
    expect(withTeam(saved, "opponent-a").focus?.n_rounds).toBe(2);
    expect(withTeam(saved, null)).not.toHaveProperty("by_team");
    expect(withTeam(saved, null).casts.team).toEqual([0, 0, 0]);
  });
  it("answers like the API for an opponent with no saved card", () => {
    expect(() => withTeam(saved, "nobody")).toThrow("API 404");
  });
});
