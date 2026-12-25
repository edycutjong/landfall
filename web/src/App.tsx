import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api, type Card, type MapBase, type Phase, type ScopesResponse, type Side } from "./api";
import { CLOCK_MS, Chart } from "./Chart";
import {
  decisionSentence,
  elsewhereSentence,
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

function readHash(): Partial<Sel> {
  const p = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const out: Partial<Sel> = {};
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
  const [sel, setSel] = useState<Sel | null>(null);
  const [card, setCard] = useState<Card | null>(null);
  const [base, setBase] = useState<MapBase | null>(null);
  const [error, setError] = useState<{ status: number; detail: unknown } | null>(null);
  const [loading, setLoading] = useState(true);
  const [hovered, setHovered] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [replay, setReplay] = useState(0);
  const [settled, setSettled] = useState(false);
  const active = hovered ?? selected;

  useEffect(() => {
    const ac = new AbortController();
    api
      .scopes(ac.signal)
      .then((s) => {
        setScopes(s);
        const d = s.default;
        if (!d) return;
        const h = readHash();
        const want: Sel = { ability: h.ability ?? d.ability, phase: h.phase ?? d.phase, map: h.map ?? d.map, side: h.side ?? d.side, team: h.team ?? null };
        const ok = s.scopes.some((x) => x.ability === want.ability && x.phase === want.phase && x.map === want.map && x.side === want.side);
        setSel(ok ? want : { ability: d.ability, phase: d.phase, map: d.map, side: d.side, team: null });
      })
      .catch((e: unknown) => {
        if (e instanceof ApiError) setError({ status: e.status, detail: e.detail });
        else if (!(e instanceof DOMException)) setError({ status: 0, detail: String(e) });
        setLoading(false);
      });
    return () => ac.abort();
  }, []);

  useEffect(() => {
    if (!sel) return;
    const ac = new AbortController();
    setLoading(true);
    Promise.all([api.scope(sel, ac.signal), api.map(sel.map, ac.signal)])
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
    if (sel.team) p.set("team", sel.team);
    window.history.replaceState(null, "", `#${p.toString()}`);
    return () => ac.abort();
  }, [sel]);

  const has = useCallback(
    (q: Partial<Sel>) => {
      if (!scopes || !sel) return false;
      const w = { ...sel, ...q };
      return scopes.scopes.some((x) => x.ability === w.ability && x.phase === w.phase && x.map === w.map && x.side === w.side);
    },
    [scopes, sel],
  );

  // changing ability/phase/side keeps the map if a card exists there, else jumps to the scope with the most held-out rounds
  const choose = (q: Partial<Sel>) => {
    if (!scopes || !sel) return;
    const scopeChange = q.map !== undefined || q.ability !== undefined || q.phase !== undefined || q.side !== undefined;
    const w: Sel = { ...sel, ...q, team: q.team !== undefined ? q.team : scopeChange ? null : sel.team };
    if (has(w)) return setSel(w);
    const alt = scopes.scopes
      .filter((x) => x.ability === w.ability && x.phase === w.phase && (q.map ? x.map === w.map : x.side === w.side))
      .sort((a, b) => b.heldout_units - a.heldout_units)[0];
    if (alt) setSel({ ...w, map: alt.map, side: alt.side, team: null });
  };

  const maps = useMemo(() => (scopes ? Array.from(new Set(scopes.scopes.map((s) => s.map))).sort() : []), [scopes]);
  // an opponent change re-colours the marks without replaying the clock (comparing teams stays fast)
  const revealKey = card ? `${card.scope.ability}|${card.scope.phase}|${card.scope.map}|${card.scope.side}|${replay}` : "";
  const stale = !!card && !!sel && (card.scope.map !== sel.map || card.scope.ability !== sel.ability || card.scope.phase !== sel.phase || card.scope.side !== sel.side);

  if (error && !card) return <ErrorState error={error} />;

  return (
    <div className="app" data-settled={settled ? "true" : "false"}>
      <header className="masthead">
        <div className="brand">
          <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
            <circle cx="16" cy="16" r="11" fill="none" stroke="var(--after)" strokeWidth="3" />
            <circle cx="16" cy="16" r="4.5" fill="var(--before)" />
          </svg>
          <span className="wordmark">landfall</span>
          <span className="tagline">where the utility is thrown from · checked on series it never saw</span>
        </div>
        <span className="names-note" title="Team names are hidden unless LANDFALL_NAMES=real">
          {card?.names === "real" ? "team names shown" : "teams anonymised"}
        </span>
      </header>

      {scopes && sel && (
        <nav className="controls" aria-label="Scope">
          <ChipGroup
            label="Ability"
            value={sel.ability}
            options={Object.entries(scopes.abilities).map(([k, v]) => ({ value: k, label: v.label, hint: v.agent, enabled: scopes.scopes.some((s) => s.ability === k) }))}
            onChange={(v) => choose({ ability: v })}
          />
          <ChipGroup
            label="Phase"
            value={sel.phase}
            options={(Object.keys(scopes.phases) as Phase[]).map((k) => ({ value: k, label: k === "post" ? "After the plant" : "Before the plant", enabled: true }))}
            onChange={(v) => choose({ phase: v as Phase })}
          />
          <ChipGroup
            label="Thrown by"
            value={sel.side}
            options={(Object.keys(scopes.sides) as Side[]).map((k) => ({ value: k, label: SIDE_LABEL[k], enabled: true }))}
            onChange={(v) => choose({ side: v as Side })}
          />
          <ChipGroup
            label="Map"
            value={sel.map}
            options={maps.map((m) => ({ value: m, label: titleCase(m), enabled: has({ map: m }) }))}
            onChange={(v) => choose({ map: v })}
            note="dashed: under 30 held-out rounds for this choice, so no card"
          />
        </nav>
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
                card={card}
                base={base}
                revealKey={revealKey}
                reduced={reduced}
                active={active}
                selected={selected}
                onHover={setHovered}
                onSelect={(r) => setSelected((cur) => (cur === r ? null : r))}
                onSettled={() => setSettled(true)}
              />
              <button type="button" className="replay" onClick={() => setReplay((r) => r + 1)}>
                <span aria-hidden="true">↻</span> Replay the {card.scope.phase === "post" ? "plant" : "round"} clock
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
          <Log card={card} base={base} reduced={reduced} revealKey={revealKey} active={active} selected={selected} onHover={setHovered} onSelect={(r) => setSelected((cur) => (cur === r ? null : r))} sel={sel} choose={choose} />
        )}
      </main>

      {card && <Footer card={card} />}
    </div>
  );
}

function ChipGroup(props: {
  label: string;
  value: string;
  options: { value: string; label: string; hint?: string; enabled: boolean }[];
  onChange: (v: string) => void;
  note?: string;
}) {
  const { label, value, options, onChange, note } = props;
  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const group = e.currentTarget;
    const en = options.filter((o) => o.enabled);
    const i = en.findIndex((o) => o.value === value);
    const n = en[(i + (e.key === "ArrowRight" ? 1 : en.length - 1)) % en.length];
    e.preventDefault();
    if (!n) return;
    onChange(n.value);
    requestAnimationFrame(() => (group.querySelector(`[data-v="${n.value}"]`) as HTMLElement | null)?.focus());
  };
  const hasDisabled = options.some((o) => !o.enabled);
  const rowRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = rowRef.current;
    const btn = row?.querySelector<HTMLElement>('[aria-checked="true"]');
    if (row && btn && row.scrollWidth > row.clientWidth) row.scrollLeft = btn.offsetLeft - row.offsetLeft - row.clientWidth / 2 + btn.offsetWidth / 2;
  }, [value]);
  return (
    <div className="chipgroup" role="radiogroup" aria-label={label} onKeyDown={onKey}>
      <span className="chipgroup-label">{label}</span>
      <div className="chips" ref={rowRef}>
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            data-v={o.value}
            aria-checked={o.value === value}
            tabIndex={o.value === value ? 0 : -1}
            className="chip"
            disabled={!o.enabled}
            onClick={() => onChange(o.value)}
          >
            {o.label}
            {o.hint && <span className="chip-hint">{o.hint}</span>}
          </button>
        ))}
      </div>
      {note && hasDisabled && <span className="chip-note">{note}</span>}
    </div>
  );
}

function Log(props: {
  card: Card;
  base: MapBase;
  reduced: boolean;
  revealKey: string;
  active: number | null;
  selected: number | null;
  onHover: (r: number | null) => void;
  onSelect: (r: number) => void;
  sel: Sel;
  choose: (q: Partial<Sel>) => void;
}) {
  const { card, base, reduced, revealKey, active, selected, onHover, onSelect, sel, choose } = props;
  const h = headline(card);
  const train = card.plan.m_rounds / card.plan.n_rounds;
  const s = card.scope;
  // real values fade in once the plant clock has run; nothing counts through values it is not
  const delay = reduced ? 0 : CLOCK_MS * 0.6;

  return (
    <aside className="log" aria-label="Clearing plan and evidence">
      <div className="plan-block fade-in" key={revealKey} style={{ animationDelay: `${delay}ms` }}>
        <p className="eyebrow">
          {titleCase(s.map)} · thrown by {s.side === "attacker" ? "attackers" : "defenders"} · {s.ability_label} ({s.agent}) · {s.phase_label}
        </p>
        <h1 className="headline">
          {h.k != null ? (
            <>
              {h.lead} <span className="headline-these">these</span> <span className="k">{h.k}</span> {h.tail}
            </>
          ) : (
            h.lead
          )}
        </h1>
        <p className="verdict-short">{verdictShort(card)}</p>
        <p className="decision">{decisionSentence(card)}</p>

        <section className="heldout" aria-label="Held-out check" title={heldoutSentence(card)}>
          <div className="heldout-big">
            <span className="sounding-big">{pct(card.heldout.hit, 1)}</span>
            <span className="heldout-cap">of held-out rounds had a throw from these spots</span>
          </div>
          <CoverBars train={train} held={card.heldout.hit} lo={card.heldout.lo} hi={card.heldout.hi} />
          <p className="small">
            95% interval {interval(card.heldout.lo, card.heldout.hi)} · {nf.format(card.heldout.n_rounds)} rounds · {nf.format(card.heldout.n_series)} series, each scored on spots picked
            without it. {elsewhereSentence(card)}
          </p>
        </section>
      </div>

      {card.opponents.length > 0 && (
        <section className="opponents" aria-label="Opponent">
          <h2 className="section-h">Check an opponent against these spots</h2>
          <div className="chips chips-wrap" role="radiogroup" aria-label="Opponent">
            <button type="button" role="radio" aria-checked={!sel.team} className="chip" onClick={() => choose({ team: null })}>
              League
            </button>
            {card.opponents.map((o) => (
              <button key={o.key} type="button" role="radio" aria-checked={sel.team === o.key} className="chip" onClick={() => choose({ team: o.key })}>
                {o.label}
                <span className="chip-hint">{o.n_rounds} rds</span>
              </button>
            ))}
          </div>
          {card.focus ? <p className="focus-line">{opponentSentence(card.focus)}</p> : <p className="small muted">Counts that team's rounds from these league spots. The spots stay the league's.</p>}
          <p className="small verdict">{verdictSentence(card)}</p>
        </section>
      )}
      <section className="ledger" aria-label="Spots">
        <h2 className="section-h">The log</h2>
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
                      {sp.lineup ? "Lineup" : "Origin spot"}
                      {near && <span className="ledger-near"> · {near.m.toFixed(0)} m from plant area {near.id}</span>}
                    </span>
                    <span className="ledger-n">
                      <em>{card.focus ? `${card.focus.per_spot[i]} of ${card.focus.n_rounds}` : nf.format(sp.n_rounds)}</em> rds
                    </span>
                  </div>
                  <div className="ledger-meta mono">
                    {sp.t_q1 != null && sp.t_q3 != null && (
                      <span>
                        half: {sp.t_q1.toFixed(0)}–{sp.t_q3.toFixed(0)} s {card.scope.phase === "post" ? "after plant" : "after start"}
                      </span>
                    )}
                    {sp.aim_spread_deg != null && <span>aim ±{sp.aim_spread_deg.toFixed(0)}°</span>}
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

    </aside>
  );
}

function CoverBars({ train, held, lo, hi }: { train: number; held: number; lo: number; hi: number }) {
  return (
    <div className="bars" role="img" aria-label={`Cover of the rounds the plan was built from ${pct(train, 0)}; held out ${pct(held, 1)} (${interval(lo, hi)})`}>
      <div className="bar-row">
        <span className="bar-label">Series used to pick</span>
        <div className="bar-track">
          <div className="bar-fill train" style={{ width: `${train * 100}%` }} />
        </div>
        <span className="bar-val mono">{pct(train, 0)}</span>
      </div>
      <div className="bar-row">
        <span className="bar-label">Series held out</span>
        <div className="bar-track">
          <div className="bar-ci" style={{ left: `${lo * 100}%`, width: `${(hi - lo) * 100}%` }} />
          <div className="bar-fill held" style={{ width: `${held * 100}%` }} />
        </div>
        <span className="bar-val mono">{pct(held, 0)}</span>
      </div>
    </div>
  );
}

function Footer({ card }: { card: Card }) {
  const cal = card.calibration.abilities[card.scope.ability];
  return (
    <footer className="footer">
      <details>
        <summary>
          <strong>Landing layer: off.</strong> Spots are where the thrower stood (GRID records that), not where the throw landed. <span className="how">How this is computed</span>
        </summary>
        <p>
          GRID gives the cast point but not the landing. The pre-registered throw model did not beat a constant-range baseline on held-out series
          {cal && cal.medrange_median_m != null ? ` (${cal.model_median_m.toFixed(2)} m vs ${cal.medrange_median_m.toFixed(2)} m median error, ${nf.format(cal.n)} casts)` : ""}, so
          this card shows only measured origins. Spots: discs of {card.plan.radius_m} m found in every team's casts; the plan is a greedy round cover (stop at{" "}
          {pct(card.plan.cover_target, 0)} or 3 spots). Held-out: each series scored by a plan built on the others. &ldquo;Covers&rdquo; means &ldquo;was the origin in&rdquo;; no causal
          claim.
        </p>
      </details>
      <p className="excerpt">Excerpt of licensed GRID-derived analysis, computed on this machine; not for redistribution.</p>
    </footer>
  );
}

function ErrorState({ error }: { error: { status: number; detail: unknown } }) {
  const d = error.detail as { error?: string; missing?: string; fix?: string } | null;
  return (
    <div className="app error-state">
      <div className="error-card">
        <p className="eyebrow">landfall</p>
        <h1 className="headline">The derived store is not built yet</h1>
        {d?.missing && <p className="mono">missing: {d.missing}</p>}
        <p>Set STL_DATA_DIR to your clone of the GRID starter, then build the store on this machine:</p>
        <pre className="mono">make store && make setups && make app</pre>
        <p className="small muted">{d?.fix ?? `API status ${error.status}`}</p>
      </div>
    </div>
  );
}
