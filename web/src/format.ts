// Pure wording + number helpers. Every figure comes from the API payload; nothing here invents a number.
import type { Card, Focus } from "./api";

export const nf = new Intl.NumberFormat("en-US");

export function pct(x: number | null | undefined, digits = 1): string {
  if (x == null || !Number.isFinite(x)) return "–";
  return `${(x * 100).toFixed(digits)}%`;
}

export function pp(x: number, digits = 1): string {
  const v = x * 100;
  const s = v.toFixed(digits);
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}${s.replace("-", "")} pp`;
}

export function interval(lo: number, hi: number, digits = 1): string {
  return `${(lo * 100).toFixed(digits)}–${(hi * 100).toFixed(digits)}%`;
}

export function secs(x: number | null | undefined, digits = 1): string {
  if (x == null || !Number.isFinite(x)) return "–";
  return `${x.toFixed(digits)} s`;
}

export function titleCase(s: string): string {
  return s.replace(/(^|[-\s])(\w)/g, (_m, a: string, b: string) => `${a === "-" ? " " : a}${b.toUpperCase()}`);
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${nf.format(n)} ${n === 1 ? one : many}`;
}

/** Headline per the naming ladder (SETUPS.md): "Clear these K spots" only when K is 1-3 and the spots are separated. */
export function headline(card: Card): { lead: string; k: number | null; tail: string } {
  const { k, ladder } = card.plan;
  if (ladder === "spots" && k >= 1 && k <= 3) {
    return { lead: "Clear", k, tail: k === 1 ? "spot" : "spots" };
  }
  return { lead: "Thrown from one area", k: null, tail: "" };
}

/** The decision sentence (origin half of spec.md's canonical sentence; the landing half waits on the landing layer). */
export function decisionSentence(card: Card): string {
  const s = card.scope;
  const ref = s.phase === "post" ? "the plant" : "round start";
  const t = card.timing?.scope;
  const when = t ? `, thrown ${t.q1_s.toFixed(1)}–${secs(t.q3_s)} after ${ref} (median ${secs(t.median_s)}, ${plural(t.n_casts, "cast")})` : "";
  const p = card.plan;
  const share = pct(p.m_rounds / p.n_rounds, 0);
  const spots = p.ladder === "spots" ? `${plural(p.k, "spot")}` : "one area";
  return `${s.ability_label}${when}. Thrown from ${spots} in ${nf.format(p.m_rounds)} of ${nf.format(p.n_rounds)} rounds across ${nf.format(
    p.n_series,
  )} series (${share} of this scope's rounds)${p.ladder === "spots" ? ": clear them." : "."}`;
}

export function heldoutSentence(card: Card): string {
  const h = card.heldout;
  return `On series the plan never saw, the throw came from one of these spots in ${pct(h.hit)} of ${nf.format(h.n_rounds)} team-rounds (${interval(
    h.lo,
    h.hi,
  )}, 95%, ${nf.format(h.n_series)} series).`;
}

export function verdictSentence(card: Card): string {
  const v = card.verdict;
  const phase = card.scope.phase === "post" ? "after the plant" : "before the plant";
  const base = `Held-out test, ${card.scope.ability_label.toLowerCase()} ${phase} (${nf.format(v.n_test_rounds)} rounds, ${nf.format(v.n_test_series)} series)`;
  const tl = v.team_minus_league;
  if (v.reading === "habit") return `${base}: a team's own spots beat these league spots (${pp(tl.point)} [${pp(tl.lo)}, ${pp(tl.hi)}]).`;
  if (v.reading === "same_as_league")
    return `${base}: a team's own spots predicted its next series no better than these league spots (${pp(tl.point)} [${pp(tl.lo)}, ${pp(
      tl.hi,
    )}]). Teams throw where everyone throws.`;
  return `${base}: no team habit found; a team's own spots did no better than other teams' or the league's.`;
}

export function opponentSentence(f: Focus): string {
  if (!f.enough) return `${f.label}: only ${plural(f.n_rounds, "round")} in this scope (fewer than ${f.floor}), too few to give a share.`;
  return `${f.label} threw from one of these spots in ${nf.format(f.m_rounds)} of ${nf.format(f.n_rounds)} rounds (${pct(
    f.m_rounds / f.n_rounds,
    0,
  )}, ${plural(f.n_series, "series", "series")}).`;
}

/** Plant-clock timeline: when (ms into the reveal) a cast thrown at t seconds appears. Casts with no time appear last. */
export function appearAt(t: number | null, tMax: number, clockMs: number): number {
  if (t == null || !Number.isFinite(t)) return clockMs;
  const clamped = Math.max(0, Math.min(t, tMax));
  return (clamped / tMax) * clockMs;
}

export function easeOutCubic(x: number): number {
  const c = Math.max(0, Math.min(1, x));
  return 1 - (1 - c) ** 3;
}

export function easeOutBack(x: number): number {
  const c = Math.max(0, Math.min(1, x));
  const s = 1.70158;
  return 1 + (s + 1) * (c - 1) ** 3 + s * (c - 1) ** 2;
}
