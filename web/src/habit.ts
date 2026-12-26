import type { Card, Habit, Spot } from "./api";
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

function andList(xs: string[]): string {
  return xs.length < 2 ? (xs[0] ?? "") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
}

function when(s: Spot | undefined): string {
  return s && s.t_q1 != null && s.t_q3 != null ? `half its casts come ${s.t_q1.toFixed(0)}–${s.t_q3.toFixed(0)} s after round start` : "";
}

export function habitHeadline(card: Card): { lead: string; these: string; k: number | null; tail: string } {
  const h = card.habit as Habit;
  const k = card.spots.length;
  const tail = k === 1 ? "spot" : "spots";
  const these = k === 1 ? "this" : "these";
  if (k === 0) return { lead: `No spot of ${h.team.label}'s reaches ${h.floor} of their rounds`, these, k: null, tail: "" };
  if (hasOwnSpot(card)) return { lead: `${h.team.label} sets up from`, these, k, tail };
  return { lead: `${h.team.label} sets up where the league does:`, these, k, tail };
}

/** The coach's call, from fields already on the card: which spots are outside the league's usual ones (not "theirs
 * alone": other teams may use them too), how often the team also uses the league's other usual spots, and timing. */
export function habitCall(card: Card): string {
  if (!card.spots.length) return "";
  const h = card.habit as Habit;
  const lk = h.league_k === 1 ? "the league's usual spot" : `the league's ${h.league_k} usual spots`;
  const other = h.league_spots.filter((l) => !l.theirs && l.team_rounds > 0);
  const also = other.length
    ? ` They also cast from ${other.length === 1 ? "the league's other usual spot" : "the league's other usual spots"} in ${andList(other.map((l) => nf.format(l.team_rounds)))} rounds.`
    : "";
  const own = card.spots.filter((s) => s.league_rank == null);
  if (own.length === 1) {
    const t = when(own[0]);
    return `Spot ${own[0].rank + 1} is not one of ${lk} (${nf.format(own[0].n_rounds)} of their rounds${t ? `; ${t}` : ""}).${also}`;
  }
  if (own.length > 1) {
    return `Spots ${andList(own.map((s) => String(s.rank + 1)))} are not among ${lk} (${andList(own.map((s) => nf.format(s.n_rounds)))} of their rounds).${also}`;
  }
  const t = when(card.spots[0]);
  return `${card.spots.length > 1 ? "Their spots are all" : "Their spot is"} among the league's usual spots${t ? ` (spot 1: ${t})` : ""}: prepare the standard answer.${also}`;
}

/** In-sample cover: the team's own spots vs the league's usual spots, on the team's rounds with a pre-plant cast. */
export function habitCover(card: Card): string {
  const h = card.habit as Habit;
  const n = card.plan.n_rounds;
  const k = card.spots.length;
  const ab = card.scope.ability_label.toLowerCase();
  const base = `the ${nf.format(n)} rounds in which they cast ${ab} before the plant (${plural(card.plan.n_series, "series", "series")})`;
  const theirs = k
    ? `Their ${k === 1 ? "spot was" : `${k} spots were`} the origin in ${nf.format(card.plan.m_rounds)} of ${base}`
    : `Each spot of their plan comes from fewer than ${h.floor} of ${base}`;
  const league = `the league's usual ${h.league_k === 1 ? "spot" : `${h.league_k} spots`} in ${nf.format(h.m_league)}`;
  const hidden = h.hidden ? ` ${plural(h.hidden, "spot")} under ${h.floor} of their rounds ${h.hidden === 1 ? "is" : "are"} hidden.` : "";
  const caveat = k
    ? " Their count is on the rounds their spots were learned from, so it flatters them. The check above scores later series, for all teams together."
    : "";
  return `${theirs}; ${league}.${caveat}${hidden}`;
}

export function habitHeldHeading(h: Habit): string {
  return `Does the habit last? All teams together, not ${h.team.label} alone`;
}

export function habitHeldoutCaption(h: Habit, abilityLabel: string): string {
  return `of later ${abilityLabel.toLowerCase()} rounds came from the casting team's own earlier spots; the league's usual spots got ${pct(h.check.ability.hit_league, 1)}`;
}

export function habitHeldoutFirst(h: Habit): string {
  const full = h.check.where === "full" ? "Full-data check, not this demo subset. " : "";
  return `${full}A league-wide figure over ${nf.format(h.check.ability.n_team_scopes)} team, map and side cases; there is no later-series figure for ${h.team.label} alone. A stability check, not a confirmation (limits below).`;
}

export function habitHeldoutDetail(h: Habit): string {
  const a = h.check.ability;
  const c = a.corrected?.team_minus_league;
  const corrected = c ? `; corrected for ${h.check.pooled.n_abilities} abilities ${ppRange(c.lo, c.hi)}` : "";
  const where = h.check.where === "full" ? ` Run on the full data${h.check.full_series ? ` (${nf.format(h.check.full_series)} series with these casts)` : ""}, not on this demo subset.` : "";
  return (
    `${ppEnd(a.team_minus_league.point)} pp, 95% interval ${ppRange(a.team_minus_league.lo, a.team_minus_league.hi)}${corrected} · ` +
    `${nf.format(a.n_rounds)} rounds · ${nf.format(a.n_series)} series. Spots and plans learned on ` +
    `${nf.format(h.check.train_series)} series up to ${h.check.cut_date}, scored on the ${nf.format(h.check.test_series)} after it.${where}`
  );
}

export function habitLimits(h: Habit, abilityLabel: string, agent: string): string[] {
  const p = h.check.pooled;
  const c50 = h.check.cut50.team_minus_league;
  const a = h.check.ability.team_minus_league;
  const out = [
    `A stability check, not a confirmation: an earlier look had already seen these series. We tested ${p.n_abilities} setup abilities, picked by a written rule; only ${abilityLabel} passed.`,
    `${h.check.gaps_smaller} of the ${h.check.gaps_total} team-vs-league gaps were smaller on later series than in that look` +
      (h.check.context_gap != null ? ` (${abilityLabel}: ${ppEnd(h.check.context_gap)} pp then, ${ppEnd(a.point)} pp now)` : "") +
      `. Pooled over all ${p.n_abilities}, the edge is ${ppEnd(p.team_minus_league.point)} pp (${ppRange(p.team_minus_league.lo, p.team_minus_league.hi)})` +
      (c50 ? `, and with a 50% cut it is ${ppEnd(c50.point)} pp (${ppRange(c50.lo, c50.hi)}), which ${h.check.cut50.holds ? "still holds" : "would not hold"}.` : "."),
  ];
  const ph = h.check.posthoc;
  if (ph) {
    const t = ph.cut50.team_minus_league;
    out.push(
      `Checked after the result: at the 50% cut ${abilityLabel} alone is ${ppEnd(t.point)} pp (${ppRange(t.lo, t.hi)}, ${nf.format(ph.cut50.n_test_rounds)} rounds), and its corrected interval ${ph.cut50.corrected_above_zero ? "stays above 0" : "includes 0"}; with 100,000 bootstrap draws the corrected lower bound at the main cut is ${ppEnd(ph.corrected_100k_lo)} pp.`,
    );
  }
  out.push(`The feed records where ${agent} stood at the cast, not where the device went.`);
  return out;
}
