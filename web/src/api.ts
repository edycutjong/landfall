// Typed client for the landfall API (same origin, served by FastAPI on PORT 3107).

export type Phase = "post" | "pre";
export type Side = "attacker" | "defender";

export interface ScopeRef {
  ability: string;
  phase: Phase;
  map: string;
  side: Side;
  k: number;
  heldout_hit: number;
  heldout_units: number;
  heldout_series: number;
  ladder: "spots" | "one_area";
}

export interface ScopesResponse {
  /** data scope ("full" | "demo" | "synthetic"), also on /api/health; carried here so labels fail closed */
  scope?: string;
  self_team?: string;
  scopes: ScopeRef[];
  default: ScopeRef | null;
  abilities: Record<string, { label: string; agent: string; kind: "placed" | "thrown" }>;
  phases: Record<Phase, string>;
  sides: Record<Side, string>;
}

export interface Spot {
  rank: number;
  x: number;
  y: number;
  n_casts: number;
  n_rounds: number;
  n_series: number;
  t_q1: number | null;
  t_q3: number | null;
  spread_m: number | null;
  aim_spread_deg: number | null;
  lineup: boolean;
  dt_dmg_med: number | null;
  n_dmg: number;
  heading_deg: number | null;
  adds_rounds: number;
  league_rank?: number | null;
}

export interface Interval {
  point: number;
  lo: number;
  hi: number;
}

export interface Opponent {
  key: string;
  label: string;
  n_rounds: number;
  n_series: number;
}

export interface Focus extends Opponent {
  m_rounds: number;
  n_casts: number;
  per_spot: number[];
  enough: boolean;
  floor: number;
}

export interface TimingStats {
  n_casts: number;
  n_series: number;
  q1_s: number;
  median_s: number;
  q3_s: number;
}

export interface Card {
  scope: {
    ability: string;
    phase: Phase;
    map: string;
    side: Side;
    ability_label: string;
    agent: string;
    /** "placed": a device; its spots are where the player stood while placing it. */
    kind?: "placed" | "thrown";
    phase_label: string;
    side_label: string;
  };
  plan: { k: number; m_rounds: number; n_rounds: number; n_series: number; ladder: "spots" | "one_area"; radius_m: number; cover_target: number; close_pairs?: number[][] };
  /** lo/hi are null when the held-out rounds come from under 5 series (no bootstrap). */
  heldout: { hit: number; lo: number | null; hi: number | null; n_rounds: number; n_series: number };
  plan_matches_store: boolean;
  spots: Spot[];
  casts: { x: number[]; y: number[]; t: (number | null)[]; spot: number[]; team: number[]; unit?: number[] };
  /** Set by applyFloor when the evidence floor hides spots of the pre-registered plan. */
  floorView?: { floor: number; k_full: number; hidden: number };
  n_casts: number;
  n_in_plan_casts: number;
  opponents: Opponent[];
  focus: Focus | null;
  verdict: {
    /** the last two are for placeables: the date-ordered check did not pass, or was never run on this data */
    reading: "habit" | "same_as_league" | "no_habit" | "unproven" | "untested";
    where?: "store" | "full";
    n_abilities?: number;
    n_test_rounds: number;
    n_test_series: number;
    team_minus_league: Interval;
    team_minus_null: Interval;
    hit_team: number;
    hit_league: number;
  };
  timing: { reference: string; scope: (TimingStats & { map: string; side: string }) | null; pooled: TimingStats } | null;
  calibration: { verdict: string; abilities: Record<string, { model_median_m: number; medrange_median_m: number | null; n: number }> };
  names: "anon" | "real";
  mode?: "scout" | "habit";
  scout?: Scout;
  habit?: Habit;
}

/** Habit view (docs/PREPLANT.md): one opponent's own pre-plant plan beside the league's usual spots, plus the
 * date-ordered check pooled over every team's scopes of the ability. */
export interface Habit {
  team: { key: string; label: string };
  k_full: number;
  hidden: number;
  m_full: number;
  league_k: number;
  m_league: number;
  shared_spots: number;
  league_spots: { rank: number; x: number; y: number; theirs: boolean; n_rounds: number; team_rounds: number }[];
  floor: number;
  check: {
    where: "store" | "full";
    full_series: number | null;
    context_gap: number | null;
    gaps_total: number;
    gaps_smaller: number;
    posthoc: {
      cut50: { cut_date: string; n_test_rounds: number; n_test_series: number; team_minus_league: Interval; corrected_above_zero: boolean };
      corrected_100k_lo: number;
    } | null;
    ability: {
      hit_team: number;
      hit_team_ci: [number, number];
      hit_league: number;
      team_minus_league: Interval;
      team_minus_null: Interval;
      corrected: { level: number; team_minus_league: Interval; team_minus_null: Interval | null; both_above_zero: boolean } | null;
      n_rounds: number;
      n_series: number;
      n_team_scopes: number;
    };
    pooled: { n_abilities: number; team_minus_league: Interval; n_rounds: number; n_series: number; holds: boolean };
    cut50: { team_minus_league: Interval | null; holds: boolean };
    cut_date: string;
    train_series: number;
    test_series: number;
    protocol: string;
  };
}

export interface HabitScope {
  ability: string;
  map: string;
  side: Side;
  team: string;
  label: string;
  k: number;
  n_rounds: number;
  n_series: number;
  cover: number;
}

export interface HabitScopesResponse {
  ran: boolean;
  served: string[];
  abilities: Record<string, { label: string; agent: string }>;
  scopes: HabitScope[];
  default: HabitScope | null;
  floor: number;
  min_spot_rounds: number;
}

/** Self-scout block (Cloud9 GC): our plan's overlap with the league plan and the leave-one-series-out check. */
export interface Scout {
  team: string;
  league_k: number;
  m_league: number;
  n_rounds: number;
  shared_spots: number;
  league_card: { k: number; m_rounds: number; n_rounds: number; heldout: { hit: number; lo: number; hi: number; n_rounds: number; n_series: number } };
  heldout: {
    method: string;
    n_rounds: number;
    n_series: number;
    series_skipped: number;
    m_team: number;
    m_league: number;
    only_team: number;
    only_league: number;
    team: { rate: number; lo: number | null; hi: number | null } | null;
    league: { rate: number; lo: number | null; hi: number | null } | null;
    diff: { point: number; lo: number | null; hi: number | null } | null;
  };
}

export interface ScoutScope {
  ability: string;
  phase: Phase;
  map: string;
  side: Side;
  k: number;
  m_rounds: number;
  n_rounds: number;
  n_series: number;
  cover: number;
  ladder: "spots" | "one_area";
}

export interface ScoutScopesResponse {
  team: { key: string; label: string } | null;
  scopes: ScoutScope[];
  default: ScoutScope | null;
  floor: number;
}

export interface DemoView {
  id: "V1" | "V2" | "V3";
  kind: "scout-opponent" | "calibration" | "self-scout";
  ability: string;
  phase?: Phase;
  map?: string;
  side?: Side;
  team?: string;
  label?: string;
  n_rounds?: number;
  n_series?: number;
}

export type ScopeName = "demo" | "full" | "synthetic";

export interface ViewsResponse {
  scope: ScopeName;
  rule: string;
  views: DemoView[];
}

export interface Health {
  status: string;
  series_loaded?: number;
  scope?: ScopeName;
  /** the self-scout team: "Cloud9 GC" on GRID data, an invented team on the synthetic scope */
  self_team?: string;
  names?: "anon" | "real";
}

export interface ErrRow {
  id: string;
  label: string;
  n: number;
  median_m: number;
  p80_m: number;
  within_6m: number;
  median_ci: [number, number] | null;
  model_beats?: boolean;
}

export interface CovRow {
  estimator: string;
  rule: "gaussian" | "conformal";
  nominal: number;
  observed: number;
  ci: number[];
  n: number;
  semi_major_m: number | null;
  semi_minor_m: number | null;
}

export interface CalibrationResponse {
  gate: string;
  ran_at: string;
  abilities: Record<
    string,
    { casts: number; series: number; evidenced: number; yield: number; noise_floor_m: number | null; errors: ErrRow[]; coverage: CovRow[]; gate: string; gate_rule: string }
  >;
}

export interface MapBase {
  map: string;
  cell_cm: number;
  bounds_cm: [number, number, number, number];
  cells: { ix: number[]; iy: number[]; v: number[] };
  plants: { cell_cm: number; ix: number[]; iy: number[]; n: number[] };
  plant_areas: { id: number; x: number; y: number; n: number; share: number }[];
}

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(`API ${status}`);
  }
}

/** The hosted demo has no server: each API answer is a file named after its question (scripts/export_static.py
 * `static_path` writes them, so both must agree). `/api/scope?side=attacker&map=X` -> `<base>api/scope/X.attacker.json`. */
export function staticPath(path: string, base: string): string {
  const [name, query = ""] = path.split("?");
  const values = [...new URLSearchParams(query)].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)).map(([, v]) => v.replace(/[^A-Za-z0-9_-]/g, "_"));
  return `${base}${name.replace(/^\//, "")}${values.length ? `/${values.join(".")}` : ""}.json`;
}

export const STATIC = import.meta.env.MODE === "static";
/** The two hosted copies: the invented league (built by CI) and the results derived from GRID data (uploaded by the author). */
export const INVENTED_DEMO = "https://edycutjong.github.io/landfall/";
export const RESULTS_DEMO = "https://landfall.edycu.dev/";

/** Hosted copy: one file per scope holds the league card and, per opponent, their counts and which marks are theirs. */
export type SavedCard = Card & { by_team: Record<string, { focus: Focus; casts: number[] }> };

export function withTeam(saved: SavedCard, team: string | null): Card {
  const { by_team, ...card } = saved;
  if (!team) return card;
  const t = by_team[team];
  if (!t) throw new ApiError(404, "no saved answer for this opponent here");
  const theirs = new Set(t.casts);
  return { ...card, focus: t.focus, casts: { ...card.casts, team: card.casts.team.map((_, i) => (theirs.has(i) ? 1 : 0)) } };
}

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(STATIC ? staticPath(path, import.meta.env.BASE_URL) : path, { signal });
  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  scopes: (s?: AbortSignal) => get<ScopesResponse>("/api/scopes", s),
  map: (m: string, s?: AbortSignal) => get<MapBase>(`/api/map/${encodeURIComponent(m)}`, s),
  scope: (q: { ability: string; phase: Phase; map: string; side: Side; team?: string | null }, s?: AbortSignal) => {
    const p = new URLSearchParams({ ability: q.ability, phase: q.phase, map: q.map, side: q.side });
    if (STATIC) return get<SavedCard>(`/api/scope?${p.toString()}`, s).then((c) => withTeam(c, q.team ?? null));
    if (q.team) p.set("team", q.team);
    return get<Card>(`/api/scope?${p.toString()}`, s);
  },
  scoutScopes: (s?: AbortSignal) => get<ScoutScopesResponse>("/api/scout/scopes", s),
  scoutScope: (q: { ability: string; phase: Phase; map: string; side: Side }, s?: AbortSignal) =>
    get<Card>(`/api/scout/scope?${new URLSearchParams({ ability: q.ability, phase: q.phase, map: q.map, side: q.side }).toString()}`, s),
  views: (s?: AbortSignal) => get<ViewsResponse>("/api/demo/views", s),
  health: (s?: AbortSignal) => get<Health>("/api/health", s),
  calibration: (s?: AbortSignal) => get<CalibrationResponse>("/api/calibration", s),
  habitScopes: (s?: AbortSignal) => get<HabitScopesResponse>("/api/habit/scopes", s),
  habitScope: (q: { ability: string; map: string; side: Side; team: string }, s?: AbortSignal) =>
    get<Card>(`/api/habit/scope?${new URLSearchParams(q).toString()}`, s),
};
