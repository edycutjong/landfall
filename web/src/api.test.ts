import { describe, expect, it } from "vitest";
import { staticPath } from "./api";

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
