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
  scopes: ScopeRef[];
  default: ScopeRef | null;
  abilities: Record<string, { label: string; agent: string }>;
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
    phase_label: string;
    side_label: string;
  };
  plan: { k: number; m_rounds: number; n_rounds: number; n_series: number; ladder: "spots" | "one_area"; radius_m: number; cover_target: number };
  heldout: { hit: number; lo: number; hi: number; n_rounds: number; n_series: number };
  plan_matches_store: boolean;
  spots: Spot[];
  casts: { x: number[]; y: number[]; t: (number | null)[]; spot: number[]; team: number[] };
  n_casts: number;
  n_in_plan_casts: number;
  opponents: Opponent[];
  focus: Focus | null;
  verdict: {
    reading: "habit" | "same_as_league" | "no_habit";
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

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { signal });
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
    if (q.team) p.set("team", q.team);
    return get<Card>(`/api/scope?${p.toString()}`, s);
  },
};
