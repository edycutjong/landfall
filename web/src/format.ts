// Pure wording + number helpers. Every figure comes from the API payload; nothing here invents a number.
import type { Card, Focus, Scout } from "./api";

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

/** True when both ends of an interval exist (the API sends null when there are under 5 series to bootstrap). */
export function hasInterval(lo: number | null | undefined, hi: number | null | undefined): boolean {
  return lo != null && hi != null && Number.isFinite(lo) && Number.isFinite(hi);
}

export function interval(lo: number | null | undefined, hi: number | null | undefined, digits = 1): string {
  if (!hasInterval(lo, hi)) return "no interval";
  return `${(lo! * 100).toFixed(digits)}–${(hi! * 100).toFixed(digits)}%`;
}

/** The interval clause of a held-out line; never prints an interval nobody computed. */
export function heldoutInterval(h: { lo: number | null; hi: number | null; n_series: number; hit?: number; n_rounds?: number }): string {
  if (!hasInterval(h.lo, h.hi)) return `no interval: ${plural(h.n_series, "series", "series")}, under the 5 a bootstrap needs`;
  // a bootstrap with no spread (every draw the same rate) sizes nothing: say why instead of printing "0.0–0.0%"
  if (Math.round(h.lo! * 1000) === Math.round(h.hi! * 1000)) {
    const n = h.n_rounds != null ? ` ${nf.format(h.n_rounds)}` : "";
    if (h.hit === 0) return `no spread: none of the${n} held-out rounds was hit, so the bootstrap cannot size the uncertainty`;
    if (h.hit === 1) return `no spread: all of the${n} held-out rounds were hit, so the bootstrap cannot size the uncertainty`;
    return "no spread: every bootstrap draw gave the same rate, so it cannot size the uncertainty";
  }
  return `95% interval ${interval(h.lo, h.hi)}`;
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

/** Plan spots the pre-registered ladder merges (1-based, sorted): centres within 2x the larger spread of another spot. */
export function blurredSpots(card: Card): number[] {
  const pairs = card.plan.close_pairs ?? [];
  return [...new Set(pairs.flat())].sort((a, b) => a - b).map((r) => r + 1);
}

/** "1 and 2", "1, 2 and 3". */
export function andList(xs: (string | number)[]): string {
  const s = xs.map(String);
  return s.length <= 1 ? s.join("") : `${s.slice(0, -1).join(", ")} and ${s[s.length - 1]}`;
}

/** Words for what the player did: a device is set up, everything else is thrown. */
export function act(card: Card): { past: string; Past: string; noun: string; a: string } {
  return card.scope.kind === "placed"
    ? { past: "set up", Past: "Set up", noun: "setup", a: "a setup" }
    : { past: "thrown", Past: "Thrown", noun: "throw", a: "a throw" };
}

/** Headline per the naming ladder (SETUPS.md): "Clear these K spots" only when K is 1-3 and the spots are separated.
 * Otherwise say which pins blur into one area, so the headline never contradicts the pins on the map. */
export function headline(card: Card): { lead: string; k: number | null; tail: string } {
  const { k, ladder } = card.plan;
  if (ladder === "spots" && k >= 1 && k <= 3) {
    return { lead: card.scope.kind === "placed" ? "Set up from" : "Clear", k, tail: k === 1 ? "spot" : "spots" };
  }
  const b = blurredSpots(card);
  if (b.length >= 2 && b.length === k) return { lead: `These ${k} spots blur into one area`, k: null, tail: "" };
  if (b.length >= 2) return { lead: `Spots ${andList(b)} blur into one area`, k: null, tail: "" };
  return { lead: `${act(card).Past} from one area`, k: null, tail: "" };
}

/** Why the card says "one area": the pre-registered separation rule, named on the pins it merged. */
export function blurNote(card: Card): string | null {
  if (card.plan.ladder === "spots") return null;
  const b = blurredSpots(card);
  if (b.length < 2) return null;
  return `Spots ${andList(b)} sit closer than twice their own spread, so the pre-registered rule will not call them separate: clear the area, not one pin.`;
}

/** What a round in this scope is: the plain-words denominator every count on the card uses. */
export function roundSet(card: Card): string {
  const s = card.scope;
  return `rounds with ${/^[aeiou]/i.test(s.ability_label) ? "an" : "a"} ${s.ability_label.toLowerCase()} ${act(card).past} by ${s.side === "attacker" ? "attackers" : "defenders"} ${s.phase_label}`;
}

/** The decision sentence (origin half of spec.md's canonical sentence; the landing half waits on the landing layer). */
export function decisionSentence(card: Card): string {
  const s = card.scope;
  const ref = s.phase === "post" ? "the plant" : "round start";
  const t = card.timing?.scope;
  const when = t ? ` (${plural(t.n_casts, "cast")}): half ${act(card).past} ${t.q1_s.toFixed(1)}–${secs(t.q3_s)} after ${ref}, median ${secs(t.median_s)}` : "";
  const p = card.plan;
  const b = blurredSpots(card);
  const from =
    p.ladder === "spots"
      ? `${act(card).Past} from ${p.k === 1 ? "this spot" : `these ${p.k} spots`}`
      : b.length >= 2 && b.length < p.k
        ? `${act(card).Past} from these ${p.k} spots (${andList(b)} count as one area)`
        : `${act(card).Past} from one area`;
  const share = p.n_rounds > 0 ? `${pct(p.m_rounds / p.n_rounds, 0)}, on the series used to pick them` : "on the series used to pick them";
  return `${s.ability_label}${when}. ${from} in ${nf.format(p.m_rounds)} of the ${nf.format(p.n_rounds)} ${roundSet(card)} (${share}; ${nf.format(
    p.n_series,
  )} series)${s.kind === "placed" ? ". Players stood here; GRID does not record where the device went." : p.ladder === "spots" ? ". Clear them." : "."}`;
}

/** Held-out spots are re-picked by the same rule on the other folds, so the line names those spots, not the drawn plan. */
export function heldoutSentence(card: Card): string {
  const h = card.heldout;
  return `Held out: in ${pct(h.hit)} of ${nf.format(h.n_rounds)} ${roundSet(card)} (${heldoutInterval(h)}; ${nf.format(
    h.n_series,
  )} series), ${act(card).a} came from spots picked by the same rule without that series.`;
}

/** The complement, said plainly: in this share of held-out rounds no throw came from the spots picked without them.
 *  One digit, like the held-out line it follows: the API sends the hit rounded to 3 decimals, so 0 digits double-rounds. */
export function elsewhereSentence(card: Card): string {
  return `In the other ${pct(1 - card.heldout.hit, 1)} of those rounds, no ${act(card).noun} came from them.`;
}

/** One short line beside the headline, driven by the pre-registered verdict for this ability and phase. */
export function verdictShort(card: Card): string {
  switch (card.verdict.reading) {
    case "habit":
      return "Teams' own spots beat the league's usual spots on held-out series.";
    case "same_as_league":
      return "League spots: on held-out series, teams' own spots did not measurably beat the league's usual spots.";
    case "unproven":
      return "League spots: no team habit is claimed. Teams' own spots did not beat these by enough in the later-series check.";
    case "untested":
      return "League spots: where all teams usually set this up. Whether one team repeats its own was not checked on this data.";
    default:
      return "League spots: held-out tests found no team habit for this throw.";
  }
}

/** Length of the replay clock: the 95th percentile of the scope's throw times, rounded up to 10 s (at least 20 s). */
export function clockMax(t: (number | null)[]): number {
  const v = t.filter((x): x is number => x != null && Number.isFinite(x) && x >= 0).sort((a, b) => a - b);
  if (!v.length) return 20;
  const p95 = v[Math.min(v.length - 1, Math.floor(0.95 * (v.length - 1)))];
  return Math.max(20, Math.ceil(p95 / 10) * 10);
}

/** Nearest data-derived plant area to a point (cm), with its distance in metres. */
export function nearestArea(x: number, y: number, areas: { id: number; x: number; y: number }[]): { id: number; m: number } | null {
  let best: { id: number; m: number } | null = null;
  for (const a of areas) {
    const m = Math.hypot(a.x - x, a.y - y) / 100;
    if (!best || m < best.m) best = { id: a.id, m };
  }
  return best;
}

export function verdictSentence(card: Card): string {
  const v = card.verdict;
  if (v.reading === "untested") return "";
  if (v.reading === "unproven") {
    const d = v.team_minus_league;
    return `Later-series check${v.where === "full" ? " on the full data" : ""}, ${card.scope.ability_label.toLowerCase()} before the plant (${nf.format(v.n_test_rounds)} rounds, ${nf.format(
      v.n_test_series,
    )} series), all maps and sides pooled: a team's own earlier spots against the league's, ${pp(d.point)} [${pp(d.lo)}, ${pp(d.hi)}], corrected for testing ${
      v.n_abilities
    } abilities. The interval includes zero, so no team habit is claimed.`;
  }
  const phase = card.scope.phase === "post" ? "after the plant" : "before the plant";
  const base = `Held-out test, ${card.scope.ability_label.toLowerCase()} ${phase} (${nf.format(v.n_test_rounds)} rounds, ${nf.format(v.n_test_series)} series)`;
  const tl = v.team_minus_league;
  if (v.reading === "habit")
    return `${base}, all maps and sides pooled: a team's own spots from its other series caught more of its held-out rounds than other teams' usual spots on the same map and side, with the same number of spots (${pp(
      tl.point,
    )} [${pp(tl.lo)}, ${pp(tl.hi)}]; series split at random, not by date).`;
  if (v.reading === "same_as_league")
    return `${base}, all maps and sides pooled: a team's own spots from its other series did not catch measurably more of its held-out rounds than other teams' usual spots on the same map and side, with the same number of spots (${pp(
      tl.point,
    )} [${pp(tl.lo)}, ${pp(tl.hi)}]; series split at random, not by date).`;
  const tn = v.team_minus_null;
  return `${base}, all maps and sides pooled: no team habit found; a team's own spots from its other series did not catch measurably more of its held-out rounds than another team's spots (${pp(
    tn.point,
  )} [${pp(tn.lo)}, ${pp(tn.hi)}], on rounds with another team to compare) or the league's usual spots (${pp(tl.point)} [${pp(tl.lo)}, ${pp(
    tl.hi,
  )}]); series split at random, not by date.`;
}

export function opponentSentence(f: Focus): string {
  if (!f.enough) return `${f.label}: only ${plural(f.n_rounds, "round")} with this ability here (fewer than ${f.floor}), too few to give a share.`;
  return `${f.label} used one of these spots in ${nf.format(f.m_rounds)} of its ${nf.format(f.n_rounds)} rounds with this ability (${pct(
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

export const LOCK_MS = 640;

/** Lock-on pulse for a spot ring, `ms` after its ring starts drawing: a circle that contracts from 3.4x the ring's
 *  radius onto it, fading in fast and out slowly. null outside the pulse (before it starts, after LOCK_MS). */
export function lockOn(ms: number): { scale: number; opacity: number } | null {
  if (!(ms > 0) || ms >= LOCK_MS) return null;
  const t = ms / LOCK_MS;
  const scale = 1 + 2.4 * (1 - easeOutCubic(t));
  const opacity = 0.75 * (t < 0.2 ? t / 0.2 : 1 - (t - 0.2) / 0.8);
  return { scale, opacity };
}

// ---------------------------------------------------------------- self-scout (Cloud9 GC): "what we give away"

/** Self-scout headline: the held-out verdict leads (the in-sample plan is context, never the claim). */
export function scoutHeadline(card: Card): { lead: string; k: number | null; tail: string } {
  const h = card.scout?.heldout;
  const lead = !h ? "Too few series to check" : scoutReading(h).headline;
  return { lead, k: null, tail: "" };
}

/** How many of our spots are the league's own (opponents clear those anyway) and how many are ours alone (the tell). */
export function scoutOverlap(card: Card, sc: Scout): string {
  const k = card.spots.length;
  const ours = k - sc.shared_spots;
  if (k === 0) return "No spot of ours repeats often enough to name.";
  if (ours === 0) return k === 1 ? "Our one spot is also a league spot." : `All ${k} of our spots are also league spots.`;
  if (sc.shared_spots === 0) return k === 1 ? "Our one spot is not in the league plan." : `None of our ${k} spots is in the league plan.`;
  return `${sc.shared_spots} of our ${k} spots ${sc.shared_spots === 1 ? "is also a league spot" : "are also league spots"}; ${ours} ${ours === 1 ? "is" : "are"} not in the league plan.`;
}

/** The self-scout plan sentence, labelled in-sample: how we looked on the series used to pick the spots. */
export function scoutSentence(card: Card): string {
  const s = card.scope;
  const p = card.plan;
  const sc = card.scout;
  const b = blurredSpots(card);
  const from =
    p.ladder === "spots"
      ? `from ${p.k === 1 ? "this spot" : `these ${p.k} spots`}`
      : b.length >= 2 && b.length < p.k
        ? `from our ${p.k} spots (spots ${andList(b)} are too close to count apart)`
        : b.length >= 2
          ? `from one area (our ${p.k} spots are too close to count apart)`
          : "from one area";
  const rounds = `rounds with ${/^[aeiou]/i.test(s.ability_label) ? "an" : "a"} ${s.ability_label.toLowerCase()} ${s.phase_label}`;
  const league = sc ? ` The league's ${plural(sc.league_k, "spot")} catch ${nf.format(sc.m_league)} of the same ${nf.format(sc.n_rounds)}.` : "";
  return `On the ${plural(p.n_series, "series", "series")} used to pick them, we ${s.kind === "placed" ? "set up" : "threw"} ${from} in ${nf.format(p.m_rounds)} of our ${nf.format(p.n_rounds)} ${rounds} (${pct(
    p.n_rounds ? p.m_rounds / p.n_rounds : 0,
    0,
  )}).${league} ${scoutCaveat(sc?.heldout)}`;
}

/** How the in-sample sentence ends depends on whether the held-out check could actually run and call the gap. */
function scoutCaveat(h: Scout["heldout"] | undefined): string {
  if (!h || !h.diff || h.n_rounds === 0 || h.diff.lo == null)
    return "That is the picture only: too few of our series to check whether it carries to a new one.";
  return "That is the picture, not the proof: the held-out check above says whether it carries to a series the spots never saw.";
}

/** Plain reading of the leave-one-series-out check; the interval decides, never the point estimate alone. */
export function scoutReading(h: Scout["heldout"]): { tone: "tell" | "even" | "league"; headline: string; text: string } {
  const d = h.diff;
  if (!d || h.n_rounds === 0) return { tone: "even", headline: "Too few series to check", text: "Not enough held-out rounds to compare." };
  if (d.lo != null && d.lo > 0)
    return { tone: "tell", headline: "Our habit gives us away", text: "Our own past reads us better than the league's spots on series it never saw: a real tell. Vary these spots." };
  if (d.hi != null && d.hi < 0)
    return { tone: "league", headline: "The league reads us better than our past", text: "The league's spots read us better than our own past on held-out series: no habit of ours to hide." };
  if (d.lo == null || d.hi == null)
    return {
      tone: "even",
      headline: "Too few series to call",
      text: `${plural(h.n_series, "series", "series")} is under the 5 needed for an interval, so the gap can't be called. Read the spots, not the gap.`,
    };
  if (h.only_team === 0 && h.only_league === 0)
    return {
      tone: "even",
      headline: "No tell we can prove",
      text: `In every held-out series our own spots and the league's caught exactly the same ${plural(h.m_team, "round")}: in these ${plural(
        h.n_series,
        "series",
        "series",
      )} our past added nothing over the league's spots, which is not proof there is none.`,
    };
  if (Math.round(d.lo * 100) === Math.round(d.hi * 100))
    return {
      tone: "even",
      headline: "No tell we can prove",
      text: `In every held-out series both plans caught the same number of rounds (${nf.format(h.m_team)} of ${nf.format(h.n_rounds)} in all); ${plural(
        h.only_team,
        "round",
      )} swapped each way. No series differed, so this check cannot size the uncertainty: in these ${plural(h.n_series, "series", "series")} we found no extra give-away, which is not proof there is none.`,
    };
  return {
    tone: "even",
    headline: "No tell we can prove",
    text: `Not separable on ${plural(h.n_series, "series", "series")}: the gap between our own past and the league's spots could be anywhere from ${ppSigned(d.lo)} to ${ppSigned(d.hi)} points.`,
  };
}

function ppSigned(x: number): string {
  const v = Math.round(x * 100);
  return v > 0 ? `+${v}` : v < 0 ? `\u2212${-v}` : "0";
}

/** "29" when both quartiles round to the same second, else "4–18". */
export function halfRange(q1: number, q3: number): string {
  const a = q1.toFixed(0);
  const b = q3.toFixed(0);
  return a === b ? a : `${a}–${b}`;
}

/** The plate's title cartouche (a2a r04): a scope line (map · ability · side · phase · provenance) and, for the league
 * plan, the decision with its held-out check, or the check withheld while the evidence floor is moved. `room` is the
 * free width in px left of the zoom buttons; the short scope form is used when the long one would not fit. */
export function plateTitle(
  card: Card,
  provenance: string | null,
  width: number,
  room: number,
): { scopeLine: string; decisionHead: string; decisionSub: string } {
  const s = card.scope;
  const phaseWord = s.phase === "post" ? "post-plant" : "pre-plant";
  const side = card.mode === "scout" ? (s.side === "attacker" ? "us attacking" : "us defending") : s.side === "attacker" ? "attackers" : "defenders";
  const whose = card.mode === "scout" || card.mode === "habit" ? null : "league spots";
  const long = [whose, titleCase(s.map), `${s.ability_label} (${s.agent})`, side, phaseWord, provenance].filter(Boolean).join(" · ").toUpperCase();
  const short = [whose, titleCase(s.map), s.ability_label, s.side === "attacker" ? "att" : "def", phaseWord, provenance].filter(Boolean).join(" · ").toUpperCase();
  const k = card.spots.length;
  const held = card.heldout?.hit;
  const narrow = width < 640;
  // a one-area scope keeps the app's own headline ("blur into one area" / "Thrown from one area"), never "Clear these K"
  const h = k > 0 && card.plan.ladder !== "spots" ? headline(card) : null;
  const decisionHead =
    k === 0
      ? card.floorView ? `No spot at floor ${card.floorView.floor}` : s.kind === "placed" ? "No repeated spot" : "No spot to clear"
      : h && h.k === null ? h.lead : `${s.kind === "placed" ? "Set up from" : "Clear"} ${k === 1 ? "this spot" : `these ${k}`}`;
  const decisionSub = card.floorView
    ? narrow ? "· check withheld" : "· held-out check withheld"
    : held == null
      ? ""
      : narrow
        ? `· ${pct(held, 1)} of ${nf.format(card.heldout.n_rounds)} held-out rds`
        : `· ${pct(held, 1)} of ${nf.format(card.heldout.n_rounds)} held-out rounds`;
  // a phone has no room for "league spots" or the scope's name; where the data is from always stays
  const tiny = [titleCase(s.map), s.ability_label, s.side === "attacker" ? "att" : "def", phaseWord, provenance?.split(" · ")[0]].filter(Boolean).join(" · ").toUpperCase();
  return { scopeLine: long.length * 7.6 <= room ? long : short.length * 5.8 <= room ? short : tiny, decisionHead, decisionSub };
}
