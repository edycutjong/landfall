import type { Card, Spot } from "./api";

/** The evidence floor the plan was pre-registered at (setups.MIN_SPOT_CASTS): no stored spot has fewer rounds. */
export const FLOOR_DEFAULT = 5;
export const FLOOR_MIN = 3;
export const FLOOR_MAX = 15;

/**
 * The evidence floor: hide every spot of the pre-registered plan that was thrown in fewer than `floor` rounds, then
 * recount what is left. Nothing is rounded up: a spot under the floor is not drawn and not counted. The recount is
 * exact (each cast carries an anonymous round index), so the covered rounds are those that still have a throw from a
 * shown spot. The plan itself is not re-fitted, so the held-out check does not describe a shortened list: the card
 * carries `floorView` and the UI withholds that block while it is set.
 */
export function applyFloor(card: Card, floor: number): Card {
  const keep = card.spots.map((s) => s.n_rounds >= floor);
  const hidden = keep.filter((k) => !k).length;
  const unit = card.casts.unit;
  if (hidden === 0 || !unit || card.mode === "scout") return card;

  // old plan rank -> new rank (-1 = hidden)
  const remap = new Map<number, number>();
  const kept: Spot[] = [];
  card.spots.forEach((s, i) => {
    if (keep[i]) {
      remap.set(s.rank, kept.length);
      kept.push(s);
    }
  });
  const spot = card.casts.spot.map((r) => (r >= 0 ? remap.get(r) ?? -1 : -1));

  // rounds with a throw from each shown spot, and the team's rounds among them
  const rounds: Set<number>[] = kept.map(() => new Set<number>());
  const teamRounds: Set<number>[] = kept.map(() => new Set<number>());
  spot.forEach((r, i) => {
    if (r < 0) return;
    rounds[r].add(unit[i]);
    if (card.casts.team[i]) teamRounds[r].add(unit[i]);
  });
  const seen = new Set<number>();
  const spots = kept.map((s, r) => {
    let add = 0;
    for (const u of rounds[r]) {
      if (!seen.has(u)) {
        seen.add(u);
        add += 1;
      }
    }
    return { ...s, rank: r, adds_rounds: add };
  });

  let focus = card.focus;
  if (focus) {
    const idx = card.spots.map((_, i) => i).filter((i) => keep[i]);
    const hit = new Set<number>();
    teamRounds.forEach((t) => t.forEach((u) => hit.add(u)));
    focus = { ...focus, per_spot: idx.map((i) => focus!.per_spot[i]), m_rounds: hit.size };
  }

  const pairs = (card.plan.close_pairs ?? [])
    .filter((p) => p.every((r) => remap.has(r)))
    .map((p) => p.map((r) => remap.get(r)!));

  return {
    ...card,
    spots,
    focus,
    casts: { ...card.casts, spot },
    n_in_plan_casts: spot.filter((r) => r >= 0).length,
    plan: { ...card.plan, k: spots.length, m_rounds: seen.size, close_pairs: pairs },
    floorView: { floor, k_full: card.spots.length, hidden },
  };
}

/** What the control says under the slider, in words a coach can read. */
export function floorSentence(shown: Card, floor: number, full: Card): string {
  const v = shown.floorView;
  if (!v) {
    return floor <= FLOOR_DEFAULT
      ? `Every spot of the plan was thrown in at least ${FLOOR_DEFAULT} rounds, so a floor of ${floor} hides nothing.`
      : `Every spot of the plan was thrown in at least ${floor} rounds, so this floor hides nothing.`;
  }
  const left = shown.spots.length;
  if (left === 0) return `No spot of the plan was thrown in ${floor} rounds. Lower the floor to see them.`;
  return `${v.hidden} of ${v.k_full} spots ${v.hidden === 1 ? "was" : "were"} thrown in fewer than ${floor} rounds and ${v.hidden === 1 ? "is" : "are"} hidden. The ${left} left still have a throw in ${shown.plan.m_rounds} of ${full.plan.n_rounds} rounds.`;
}
