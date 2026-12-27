import type { ReactNode } from "react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, INVENTED_DEMO, RESULTS_DEMO, STATIC, api, type Card, type DemoView, type Health, type MapBase, type Phase, type ScopesResponse, type ScoutScope, type ScoutScopesResponse, type Side, type ViewsResponse } from "./api";
import { CalibrationPage } from "./Calibration";
import { ChipGroup } from "./ChipGroup";
import { HabitsPage } from "./Habits";
import { CLOCK_MS, Chart } from "./Chart";
import { FLOOR_DEFAULT, FLOOR_MAX, FLOOR_MIN, applyFloor, floorSentence } from "./floor";
import {
  act,
  decisionSentence,
  halfRange,
  pp,
  scoutHeadline,
  blurNote,
  scoutOverlap,
  scoutReading,
  scoutSentence,
  elsewhereSentence,
  hasInterval,
  heldoutInterval,
  headline,
  heldoutSentence,
  interval,
  nearestArea,
  nf,
  opponentSentence,
  pct,
  plural,
  secs,
  titleCase,
  verdictSentence,
  verdictShort,
} from "./format";

type View = "opponent" | "scout" | "habits" | "calibration";

interface Sel {
  ability: string;
  phase: Phase;
  map: string;
  side: Side;
  team: string | null;
}

const SIDE_LABEL: Record<Side, string> = { attacker: "Attackers", defender: "Defenders" };

function usePrefersReducedMotion(): boolean {
  const [r, setR] = useState(() => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const m = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setR(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return r;
}

function readHash(): Partial<Sel> & { view?: View } {
  const p = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const out: Partial<Sel> & { view?: View } = {};
  if (p.get("view") === "scout" || p.get("view") === "habits" || p.get("view") === "calibration") out.view = p.get("view") as View;
  if (p.get("ability")) out.ability = p.get("ability")!;
  if (p.get("phase") === "post" || p.get("phase") === "pre") out.phase = p.get("phase") as Phase;
  if (p.get("map")) out.map = p.get("map")!;
  if (p.get("side") === "attacker" || p.get("side") === "defender") out.side = p.get("side") as Side;
  if (p.get("team")) out.team = p.get("team");
  return out;
}

export function App() {
  const reduced = usePrefersReducedMotion();
  const [scopes, setScopes] = useState<ScopesResponse | null>(null);
  const [scout, setScout] = useState<ScoutScopesResponse | null>(null);
  const [views, setViews] = useState<ViewsResponse | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [view, setView] = useState<View>("opponent");
  const [sel, setSel] = useState<Sel | null>(null);
  const [card, setCard] = useState<Card | null>(null);
  const [base, setBase] = useState<MapBase | null>(null);
  const [calAbility, setCalAbility] = useState<string | null>(null);
  const [error, setError] = useState<{ status: number; detail: unknown } | null>(null);
  const [loading, setLoading] = useState(true);
  const [hovered, setHovered] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [replay, setReplay] = useState(0);
  const [settled, setSettled] = useState(false);
  // the evidence floor: spots of the plan thrown in fewer rounds than this are hidden and every count is redone
  const [floor, setFloor] = useState(FLOOR_DEFAULT);
  // canned view V1 opens with the clearing plan already settled (spec: decision + n on the first screen); Replay plays it
  const [instant, setInstant] = useState(false);
  const [scopeOpen, setScopeOpen] = useState(false);
  const lastOpp = useRef<Sel | null>(null);
  const active = hovered ?? selected;

  useEffect(() => {
    const ac = new AbortController();
    Promise.all([
      api.scopes(ac.signal),
      api.views(ac.signal).catch(() => null),
      api.health(ac.signal).catch(() => null),
      api.scoutScopes(ac.signal).catch(() => null),
    ])
      .then(([s, v, h, sc]) => {
        setScopes(s);
        setViews(v);
        setHealth(h);
        setScout(sc && sc.scopes.length ? sc : null);
        const d = s.default;
        if (!d) return;
        const hh = readHash();
        const inList = (w: Partial<Sel>, list: { ability: string; phase: Phase; map: string; side: Side }[]) =>
          list.some((x) => x.ability === w.ability && x.phase === w.phase && x.map === w.map && x.side === w.side);
        if (hh.view === "calibration") {
          setView("calibration");
          setCalAbility(hh.ability ?? v?.views.find((x) => x.id === "V2")?.ability ?? d.ability);
          setSel({ ability: d.ability, phase: d.phase, map: d.map, side: d.side, team: null });
          setLoading(false);
          return;
        }
        if (hh.view === "habits") {
          setView("habits");
          setSel({ ability: d.ability, phase: d.phase, map: d.map, side: d.side, team: null });
          setLoading(false);
          return;
        }
        if (hh.view === "scout" && sc?.default) {
          const want = { ability: hh.ability, phase: hh.phase, map: hh.map, side: hh.side };
          const sd = sc.default;
          setView("scout");
          setSel(inList(want, sc.scopes) ? ({ ...(want as Sel), team: null }) : { ability: sd.ability, phase: sd.phase, map: sd.map, side: sd.side, team: null });
          return;
        }
        const want: Sel = { ability: hh.ability ?? d.ability, phase: hh.phase ?? d.phase, map: hh.map ?? d.map, side: hh.side ?? d.side, team: hh.team ?? null };
        if (hh.ability && inList(want, s.scopes)) return setSel(want);
        const v1 = v?.views.find((x) => x.id === "V1");
        if (v1 && v1.phase && v1.map && v1.side && inList(v1, s.scopes)) {
          setInstant(true);
          return setSel({ ability: v1.ability, phase: v1.phase, map: v1.map, side: v1.side, team: v1.team ?? null });
        }
        setSel({ ability: d.ability, phase: d.phase, map: d.map, side: d.side, team: null });
      })
      .catch((e: unknown) => {
        if (e instanceof ApiError) setError({ status: e.status, detail: e.detail });
        else if (!(e instanceof DOMException)) setError({ status: 0, detail: String(e) });
        setLoading(false);
      });
    return () => ac.abort();
  }, []);

  useEffect(() => {
    if (!sel || view === "calibration" || view === "habits") return;
    const ac = new AbortController();
    setLoading(true);
    const req = view === "scout" ? api.scoutScope(sel, ac.signal) : api.scope(sel, ac.signal);
    Promise.all([req, api.map(sel.map, ac.signal)])
      .then(([c, b]) => {
        setCard(c);
        setBase(b);
        setError(null);
        setLoading(false);
        setSettled(false);
        setHovered(null);
        setSelected(null);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException) return;
        setError(e instanceof ApiError ? { status: e.status, detail: e.detail } : { status: 0, detail: String(e) });
        setLoading(false);
      });
    const p = new URLSearchParams({ ability: sel.ability, phase: sel.phase, map: sel.map, side: sel.side });
    if (view === "scout") p.set("view", "scout");
    else if (sel.team) p.set("team", sel.team);
    window.history.replaceState(null, "", `#${p.toString()}`);
    return () => ac.abort();
  }, [sel, view]);

  useEffect(() => {
    if (view !== "calibration" || !calAbility) return;
    window.history.replaceState(null, "", `#${new URLSearchParams({ view: "calibration", ability: calAbility }).toString()}`);
  }, [view, calAbility]);

  const list = useMemo(() => (view === "scout" && scout ? scout.scopes : scopes?.scopes ?? []), [view, scout, scopes]);

  const has = useCallback(
    (q: Partial<Sel>) => {
      if (!sel) return false;
      const w = { ...sel, ...q };
      return list.some((x) => x.ability === w.ability && x.phase === w.phase && x.map === w.map && x.side === w.side);
    },
    [list, sel],
  );

  // changing ability/phase/side keeps the map if a card exists there, else jumps to the scope with the most rounds
  const choose = (q: Partial<Sel>) => {
    if (!sel) return;
    const scopeChange = q.map !== undefined || q.ability !== undefined || q.phase !== undefined || q.side !== undefined;
    // a team-only pick re-colours the settled marks; only a new scope plays the clock (a2a r04: the first opponent pick
    // from the settled V1 replayed the whole reveal because the Chart effect depends on `reduced`)
    if (scopeChange) setInstant(false);
    const w: Sel = { ...sel, ...q, team: q.team !== undefined ? q.team : scopeChange ? null : sel.team };
    if (has(w)) return setSel(w);
    const n = (x: (typeof list)[number]) => ("heldout_units" in x ? x.heldout_units : x.n_rounds);
    const alt = list
      .filter((x) => x.ability === w.ability && x.phase === w.phase && (q.map ? x.map === w.map : x.side === w.side))
      .sort((a, b) => n(b) - n(a))[0];
    if (alt) setSel({ ...w, map: alt.map, side: alt.side, team: null });
  };

  const goView = (v: View, target?: Partial<Sel> & { ability?: string }) => {
    setInstant(false);
    setError(null);
    if (v === "calibration") {
      const want = target?.ability ?? card?.scope.ability ?? sel?.ability;
      // only thrown abilities have a throw model to calibrate
      setCalAbility(want && scopes?.abilities[want]?.kind !== "placed" ? want : views?.views.find((x) => x.id === "V2")?.ability ?? null);
      setView("calibration");
      return;
    }
    if (v === "habits") {
      if (view === "opponent" && sel) lastOpp.current = sel;
      setView("habits");
      return;
    }
    if (v === "scout") {
      if (!scout?.default) return;
      if (view === "opponent" && sel) lastOpp.current = sel;
      const d = scout.default;
      const want = target?.map ? { ...d, ...target } : sel && scout.scopes.some((x) => x.ability === sel.ability && x.phase === sel.phase && x.map === sel.map && x.side === sel.side) && view !== "opponent" ? sel : d;
      setView("scout");
      setSel({ ability: want.ability, phase: want.phase, map: want.map, side: want.side, team: null });
      return;
    }
    setView("opponent");
    const back = target?.map ? ({ ...(lastOpp.current ?? sel), ...target } as Sel) : lastOpp.current ?? sel;
    if (back) setSel({ ...back, team: target?.team ?? back.team ?? null });
  };

  const openCanned = (v: DemoView) => {
    if (v.kind === "calibration") return goView("calibration", { ability: v.ability });
    if (!v.phase || !v.map || !v.side) return;
    const t = { ability: v.ability, phase: v.phase, map: v.map, side: v.side, team: v.team ?? null };
    if (v.kind === "self-scout") goView("scout", t);
    else {
      setView("opponent");
      setInstant(false);
      setSel(t);
    }
  };

  const maps = useMemo(() => Array.from(new Set(list.map((s) => s.map))).sort(), [list]);
  // an opponent change re-colours the marks without replaying the clock (comparing teams stays fast)
  const revealKey = card ? `${card.mode ?? "league"}|${card.scope.ability}|${card.scope.phase}|${card.scope.map}|${card.scope.side}|${replay}` : "";
  const scopeKey = sel ? `${sel.ability}|${sel.phase}|${sel.map}|${sel.side}` : "";
  useEffect(() => {
    setFloor(FLOOR_DEFAULT); // a floor left over from another scope would silently change the canned views
  }, [scopeKey]);
  const shown = useMemo(() => (card ? applyFloor(card, floor) : null), [card, floor]);
  const stale = !!card && !!sel && (card.scope.map !== sel.map || card.scope.ability !== sel.ability || card.scope.phase !== sel.phase || card.scope.side !== sel.side || (view === "scout") !== (card.mode === "scout"));
  // fail closed: the scope comes from /api/health or, if that call failed, from /api/scopes; if neither says, the page
  // says it does not know instead of falling back to the GRID wording
  const dataScope = health?.scope ?? scopes?.scope ?? null;
  const demo = dataScope === "demo";
  const synthetic = dataScope === "synthetic";
  const scopeUnknown = !!scopes && dataScope === null;
  const selfTeam = health?.self_team ?? scopes?.self_team ?? "our team";
  // printed in the plate's scope line so a crop says where its numbers come from (synthetic has its own stamp)
  const plateProvenance = scopeUnknown ? "Data scope unknown" : demo ? "GRID data · demo scope" : dataScope === "full" ? "GRID data · full scope" : null;

  if (error && !card && view !== "calibration") return <ErrorState error={error} />;

  return (
    <div className="app" data-settled={settled ? "true" : "false"} data-view={view} data-scope={dataScope ?? "unknown"}>
      {scopeUnknown && (
        <div className="synth-banner scope-unknown" role="note" aria-label="Data scope unknown">
          <strong className="synth-banner-h">Data scope unknown</strong>
          <span className="synth-banner-t">
            The server did not say whether these numbers come from GRID or from the synthetic league. Reload; if this stays, check the terminal running the app.
          </span>
        </div>
      )}
      {synthetic && (
        <div className="synth-banner" role="note" aria-label="Synthetic data: not GRID">
          <strong className="synth-banner-h">Synthetic data — not GRID</strong>
          <span className="synth-banner-t">
            Every team, cast and number on this screen is invented (<code>tests/fixtures/synth.py</code>). {STATIC ? <a href={RESULTS_DEMO}>See the results on GRID data</a> : <>For the real data, run <code>make demo</code> on your GRID clone.</>}
          </span>
        </div>
      )}
      <header className="masthead">
        <div className="brand">
          {/* the mark (assets/icon.svg at 1/16): a red ring around the knot of casts it calls, strays left outside */}
          <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
            <circle cx="8" cy="24.62" r="1.2" fill="#8FA3B0" />
            <circle cx="11.62" cy="27" r="1.2" fill="#8FA3B0" />
            <circle cx="24.88" cy="22.62" r="1.2" fill="#8FA3B0" />
            <circle cx="16.38" cy="12.38" r="1.4" fill="var(--before)" />
            <circle cx="19.12" cy="11.62" r="1.4" fill="var(--before)" />
            <circle cx="20.88" cy="14.38" r="1.4" fill="var(--before)" />
            <circle cx="17.88" cy="14.12" r="1.4" fill="var(--before)" />
            <circle cx="15.38" cy="15.62" r="1.4" fill="var(--before)" />
            <circle cx="18.88" cy="16.88" r="1.4" fill="var(--before)" />
            <circle cx="14" cy="13" r="1.4" fill="var(--before)" />
            <circle cx="21.5" cy="11.88" r="1.4" fill="var(--before)" />
            <circle cx="17.75" cy="14.5" r="7.4" fill="none" stroke="var(--after)" strokeWidth="2.2" />
          </svg>
          <span className="wordmark">landfall</span>
          <span className="tagline">
            where the utility comes from<span className="tagline-more"> · spot picking tested on held-out series</span>
          </span>
        </div>
        <nav className="tabs" role="tablist" aria-label="View">
          <button type="button" role="tab" aria-selected={view === "opponent"} className="tab" onClick={() => goView("opponent")}>
            <span className="tab-long">Scout an opponent</span>
            <span className="tab-short">Opponent</span>
          </button>
          <button type="button" role="tab" aria-selected={view === "scout"} className="tab tab-c9" disabled={!scout} title={scout ? undefined : `No ${selfTeam} rounds in this store`} onClick={() => goView("scout")}>
            Self-scout <span className="tab-team">{selfTeam}</span>
          </button>
          <button type="button" role="tab" aria-selected={view === "habits"} className="tab" title="Pre-plant setup habits: one opponent's own spots vs the league's; the later-series check pools all teams" onClick={() => goView("habits")}>
            <span className="tab-long">Setup habits</span>
            <span className="tab-short">Habits</span>
          </button>
          <button type="button" role="tab" aria-selected={view === "calibration"} className="tab" onClick={() => goView("calibration")}>
            Calibration
          </button>
        </nav>
        <span className="names-note" title={`Team names are hidden unless LANDFALL_NAMES=real; ${selfTeam} is named because the self-scout tab is about it`}>
          {card?.names === "real" ? "team names shown" : "opponents anonymised"}
        </span>
      </header>

        <div className={`scopebar${demo || synthetic ? " is-demo" : ""}`}>
          {!health ? (
            <span className="scopebar-label" />
          ) : synthetic ? (
            <span className="scopebar-label">
              <strong>Synthetic scope</strong> · {health?.series_loaded ?? "?"} invented series · no GRID file read
            </span>
          ) : demo ? (
            <span className="scopebar-label">
              <strong>Demo scope</strong> · {health?.series_loaded ?? "?"} series picked by rule from your clone (docs/DEMO.md), not the full data
            </span>
          ) : (
            <span className="scopebar-label">
              <strong>Full scope</strong> · {health?.series_loaded != null ? nf.format(health.series_loaded) : "?"} series
              {STATIC && (
                <>
                  {" "}
                  · saved results, no GRID file here · <a href={INVENTED_DEMO}>invented-data version</a>
                </>
              )}
            </span>
          )}
          {views && views.views.length > 0 && (
            <span className="canned" role="group" aria-label="Canned views, picked by rule">
              <span className="canned-h" title={views.rule}>
                Canned views
              </span>
              <span className="canned-rule">picked by largest n, never by result</span>
              {views.views.map((v) => (
                <button key={v.id} type="button" className="canned-btn" title={cannedTitle(v, selfTeam)} onClick={() => openCanned(v)} aria-current={isCurrent(v, view, sel, calAbility) ? "true" : undefined}>
                  <span className="canned-id">{v.id}</span> {v.kind === "scout-opponent" ? "Opponent plan" : v.kind === "calibration" ? "Calibration" : "Self-scout"}
                </button>
              ))}
            </span>
          )}
        </div>

      {view === "calibration" ? (
        <>
          <CalibrationPage ability={calAbility} onAbility={setCalAbility} abilities={scopes?.abilities ?? {}} demo={demo} />
          <PageFooter synthetic={synthetic} unknown={scopeUnknown} />
        </>
      ) : view === "habits" ? (
        <>
          <HabitsPage reduced={reduced} stamp={synthetic ? "Synthetic data · not GRID" : null} provenance={plateProvenance} synthetic={synthetic} onOpponent={() => goView("opponent")} />
          <PageFooter synthetic={synthetic} unknown={scopeUnknown} />
        </>
      ) : !card ? (
        <main className="stage boot" aria-busy="true">
          <div className="skeleton" aria-label="Loading">
            <span>Loading the derived store…</span>
          </div>
        </main>
      ) : (
        <>
          {scopes && sel && (
            <div className={`scope-wrap${scopeOpen ? " is-open" : ""}`}>
            <button type="button" className="scope-toggle" aria-expanded={scopeOpen} aria-controls="scope-controls" onClick={() => setScopeOpen((o) => !o)}>
              <span className="scope-toggle-k">Scope</span>
              <span className="scope-toggle-v">
                {titleCase(sel.map)} · {scopes.abilities[sel.ability]?.label ?? sel.ability} · {view === "scout" ? (sel.side === "attacker" ? "us, attacking" : "us, defending") : SIDE_LABEL[sel.side].toLowerCase()} ·{" "}
                {sel.phase === "post" ? "after the plant" : "before the plant"}
                {view === "opponent" && card?.focus ? ` · ${card.focus.label}` : ""}
              </span>
              <span className="scope-toggle-cta">{scopeOpen ? "Done" : "Change"}</span>
            </button>
            <nav id="scope-controls" className="controls" aria-label="Scope">
              <ChipGroup
                label="Ability"
                value={sel.ability}
                options={Object.entries(scopes.abilities).map(([k, v]) => ({ value: k, label: v.label, hint: v.agent, enabled: list.some((s) => s.ability === k) }))}
                onChange={(v) => choose({ ability: v })}
              />
              <ChipGroup
                label="Phase"
                value={sel.phase}
                options={(Object.keys(scopes.phases) as Phase[]).map((k) => ({ value: k, label: k === "post" ? "After the plant" : "Before the plant", enabled: list.some((s) => s.ability === sel.ability && s.phase === k) }))}
                onChange={(v) => choose({ phase: v as Phase })}
              />
              <ChipGroup
                label="Side"
                value={sel.side}
                options={(Object.keys(scopes.sides) as Side[]).map((k) => ({ value: k, label: view === "scout" ? (k === "attacker" ? "Us, attacking" : "Us, defending") : SIDE_LABEL[k], enabled: list.some((s) => s.ability === sel.ability && s.phase === sel.phase && s.side === k) }))}
                onChange={(v) => choose({ side: v as Side })}
              />
              {view === "opponent" && card && card.mode !== "scout" && card.opponents.length > 0 && (
                <div className="chipgroup">
                  <label className="chipgroup-label" htmlFor="opp-pick">
                    Opponent
                  </label>
                  <select id="opp-pick" className={`pick${sel.team ? " is-set" : ""}`} value={sel.team ?? ""} onChange={(e) => choose({ team: e.target.value || null })}>
                    <option value="">League only</option>
                    {card.opponents.map((o) => (
                      <option key={o.key} value={o.key}>
                        {o.label} · {o.n_rounds} rds
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <ChipGroup
                label="Map"
                value={sel.map}
                options={maps.map((m) => ({ value: m, label: titleCase(m), enabled: has({ map: m }) }))}
                onChange={(v) => choose({ map: v })}
                note={view === "scout" ? `dashed: no ${selfTeam} plan here (fewer than 3 of our rounds, none of our throws from a known spot, or no league card)` : "dashed: no tested card for this choice"}
              />
            </nav>
            </div>
          )}

          {error && card && (
            <div className="banner" role="alert">
              Could not load that view (API {error.status}). {stale ? "The card below is the previous view." : ""}
            </div>
          )}

          <main className="stage">
            <section className="chart-pane" aria-busy={loading} data-stale={stale ? "true" : "false"}>
              {card && base ? (
                <>
                  <Chart
                    card={shown ?? card}
                    base={base}
                    revealKey={revealKey}
                    reduced={reduced || instant}
                    active={active}
                    selected={selected}
                    onHover={setHovered}
                    onSelect={(r) => setSelected((cur) => (cur === r ? null : r))}
                    stamp={synthetic ? "Synthetic data · not GRID" : null}
                    provenance={plateProvenance}
                    onSettled={() => setSettled(true)}
                  />
                  <button
                    type="button"
                    className="replay"
                    onClick={() => {
                      setInstant(false);
                      setReplay((r) => r + 1);
                    }}
                  >
                    <span aria-hidden="true">{instant ? "▶" : "↻"}</span> {instant ? "Watch" : "Replay"} every cast in order
                  </button>
                </>
              ) : (
                <div className="skeleton" aria-label="Loading chart">
                  <span>Loading the derived store…</span>
                </div>
              )}
              {loading && card && <div className="busy" aria-hidden="true" />}
            </section>

            {card && base && sel && (
              <Log
                card={shown ?? card}
                floorControl={
                  card.mode !== "scout" && card.casts.unit ? (
                    <EvidenceFloor
                      floor={floor}
                      onChange={(f) => {
                        setFloor(f);
                        setSelected(null);
                      }}
                      shown={shown ?? card}
                      full={card}
                    />
                  ) : null
                }
                base={base}
                reduced={reduced || instant}
                revealKey={revealKey}
                active={active}
                selected={selected}
                onHover={setHovered}
                onSelect={(r) => setSelected((cur) => (cur === r ? null : r))}
                choose={choose}
                scoutList={view === "scout" ? scout?.scopes ?? [] : null}
                scoutFloor={scout?.floor ?? 5}
                abilities={scopes?.abilities ?? {}}
                onCalibration={() => goView("calibration", { ability: card.scope.ability })}
              />
            )}
          </main>

          {card && <Footer card={card} synthetic={synthetic} unknown={scopeUnknown} onCalibration={() => goView("calibration", { ability: card.scope.ability })} />}
        </>
      )}
    </div>
  );
}

function cannedTitle(v: DemoView, selfTeam: string): string {
  if (v.kind === "calibration") return "The throw model's held-out error and the error-ellipse coverage for the most-used thrown ability";
  const where = `${titleCase(v.map ?? "")}, ${v.phase === "post" ? "after the plant" : "before the plant"}, ${v.side === "attacker" ? "attackers" : "defenders"}`;
  return v.kind === "self-scout" ? `${selfTeam}'s scope with the most of its own rounds: ${where} (${v.n_rounds} rounds, ${v.n_series} series)` : `${v.label}: the opponent and placeable scope with the most rounds: ${where} (${v.n_rounds} rounds, ${v.n_series} series)`;
}

function isCurrent(v: DemoView, view: View, sel: Sel | null, calAbility: string | null): boolean {
  if (v.kind === "calibration") return view === "calibration" && calAbility === v.ability;
  if (!sel) return false;
  const same = sel.ability === v.ability && sel.phase === v.phase && sel.map === v.map && sel.side === v.side;
  return v.kind === "self-scout" ? view === "scout" && same : view === "opponent" && same && sel.team === (v.team ?? null);
}

function Log(props: {
  card: Card;
  floorControl: ReactNode;
  base: MapBase;
  reduced: boolean;
  revealKey: string;
  active: number | null;
  selected: number | null;
  onHover: (r: number | null) => void;
  onSelect: (r: number) => void;
  choose: (q: Partial<Sel>) => void;
  scoutList: ScoutScope[] | null;
  scoutFloor: number;
  abilities: Record<string, { label: string; agent: string }>;
  onCalibration: () => void;
}) {
  const { card, floorControl, base, reduced, revealKey, active, selected, onHover, onSelect, choose, scoutList, scoutFloor, abilities } = props;
  const sc = card.mode === "scout" ? card.scout ?? null : null;
  const h = sc ? scoutHeadline(card) : headline(card);
  const train = card.plan.m_rounds / card.plan.n_rounds;
  const s = card.scope;
  // real values fade in once the plant clock has run; nothing counts through values it is not
  const delay = reduced ? 0 : CLOCK_MS * 0.6;

  return (
    <aside className="log" aria-label={sc ? "What we give away" : "Clearing plan and evidence"}>
      <div className="plan-block fade-in keep-call" key={revealKey} style={{ animationDelay: `${delay}ms` }}>
        <div className="plan-tools">
          <button type="button" className="print-btn" onClick={() => window.print()} title="Print this card for the players: tabs, controls and the evidence-floor slider are left off the page">
            <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true">
              <path d="M4.5 6V1.75h7V6M4.5 12H2.75a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h10.5a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H11.5M4.5 9.25h7v5h-7z" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
            </svg>
            Print card
          </button>
        </div>
        <p className="eyebrow">
          {sc && <span className="eyebrow-team">Self-scout · {sc.team} · </span>}
          {titleCase(s.map)} · {act(card).past} by {sc ? (s.side === "attacker" ? "us, attacking" : "us, defending") : s.side === "attacker" ? "attackers" : "defenders"} · {s.ability_label} ({s.agent}) ·{" "}
          {s.phase_label}
        </p>
        <h1 className="headline">
          {card.floorView && card.spots.length === 0 ? (
            `No spot was used in ${card.floorView.floor} rounds`
          ) : h.k != null ? (
            <>
              {h.lead} <span className="headline-these">these</span> <span className="k">{h.k}</span> {h.tail}
            </>
          ) : (
            h.lead
          )}
        </h1>
        {sc ? (
          <>
            <ScoutHeldout sc={sc} />
            <p className="verdict-short">{scoutOverlap(card, sc)}</p>
            <p className="decision">{scoutSentence(card)}</p>
          </>
        ) : (
          <>
            {!card.floorView && <p className="verdict-short">{verdictShort(card)}</p>}
            {card.floorView ? (
              <section className="heldout heldout-off" aria-label="Held-out check, withheld">
                {/* the withdrawal is an event, not a silent swap (a2a r04): the full-rule figure stays, struck through, under a stamp */}
                <div className="heldout-big withheld" key={card.floorView.floor}>
                  <span className="sounding-big" aria-hidden="true">
                    {pct(card.heldout.hit, 1)}
                  </span>
                  <span className="withheld-stamp">Withheld · floor {card.floorView.floor}</span>
                </div>
                <p className="small">
                  The held-out check ({nf.format(card.heldout.n_rounds)} held-out rounds) scored the whole plan, every spot, with spots re-picked on the other 4 folds. It does not describe this
                  shorter list, so it is struck through and withheld. Put the floor back to {FLOOR_DEFAULT} (the whole plan) to restore it.
                </p>
              </section>
            ) : (
            <section className="heldout" aria-label="Held-out check" title={heldoutSentence(card)}>
              <div className="heldout-big">
                <span className="sounding-big">{pct(card.heldout.hit, 1)}</span>
                <span className="heldout-cap">of held-out rounds had {act(card).a} from spots picked without their series</span>
              </div>
              <CoverBars train={train} held={card.heldout.hit} lo={card.heldout.lo} hi={card.heldout.hi} />
              <p className="small">
                {heldoutInterval(card.heldout)} · {nf.format(card.heldout.n_rounds)} rounds · {nf.format(card.heldout.n_series)} series in 5 random folds, each fold scored on spots
                picked by the same rule from the other 4 (a fold with too few casts left for any spot scores its rounds as misses). {elsewhereSentence(card)}
              </p>
            </section>
            )}
            {card.spots.length > 0 || !card.floorView ? (
              <p className="decision">{decisionSentence(card)}</p>
            ) : (
              <p className="decision">No spot of the plan was used in {card.floorView.floor} or more rounds. Lower the floor to see them.</p>
            )}
            {blurNote(card) && <p className="small blur-note">{blurNote(card)}</p>}
          </>
        )}
      </div>

      {floorControl}
      {!sc && card.opponents.length > 0 && (
        <section className="opponents" aria-label="Opponent">
          <h2 className="section-h">{card.focus ? `${card.focus.label} against these spots` : "Check an opponent against these spots"}</h2>
          {card.focus ? (
            <p className="focus-line">{opponentSentence(card.focus)}</p>
          ) : (
            <p className="small muted">Pick an opponent in the scope controls to count its rounds from these spots. The spots stay the league&rsquo;s.</p>
          )}
          {!card.floorView && verdictSentence(card) && <p className="small verdict">{verdictSentence(card)}</p>}
        </section>
      )}
      <section className="ledger" aria-label="Spots">
        <h2 className="section-h">{sc ? "Our spots" : "The log"}</h2>
        {card.floorView && card.spots.length === 0 && <p className="small muted">No setup reaches n ≥ {card.floorView.floor} rounds. Lower the floor with the slider above.</p>}
        <ol className="ledger-rows">
          {card.spots.map((sp, i) => {
            const near = nearestArea(sp.x, sp.y, base.plant_areas);
            return (
              <li key={sp.rank} className={`ledger-row${active === sp.rank ? " is-active" : ""}${selected === sp.rank ? " is-pinned" : ""}`} onPointerEnter={() => onHover(sp.rank)} onPointerLeave={() => onHover(null)}>
                <button type="button" className="ledger-btn" aria-pressed={selected === sp.rank} aria-label={`Spot ${sp.rank + 1}`} onClick={() => onSelect(sp.rank)}>
                  <span className="pin" aria-hidden="true">
                    {sp.rank + 1}
                  </span>
                </button>
                <div className="ledger-body">
                  <div className="ledger-top">
                    <span className="ledger-kind">
                      {sp.lineup ? (card.scope.kind === "placed" ? "Same spot, same aim" : "Lineup") : "Origin spot"}
                      {near && <span className="ledger-near"> · {near.m.toFixed(0)} m from plant area {near.id}</span>}
                    </span>
                    <span className="ledger-n">
                      <em>{`${nf.format(sp.n_rounds)} of ${nf.format(card.plan.n_rounds)}`}</em> rds
                    </span>
                  </div>
                  {sc && (
                    <div className={`ledger-tag ${sp.league_rank != null ? "is-league" : "is-ours"}`}>
                      {sp.league_rank != null ? `Also league spot ${sp.league_rank + 1}` : "Not in the league plan"}
                    </div>
                  )}
                  <div className="ledger-meta">
                    {sp.t_q1 != null && sp.t_q3 != null && (
                      <span>
                        half: {halfRange(sp.t_q1, sp.t_q3)} s {card.scope.phase === "post" ? "after plant" : "after start"}
                      </span>
                    )}
                    {sp.aim_spread_deg != null && <span>aim {sp.aim_spread_deg < 0.5 ? "<1°" : `±${sp.aim_spread_deg.toFixed(0)}°`}</span>}
                    {card.focus && (
                      <span>
                        {card.focus.label.replace(/^Opponent /, "Opp. ")}: {card.focus.per_spot[i]} of {card.focus.n_rounds} rds
                      </span>
                    )}
                    <span>{plural(sp.n_series, "series", "series")}</span>
                    {sp.dt_dmg_med != null && sp.n_dmg >= 5 && (
                      <span>
                        damage {secs(sp.dt_dmg_med)} later (n {sp.n_dmg})
                      </span>
                    )}
                    {i > 0 && <span>+{sp.adds_rounds} new rds</span>}
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      </section>

      {sc && scoutList && scoutList.length > 1 && (
        <section className="readable" aria-label="Where else we are readable">
          <h2 className="section-h">Where else we repeat</h2>
          <p className="small muted">Share of our rounds from our own spots, on the series used to pick them. Open a row for its held-out check.</p>
          <ol className="readable-rows">
            {scoutList.map((x) => {
              const cur = x.ability === s.ability && x.phase === s.phase && x.map === s.map && x.side === s.side;
              const few = x.n_rounds < scoutFloor;
              const thin = x.n_series < 5;
              return (
                <li key={`${x.ability}|${x.phase}|${x.map}|${x.side}`}>
                  <button type="button" className="readable-btn" aria-current={cur ? "true" : undefined} onClick={() => choose({ ability: x.ability, phase: x.phase, map: x.map, side: x.side })}>
                    <span className="readable-what">
                      {abilities[x.ability]?.label ?? x.ability} · {titleCase(x.map)} · {x.side === "attacker" ? "attacking" : "defending"} · {x.phase === "post" ? "after plant" : "before plant"}
                    </span>
                    <span className="readable-n mono">
                      {few ? (
                        <span className="muted">{x.n_rounds} rds: too few</span>
                      ) : (
                        <>
                          <em>{x.m_rounds}</em> of {x.n_rounds} rds · {plural(x.n_series, "series", "series")}
                        </>
                      )}
                    </span>
                    {!few && (
                      <span className={`readable-bar${thin ? " is-thin" : ""}`} aria-hidden="true" title={thin ? "Under 5 series: no held-out interval" : undefined}>
                        <span style={{ width: `${(x.m_rounds / x.n_rounds) * 100}%` }} />
                      </span>
                    )}
                  </button>
                </li>
              );
            })}
          </ol>
          <p className="small muted">Most of our rounds first. A share is never given under {scoutFloor} rounds; a grey bar means under 5 series, too few for a held-out interval.</p>
        </section>
      )}
    </aside>
  );
}

function ScoutHeldout({ sc }: { sc: NonNullable<Card["scout"]> }) {
  const h = sc.heldout;
  if (!h.team || !h.league || !h.diff || h.n_rounds === 0) {
    return (
      <section className="heldout scout-held" aria-label="Held-out check">
        <p className="small">Too few of our series in this scope to hold one out and still build a plan ({h.series_skipped} skipped).</p>
      </section>
    );
  }
  const ci = h.diff.lo != null && h.diff.hi != null;
  const reading = scoutReading(h);
  const skipped = h.series_skipped > 0 ? ` ${plural(h.series_skipped, "series", "series")} skipped: too little left to train on without it.` : "";
  return (
    <section className="heldout scout-held" aria-label="Do our own past spots give us away on a held-out series?">
      <p className={`duel-read is-${reading.tone}`}>{reading.text}</p>
      <div className="duel" role="img" aria-label={`Held out: our own spots from other series caught ${h.m_team} of ${h.n_rounds} rounds; other teams' spots caught ${h.m_league}`}>
        <DuelRow label="Our own spots" m={h.m_team} n={h.n_rounds} rate={h.team.rate} lo={h.team.lo} hi={h.team.hi} tone="after" />
        <DuelRow label="League's spots" m={h.m_league} n={h.n_rounds} rate={h.league.rate} lo={h.league.lo} hi={h.league.hi} tone="before" />
      </div>
      <p className="small">
        Held out: {h.series_skipped > 0 ? `${h.n_series} of our ${plural(h.n_series + h.series_skipped, "series", "series")}` : `each of our ${plural(h.n_series, "series", "series")}`} in turn, scored with spots picked without it: ours from our other series, the league's from every other team, same number of spots per fold
        {!ci
          ? " · under 5 series, so no interval"
          : Math.round(h.diff.lo! * 1000) === Math.round(h.diff.hi! * 1000)
            ? ` · difference ${pp(h.diff.point)} in every series, so the bootstrap has no spread to show`
            : ` · difference ${pp(h.diff.point)} [${pp(h.diff.lo!)}, ${pp(h.diff.hi!)}], 95% series bootstrap`}
        .
        {h.only_team + h.only_league > 0 ? ` Rounds only one plan caught: ours ${h.only_team}, theirs ${h.only_league}.` : ""}
        {skipped}
      </p>
    </section>
  );
}

function DuelRow({ label, m, n, rate, lo, hi, tone }: { label: string; m: number; n: number; rate: number; lo: number | null; hi: number | null; tone: "after" | "before" }) {
  return (
    <div className="bar-row">
      <span className="bar-label">{label}</span>
      <div className="bar-track">
        {lo != null && hi != null && <div className="bar-ci" style={{ left: `${lo * 100}%`, width: `${(hi - lo) * 100}%` }} />}
        <div className={`bar-fill ${tone === "after" ? "held" : "train"}`} style={{ transform: `scaleX(${rate})` }} />
      </div>
      <span className="bar-val mono">
        {m}/{n}
      </span>
    </div>
  );
}

function CoverBars({ train, held, lo, hi }: { train: number; held: number; lo: number | null; hi: number | null }) {
  const ci = hasInterval(lo, hi);
  return (
    <div className="bars" role="img" aria-label={`Cover of the rounds the plan was built from ${pct(train, 1)}; held out ${pct(held, 1)} (${ci ? `95% interval ${interval(lo, hi)}` : "no interval"})`}>
      <div className="bar-row">
        <span className="bar-label">Series used to pick</span>
        <div className="bar-track">
          <div className="bar-fill train" style={{ transform: `scaleX(${train})` }} />
        </div>
        <span className="bar-val mono">{pct(train, 1)}</span>
      </div>
      <div className="bar-row">
        <span className="bar-label">Series held out</span>
        <div className="bar-track">
          {ci && <div className="bar-ci" style={{ left: `${lo! * 100}%`, width: `${(hi! - lo!) * 100}%` }} />}
          <div className="bar-fill held" style={{ transform: `scaleX(${held})` }} />
        </div>
        <span className="bar-val mono">{pct(held, 1)}</span>
      </div>
    </div>
  );
}

function EvidenceFloor({ floor, onChange, shown, full }: { floor: number; onChange: (f: number) => void; shown: Card; full: Card }) {
  return (
    <section className="floor" aria-label="Evidence floor">
      <div className="floor-row">
        <label htmlFor="floor-range" className="floor-label">
          Evidence floor
        </label>
        <input
          id="floor-range"
          className="floor-range"
          type="range"
          min={FLOOR_MIN}
          max={FLOOR_MAX}
          step={1}
          value={floor}
          aria-valuetext={`at least ${floor} rounds`}
          aria-describedby="floor-note"
          onChange={(e) => onChange(Number(e.target.value))}
        />
        <output htmlFor="floor-range" className="floor-out">
          <em>{floor}</em> rounds
        </output>
        {floor !== FLOOR_DEFAULT && (
          <button type="button" className="floor-reset" onClick={() => onChange(FLOOR_DEFAULT)}>
            Back to {FLOOR_DEFAULT}
          </button>
        )}
      </div>
      <p id="floor-note" className="small floor-note">
        A spot needs at least this many rounds to be shown or counted. {floorSentence(shown, floor, full)}
      </p>
    </section>
  );
}

function Footer({ card, synthetic, unknown, onCalibration }: { card: Card; synthetic: boolean; unknown: boolean; onCalibration: () => void }) {
  const cal = card.calibration.abilities[card.scope.ability];
  return (
    <footer className="footer">
      <details>
        <summary>
          <strong>Landing layer: off.</strong> Spots are where the player stood ({synthetic ? "the synthetic feed records that, as GRID does" : "GRID records that"}), not {card.scope.kind === "placed" ? "where the device sits" : "where the throw landed"}. <span className="how">How this is computed</span>
        </summary>
        <p>
          {synthetic ? "The synthetic feed, like GRID, gives" : "GRID gives"} the cast point but not the landing.{" "}
          {card.calibration.verdict === "FAIL"
            ? `The pre-registered throw model failed its gate on held-out series${
                cal && cal.medrange_median_m != null
                  ? ` (median error ${cal.model_median_m.toFixed(2)} m; constant-range baseline ${cal.medrange_median_m.toFixed(2)} m; ${nf.format(cal.n)} casts)`
                  : ""
              }, so this card shows only measured origins.`
            : "The landing layer is off in this build, so this card shows only measured origins."} Spots: discs of {card.plan.radius_m} m found in every team's casts; the plan is a greedy round cover (stop at{" "}
          {pct(card.plan.cover_target, 0)} or 3 spots). {card.mode === "scout"
            ? `Held-out: each of our series is left out in turn; spots are found again without it, and our plan and the league's (every other team) are scored on it.`
            : "Held-out: series split at random into 5 folds; each fold scored by a plan built on the other 4."} &ldquo;Covers&rdquo; means &ldquo;was the origin in&rdquo;; no causal
          claim.{" "}
          <button type="button" className="linkish" onClick={onCalibration}>
            See the calibration page
          </button>
        </p>
      </details>
      <p className="excerpt">
        {unknown
          ? "Data scope unknown: this page cannot say whether these numbers are GRID-derived or synthetic."
          : synthetic
            ? "Synthetic data invented by tests/fixtures/synth.py: no GRID file was read, and no number here is a real result."
            : GRID_LINE}
      </p>
    </footer>
  );
}

const GRID_LINE =
  "Results derived from GRID esports data, provided for this hackathon; opponents anonymised. Not made or endorsed by GRID, Cloud9 or JetBrains.";

function PageFooter({ synthetic, unknown }: { synthetic: boolean; unknown: boolean }) {
  return (
    <footer className="footer footer-page">
      <p className="excerpt">
        {unknown
          ? "Data scope unknown: this page cannot say whether these numbers are GRID-derived or synthetic."
          : synthetic
            ? "Synthetic data invented by tests/fixtures/synth.py: no GRID file was read, and no number here is a real result."
            : GRID_LINE}
      </p>
    </footer>
  );
}

function ErrorState({ error }: { error: { status: number; detail: unknown } }) {
  const d = (error.detail && typeof error.detail === "object" ? error.detail : null) as { error?: string; missing?: string; fix?: string } | null;
  const text = typeof error.detail === "string" ? error.detail : null;
  // only the API's own store_missing answer means "build the store"; any other failure says so, instead of sending a
  // judge to rebuild data that is not the problem
  if (d?.error === "store_missing") {
    return (
      <div className="app error-state">
        <div className="error-card">
          <p className="eyebrow">landfall</p>
          <h1 className="headline">The derived store is not built yet</h1>
          {d.missing && <p className="mono error-missing">missing: {d.missing}</p>}
          <p>Set STL_DATA_DIR to your clone of the GRID starter, then build a small store and serve this app in one step (timings in docs/DEMO.md):</p>
          <pre className="mono">make demo</pre>
          <p className="small muted">Stop this server first (Ctrl-C in its terminal): make demo starts its own on the same port.</p>
          <p className="small muted">
            No GRID clone? <code>make demo-synthetic</code> runs the same app on an invented league. The full store: <code>make store &amp;&amp; make setups &amp;&amp; make app</code>.
          </p>
        </div>
      </div>
    );
  }
  return (
    <div className="app error-state">
      <div className="error-card">
        <p className="eyebrow">landfall</p>
        <h1 className="headline">The local API returned an error</h1>
        <p>
          {text ? `${text}. ` : ""}For a status 500, the terminal running the app (<code>make app-full</code>, <code>make app</code>, <code>make demo</code> or <code>make demo-synthetic</code>) shows the traceback.
        </p>
        <p>
          <button type="button" className="print-btn" onClick={() => window.location.reload()}>
            Reload
          </button>
        </p>
        <p className="small muted">API status {error.status}</p>
      </div>
    </div>
  );
}
