import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api, type Card, type MapBase, type Phase, type ScopeRef, type ScopesResponse, type Side } from "./api";
import { CLOCK_MS, Chart, SETTLE_MS } from "./Chart";
import { decisionSentence, headline, heldoutSentence, interval, nf, opponentSentence, pct, plural, secs, titleCase, verdictSentence } from "./format";

interface Sel {
  ability: string;
  phase: Phase;
  map: string;
  side: Side;
  team: string | null;
}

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

function useCountUp(target: number, key: string, delay: number, dur: number, reduced: boolean): number {
  const [v, setV] = useState(reduced ? target : 0);
  useEffect(() => {
    if (reduced) {
      setV(target);
      return;
    }
    let raf = 0;
    const t0 = performance.now() + delay;
    setV(0);
    const tick = (now: number) => {
      const p = Math.max(0, Math.min(1, (now - t0) / dur));
      setV(target * (1 - (1 - p) ** 3));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, key, reduced]);
  return v;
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
  const [replay, setReplay] = useState(0);
  const [settled, setSettled] = useState(false);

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
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException) return;
        if (e instanceof ApiError) setError({ status: e.status, detail: e.detail });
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
    const w: Sel = { ...sel, ...q, team: q.team !== undefined ? q.team : q.map || q.ability || q.phase || q.side ? null : sel.team };
    if (has(w)) return setSel(w);
    const alt = scopes.scopes
      .filter((x) => x.ability === w.ability && x.phase === w.phase && (q.map ? x.map === w.map : x.side === w.side))
      .sort((a, b) => b.heldout_units - a.heldout_units)[0];
    if (alt) setSel({ ...w, map: alt.map, side: alt.side, team: null });
  };

  const maps = useMemo(() => (scopes ? Array.from(new Set(scopes.scopes.map((s) => s.map))).sort() : []), [scopes]);
  const scopeRef: ScopeRef | undefined = scopes && sel ? scopes.scopes.find((x) => x.ability === sel.ability && x.phase === sel.phase && x.map === sel.map && x.side === sel.side) : undefined;
  const revealKey = card ? `${card.scope.ability}|${card.scope.phase}|${card.scope.map}|${card.scope.side}|${card.focus?.key ?? ""}|${replay}` : "";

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
          <span className="tagline">where their utility comes from · measured on series it never saw</span>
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
            label="Side"
            value={sel.side}
            options={(Object.keys(scopes.sides) as Side[]).map((k) => ({ value: k, label: scopes.sides[k], enabled: true }))}
            onChange={(v) => choose({ side: v as Side })}
          />
          <ChipGroup
            label="Map"
            value={sel.map}
            options={maps.map((m) => ({ value: m, label: titleCase(m), enabled: has({ map: m }), why: "fewer than 30 held-out rounds on this map and side: no card" }))}
            onChange={(v) => choose({ map: v })}
          />
        </nav>
      )}

      <main className="stage">
        <section className="chart-pane" aria-busy={loading}>
          {card && base ? (
            <>
              <Chart
                card={card}
                base={base}
                revealKey={revealKey}
                reduced={reduced}
                hovered={hovered}
                onHover={setHovered}
                onSettled={() => setSettled(true)}
              />
              <Legend card={card} />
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

        {card && scopeRef && <Log card={card} reduced={reduced} revealKey={revealKey} hovered={hovered} onHover={setHovered} sel={sel!} choose={choose} />}
      </main>

      {card && <Footer card={card} />}
    </div>
  );
}

function ChipGroup(props: {
  label: string;
  value: string;
  options: { value: string; label: string; hint?: string; enabled: boolean; why?: string }[];
  onChange: (v: string) => void;
}) {
  const { label, value, options, onChange } = props;
  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const en = options.filter((o) => o.enabled);
    const i = en.findIndex((o) => o.value === value);
    const n = en[(i + (e.key === "ArrowRight" ? 1 : en.length - 1)) % en.length];
    if (n) {
      onChange(n.value);
      requestAnimationFrame(() => (e.currentTarget.querySelector(`[data-v="${n.value}"]`) as HTMLElement | null)?.focus());
    }
    e.preventDefault();
  };
  return (
    <div className="chipgroup" role="radiogroup" aria-label={label} onKeyDown={onKey}>
      <span className="chipgroup-label">{label}</span>
      <div className="chips">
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
            title={!o.enabled ? o.why : undefined}
            onClick={() => onChange(o.value)}
          >
            {o.label}
            {o.hint && <span className="chip-hint">{o.hint}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

function Log(props: { card: Card; reduced: boolean; revealKey: string; hovered: number | null; onHover: (r: number | null) => void; sel: Sel; choose: (q: Partial<Sel>) => void }) {
  const { card, reduced, revealKey, hovered, onHover, sel, choose } = props;
  const h = headline(card);
  const delay = reduced ? 0 : CLOCK_MS + 200;
  const kShown = useCountUp(h.k ?? 0, revealKey, delay, 500, reduced);
  // the held-out share is the honesty number: it fades in at its real value, it never counts through values it is not
  const heldShown = useCountUp(1, revealKey, delay + 150, SETTLE_MS, reduced);
  const train = card.plan.m_rounds / card.plan.n_rounds;
  const s = card.scope;
  const showMore = card.opponents.length > 0;

  return (
    <>
    <aside className="log log-plan" aria-label="Clearing plan">
      <p className="eyebrow">
        {titleCase(s.map)} · {s.side_label} · {s.ability_label} ({s.agent}) · {s.phase_label}
      </p>

      <h1 className="headline">
        {h.k != null ? (
          <>
            {h.lead} <span className="headline-these">these</span> <span className="k">{Math.round(kShown)}</span> {h.tail}
          </>
        ) : (
          h.lead
        )}
      </h1>
      <p className="decision">{decisionSentence(card)}</p>

      <section className="heldout" aria-label="Held-out check">
        <div className="heldout-big">
          <span className="sounding-big" style={{ opacity: heldShown }}>
            {pct(card.heldout.hit, 1)}
          </span>
          <span className="heldout-cap">of rounds the plan never saw came from these spots</span>
        </div>
        <p className="heldout-n mono">
          95% {interval(card.heldout.lo, card.heldout.hi)} · {nf.format(card.heldout.n_rounds)} team-rounds · {nf.format(card.heldout.n_series)} series held out
        </p>
        <CoverBars train={train} held={card.heldout.hit} lo={card.heldout.lo} hi={card.heldout.hi} target={card.plan.cover_target} />
        <p className="small muted" title={heldoutSentence(card)}>
          Most throws here come from elsewhere. That share is printed, never hidden.
        </p>
      </section>
    </aside>
    <aside className="log log-rest" aria-label="Evidence">
      <section className="ledger" aria-label="Spots">
        <h2 className="section-h">The log</h2>
        <ol className="ledger-rows">
          {card.spots.map((sp, i) => (
            <li
              key={sp.rank}
              className={`ledger-row${hovered === sp.rank ? " is-active" : ""}`}
              onPointerEnter={() => onHover(sp.rank)}
              onPointerLeave={() => onHover(null)}
            >
              <button type="button" className="ledger-btn" onFocus={() => onHover(sp.rank)} onBlur={() => onHover(null)} aria-label={`Spot ${sp.rank + 1}`}>
                <span className="pin" aria-hidden="true">
                  {sp.rank + 1}
                </span>
              </button>
              <div className="ledger-body">
                <div className="ledger-top">
                  <span className="ledger-kind">{sp.lineup ? "Lineup" : "Origin spot"}</span>
                  <span className="ledger-n">
                    <em>{nf.format(sp.n_rounds)}</em> rounds · {plural(sp.n_series, "series", "series")}
                  </span>
                </div>
                <div className="ledger-meta mono">
                  {sp.t_q1 != null && sp.t_q3 != null && (
                    <span>
                      thrown +{sp.t_q1.toFixed(0)}–{sp.t_q3.toFixed(0)} s
                    </span>
                  )}
                  {sp.aim_spread_deg != null && <span>aim ±{sp.aim_spread_deg.toFixed(0)}°</span>}
                  {sp.spread_m != null && <span>spread {sp.spread_m.toFixed(1)} m</span>}
                  {sp.dt_dmg_med != null && sp.n_dmg >= 5 && (
                    <span>
                      1st damage {secs(sp.dt_dmg_med)} (n {sp.n_dmg})
                    </span>
                  )}
                  {i > 0 && <span>adds {sp.adds_rounds}</span>}
                </div>
                {card.focus && (
                  <div className="ledger-focus">
                    {card.focus.label}: {plural(card.focus.per_spot[i], "round")}
                  </div>
                )}
              </div>
            </li>
          ))}
        </ol>
      </section>

      {showMore && (
        <section className="opponents" aria-label="Opponent">
          <h2 className="section-h">Check an opponent against these spots</h2>
          <div className="chips chips-wrap" role="radiogroup" aria-label="Opponent">
            <button type="button" role="radio" aria-checked={!sel.team} className="chip" onClick={() => choose({ team: null })}>
              League
            </button>
            {card.opponents.map((o) => (
              <button key={o.key} type="button" role="radio" aria-checked={sel.team === o.key} className="chip" onClick={() => choose({ team: o.key })} title={`${o.n_rounds} rounds, ${o.n_series} series`}>
                {o.label}
                <span className="chip-hint">{o.n_rounds}</span>
              </button>
            ))}
          </div>
          {card.focus ? <p className="focus-line">{opponentSentence(card.focus)}</p> : <p className="small muted">Pick an opponent to count its rounds from these spots. The spots stay the league's.</p>}
          <p className="small verdict">{verdictSentence(card)}</p>
        </section>
      )}
    </aside>
    </>
  );
}

function CoverBars({ train, held, lo, hi, target }: { train: number; held: number; lo: number; hi: number; target: number }) {
  const W = 100;
  return (
    <div className="bars" role="img" aria-label={`Cover of the rounds it was built from ${pct(train, 0)}; held out ${pct(held, 1)}; cover target ${pct(target, 0)}`}>
      <div className="bar-row">
        <span className="bar-label">Built from</span>
        <div className="bar-track">
          <div className="bar-fill train" style={{ width: `${train * W}%` }} />
          <div className="bar-target" style={{ left: `${target * W}%` }} title="cover target" />
        </div>
        <span className="bar-val mono">{pct(train, 0)}</span>
      </div>
      <div className="bar-row">
        <span className="bar-label">Never seen</span>
        <div className="bar-track">
          <div className="bar-ci" style={{ left: `${lo * W}%`, width: `${(hi - lo) * W}%` }} />
          <div className="bar-fill held" style={{ width: `${held * W}%` }} />
          <div className="bar-target" style={{ left: `${target * W}%` }} />
        </div>
        <span className="bar-val mono">{pct(held, 0)}</span>
      </div>
      <div className="bar-axis mono">
        <span>0</span>
        <span style={{ left: `${target * W}%` }}>target {pct(target, 0)}</span>
      </div>
    </div>
  );
}

function Legend({ card }: { card: Card }) {
  return (
    <div className="legend" aria-label="Legend">
      <div className="legend-h">Key</div>
      <div>
        <span className="lg-dot" /> where the caster stood (GRID)
      </div>
      <div>
        <span className="lg-ring" /> spot to clear · {card.plan.radius_m} m radius
      </div>
      <div>
        <span className="lg-wedge" /> aim spread at the spot
      </div>
      <div>
        <span className="lg-x">×</span> spike plants
      </div>
      <div>
        <span className="lg-shoal" /> where players stood
      </div>
    </div>
  );
}

function Footer({ card }: { card: Card }) {
  const cal = card.calibration.abilities[card.scope.ability];
  return (
    <footer className="footer">
      <p>
        <strong>Landing layer: off.</strong> GRID records where a throw was cast, not where it landed. The pre-registered throw model did not beat a
        constant-range baseline on held-out series
        {cal && cal.medrange_median_m != null ? ` (${cal.model_median_m.toFixed(2)} m vs ${cal.medrange_median_m.toFixed(2)} m median error, ${nf.format(cal.n)} casts)` : ""}, so this
        card shows only measured origins. Spots are greedy round cover (target {pct(card.plan.cover_target, 0)}, at most 3, {card.plan.radius_m} m) over every team's rounds.
        &ldquo;Covers&rdquo; means &ldquo;was the origin in&rdquo;; no causal claim.
      </p>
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
        {d?.missing && (
          <p className="mono">
            missing: {d.missing}
          </p>
        )}
        <p>Set STL_DATA_DIR to your clone of the GRID starter, then build the store on this machine:</p>
        <pre className="mono">make store && make setups && make app</pre>
        <p className="small muted">{d?.fix ?? `API status ${error.status}`}</p>
      </div>
    </div>
  );
}
