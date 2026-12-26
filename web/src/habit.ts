import type { Card, Habit } from "./api";
import { nf, pct, plural } from "./format";

/** Signed percentage points for one end of an interval: 0.017 -> "+1.7". */
export function ppEnd(x: number, digits = 1): string {
  const v = Math.round(x * 100 * 10 ** digits) / 10 ** digits;
  if (v === 0) return (0).toFixed(digits);
  return `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(digits)}`;
}

/** "+1.7 to +7.8 pp" */
export function ppRange(lo: number, hi: number, digits = 1): string {
  return `${ppEnd(lo, digits)} to ${ppEnd(hi, digits)} pp`;
}

/** True when at least one of the team's shown spots is not one of the league's usual spots. */
export function hasOwnSpot(card: Card): boolean {
  return card.spots.some((s) => s.league_rank == null);
}

export function habitHeadline(card: Card): { lead: string; k: number | null; tail: string } {
  const h = card.habit as Habit;
  const k = card.spots.length;
  if (k === 0) return { lead: `No spot of ${h.team.label}'s reaches ${h.floor} of their rounds`, k: null, tail: "" };
  if (hasOwnSpot(card)) return { lead: `${h.team.label} sets up from`, k, tail: k === 1 ? "spot" : "spots" };
  return { lead: `${h.team.label} sets up where the league does:`, k, tail: k === 1 ? "spot" : "spots" };
}

/** In-sample cover: the team's own spots vs the league's usual spots, on the team's rounds (all series). */
export function habitCover(card: Card): string {
  const h = card.habit as Habit;
  const n = card.plan.n_rounds;
  const k = card.spots.length;
  const theirs = k
    ? `Their ${k === 1 ? "spot was" : `${k} spots were`} the origin in ${nf.format(card.plan.m_rounds)} of their ${nf.format(n)} rounds`
    : `Their plan's spots each come from fewer than ${h.floor} of their ${nf.format(n)} rounds`;
  const league = `the league's usual ${h.league_k === 1 ? "spot" : `${h.league_k} spots`} in ${nf.format(h.m_league)}`;
  const hidden = h.hidden ? ` ${plural(h.hidden, "spot")} under ${h.floor} of their rounds ${h.hidden === 1 ? "is" : "are"} hidden.` : "";
  return `${theirs}; ${league}. Their count is on the rounds their spots were learned from, so it flatters them; the later-series check below does not.${hidden}`;
}

export function habitHeldoutCaption(h: Habit): string {
  return `of later rounds had a throw from a team's own earlier spots, vs ${pct(h.check.ability.hit_league, 1)} from the league's`;
}

export function habitHeldoutDetail(h: Habit): string {
  const a = h.check.ability;
  const c = a.corrected?.team_minus_league;
  const corrected = c ? `; corrected for ${h.check.pooled.n_abilities} abilities ${ppRange(c.lo, c.hi)}` : "";
  return (
    `${ppEnd(a.team_minus_league.point)} pp, 95% interval ${ppRange(a.team_minus_league.lo, a.team_minus_league.hi)}${corrected} · ` +
    `${nf.format(a.n_rounds)} rounds · ${nf.format(a.n_series)} series, every team pooled. Spots and plans learned on ` +
    `${nf.format(h.check.train_series)} series up to ${h.check.cut_date}, scored on the ${nf.format(h.check.test_series)} after it.`
  );
}

export function habitLimits(h: Habit, abilityLabel: string, agent: string): string[] {
  const p = h.check.pooled;
  const c50 = h.check.cut50.team_minus_league;
  return [
    `A stability check, not a confirmation. ${abilityLabel} is the one of ${p.n_abilities} setup abilities, chosen by a written rule after an earlier look at all series, that passed its own corrected test on later series.`,
    `Pooled over all ${p.n_abilities}, the edge on later series is ${ppEnd(p.team_minus_league.point)} pp (${ppRange(p.team_minus_league.lo, p.team_minus_league.hi)})` +
      (c50 ? `, and with a 50% cut it is ${ppEnd(c50.point)} pp (${ppRange(c50.lo, c50.hi)}), which ${h.check.cut50.holds ? "still holds" : "would not hold"}.` : "."),
    `The origin is where ${agent} stood when casting, not where the device ended up.`,
  ];
}
