import { useEffect, useMemo, useState } from "react";
import { ApiError, api, type Card, type HabitScope, type HabitScopesResponse, type MapBase, type Side } from "./api";
import { CLOCK_MS, Chart } from "./Chart";
import { ChipGroup } from "./ChipGroup";
import { nf, pct, titleCase } from "./format";
import { habitCall, habitCover, habitHeadline, habitHeldHeading, habitHeldoutCaption, habitHeldoutDetail, habitHeldoutFirst, habitLimits, hasOwnSpot } from "./habit";

const SIDE_LABEL: Record<Side, string> = { attacker: "Attackers", defender: "Defenders" };

interface HSel {
  ability: string;
  map: string;
  side: Side;
  team: string;
}

function readHabitHash(): Partial<HSel> {
  const p = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const out: Partial<HSel> = {};
  if (p.get("ability")) out.ability = p.get("ability")!;
  if (p.get("map")) out.map = p.get("map")!;
  if (p.get("side") === "attacker" || p.get("side") === "defender") out.side = p.get("side") as Side;
  if (p.get("team")) out.team = p.get("team")!;
  return out;
}

const same = (a: HabitScope, s: Partial<HSel>) => a.ability === s.ability && a.map === s.map && a.side === s.side;

/** Habit view (docs/PREPLANT.md): one opponent's own pre-plant spots for a setup ability that passed the date-ordered
 * check, beside the league's usual spots. Nothing is shown for abilities that did not pass. */
export function HabitsPage({ reduced, stamp, provenance = null, synthetic = false, onOpponent }: { reduced: boolean; stamp: string | null; provenance?: string | null; synthetic?: boolean; onOpponent?: () => void }) {
  const [scopes, setScopes] = useState<HabitScopesResponse | null>(null);
  const [sel, setSel] = useState<HSel | null>(null);
  const [card, setCard] = useState<Card | null>(null);
  const [base, setBase] = useState<MapBase | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [hovered, setHovered] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [replay, setReplay] = useState(0);
  const [scopeOpen, setScopeOpen] = useState(false);

  useEffect(() => {
    const ac = new AbortController();
    api
      .habitScopes(ac.signal)
      .then((s) => {
        setScopes(s);
        const want = readHabitHash();
        const hit = s.scopes.find((x) => same(x, want) && x.team === want.team);
        const d = hit ?? s.default;
        if (d) setSel({ ability: d.ability, map: d.map, side: d.side, team: d.team });
        else setLoading(false);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException) return;
        setErr(e instanceof ApiError ? `API ${e.status}` : String(e));
        setLoading(false);
      });
    return () => ac.abort();
  }, []);

  useEffect(() => {
    if (!sel) return;
    const ac = new AbortController();
    setLoading(true);
    setSelected(null);
    Promise.all([api.habitScope(sel, ac.signal), api.map(sel.map, ac.signal)])
      .then(([c, b]) => {
        setCard(c);
        setBase(b);
        setErr(null);
        setLoading(false);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException) return;
        setErr(e instanceof ApiError ? `API ${e.status}` : String(e));
        setLoading(false);
      });
    window.history.replaceState(null, "", `#${new URLSearchParams({ view: "habits", ...sel }).toString()}`);
    return () => ac.abort();
  }, [sel]);

  const list = scopes?.scopes ?? [];
  const maps = useMemo(() => Array.from(new Set(list.filter((s) => s.ability === sel?.ability).map((s) => s.map))).sort(), [list, sel?.ability]);
  const teams = useMemo(() => (sel ? list.filter((s) => same(s, sel)) : []), [list, sel]);

  // keep the opponent when it exists in the new scope, else take that scope's opponent with the most rounds
  const choose = (patch: Partial<HSel>) => {
    if (!sel) return;
    const next = { ...sel, ...patch };
    const here = list.filter((s) => same(s, next));
    const keep = here.find((s) => s.team === next.team) ?? here[0];
    if (keep) setSel({ ability: keep.ability, map: keep.map, side: keep.side, team: keep.team });
  };

  if (scopes && !scopes.served.length) {
    return (
      <main className="habit-empty">
        <h1 className="headline">{synthetic ? "Setup habits needs the real GRID data" : "No habit view on this scope"}</h1>
        <p className="decision">
          {synthetic
            ? "This tab sets one team's pre-plant setup spots beside the league's usual spots, and shows an ability only if it passed a date-ordered check written down before the run (docs/PREPLANT.md). The invented league has shock bolt and snake bite casts only, no setup utility, so the check has nothing to run on. The tab stays empty rather than borrow a real result."
            : scopes.ran
              ? "No setup ability passed the pre-registered date-ordered check, so no team habit is drawn (docs/PREPLANT.md)."
              : "The pre-plant check (make preplant, docs/PREPLANT.md) has not been run on this store, so no team habit is drawn."}
        </p>
        <div className="habit-empty-actions">
          {onOpponent && (
            <button type="button" className="print-btn" onClick={onOpponent}>
              Open the opponent plan
            </button>
          )}
          {synthetic && (
            <span className="small muted">
              On your GRID clone, <code>make demo</code> shows this tab with the full-data check, labelled as such.
            </span>
          )}
        </div>
      </main>
    );
  }

  if (scopes && scopes.served.length && !scopes.scopes.length) {
    return (
      <main className="habit-empty">
        <h1 className="headline">No opponent to show here</h1>
        <p className="decision">No team has {scopes.floor} or more rounds of {scopes.served.map((a) => scopes.abilities[a].label.toLowerCase()).join(", ")} before the plant in this store.</p>
      </main>
    );
  }

  // one boot panel until the first card arrives, then controls + chart + card at once (nothing shifts as data lands)
  if (!card && !err) {
    return (
      <main className="stage boot" aria-busy="true">
        <div className="skeleton" aria-label="Loading">
          <span>Loading the habit view…</span>
        </div>
      </main>
    );
  }

  const h = card?.habit ?? null;
  const ab = card ? card.scope : null;
  const head = card && h ? habitHeadline(card) : null;
  const revealKey = card ? `habit|${card.scope.ability}|${card.scope.map}|${card.scope.side}|${h?.team.key}|${replay}` : "";
  const delay = reduced ? 0 : CLOCK_MS * 0.6;
  const stale = !!card && !!sel && (card.scope.map !== sel.map || card.scope.side !== sel.side || h?.team.key !== sel.team);

  return (
    <>
      {scopes && sel && (
        <div className={`scope-wrap${scopeOpen ? " is-open" : ""}`}>
        <button type="button" className="scope-toggle" aria-expanded={scopeOpen} aria-controls="habit-scope-controls" onClick={() => setScopeOpen((o) => !o)}>
          <span className="scope-toggle-k">Scope</span>
          <span className="scope-toggle-v">
            {titleCase(sel.map)} · {scopes.abilities[sel.ability]?.label ?? sel.ability} · set up by {sel.side === "attacker" ? "attackers" : "defenders"} ·{" "}
            {teams.find((t) => t.team === sel.team)?.label ?? "opponent"}
          </span>
          <span className="scope-toggle-cta">{scopeOpen ? "Done" : "Change"}</span>
        </button>
        <nav id="habit-scope-controls" className="controls" aria-label="Habit scope">
          <ChipGroup
            label="Ability"
            value={sel.ability}
            options={scopes.served.map((k) => ({ value: k, label: scopes.abilities[k].label, hint: scopes.abilities[k].agent, enabled: true }))}
            onChange={(v) => choose({ ability: v })}
          />
          <ChipGroup label="Map" value={sel.map} options={maps.map((m) => ({ value: m, label: titleCase(m), enabled: true }))} onChange={(v) => choose({ map: v })} />
          <ChipGroup
            label="Set up by"
            value={sel.side}
            options={(["attacker", "defender"] as Side[]).map((k) => ({ value: k, label: SIDE_LABEL[k], enabled: list.some((s) => s.ability === sel.ability && s.map === sel.map && s.side === k) }))}
            onChange={(v) => choose({ side: v as Side })}
            note={`dashed: no team with ${scopes.floor}+ rounds here`}
          />
          <div className="chipgroup">
            <label className="chipgroup-label" htmlFor="habit-opp">
              Opponent
            </label>
            <select id="habit-opp" className="pick is-set" value={sel.team} onChange={(e) => choose({ team: e.target.value })}>
              {teams.map((t) => (
                <option key={t.team} value={t.team}>
                  {t.label} · {t.n_rounds} rds
                </option>
              ))}
            </select>
          </div>
        </nav>
        </div>
      )}

      {err && (
        <div className="banner" role="alert">
          Could not load that view ({err}). {stale ? "The card below is the previous view." : ""}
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
                active={hovered ?? selected}
                selected={selected}
                onHover={setHovered}
                onSelect={(r) => setSelected((cur) => (cur === r ? null : r))}
                stamp={stamp}
                provenance={provenance}
                onSettled={() => undefined}
              />
              <button type="button" className="replay" onClick={() => setReplay((r) => r + 1)}>
                <span aria-hidden="true">↻</span> Replay every cast in order
              </button>
            </>
          ) : (
            <div className="skeleton" aria-label="Loading chart">
              <span>{scopes ? "Loading the habit card…" : "Loading the derived store…"}</span>
            </div>
          )}
          {loading && card && <div className="busy" aria-hidden="true" />}
        </section>
        {card && base && (
          <p className="habit-key small" aria-hidden="true">
            <span className="habit-key-red">○</span> their spot · <span className="habit-key-blue">◌</span> league&rsquo;s usual spot
          </p>
        )}

        {card && h && ab && head && (
          <aside className="log" aria-label="Habit view: team vs league">
            <div className="plan-block fade-in" key={revealKey} style={{ animationDelay: `${delay}ms` }}>
              <p className="eyebrow">
                <span className="eyebrow-team">Habit view · team vs league · </span>
                {titleCase(ab.map)} · set up by {h.team.label}, {ab.side === "attacker" ? "attacking" : "defending"} · {ab.ability_label} ({ab.agent}) · {ab.phase_label}
              </p>
              <h1 className="headline headline-long">
                {head.k != null ? (
                  <>
                    {head.lead} <span className="headline-these">{head.these}</span> <span className="k">{head.k}</span> {head.tail}
                  </>
                ) : (
                  head.lead
                )}
              </h1>
              {habitCall(card) && <p className="verdict-short habit-call">{habitCall(card)}</p>}

              <section className="heldout habit-held" aria-label="Checked on later series">
                <h2 className="section-h">{habitHeldHeading(h)}</h2>
                <div className="heldout-big">
                  <span className="sounding-big">{pct(h.check.ability.hit_team, 1)}</span>
                  <span className="heldout-cap">{habitHeldoutCaption(h, ab.ability_label)}</span>
                </div>
                <p className="small habit-held-first">{habitHeldoutFirst(h)}</p>
              </section>
            </div>

            <div className="habit-detail fade-in" key={`d${revealKey}`} style={{ animationDelay: `${delay}ms` }}>
              <p className="decision">{habitCover(card)}</p>
              <p className="small">{habitHeldoutDetail(h)}</p>
              <ul className="habit-limits small" aria-label="Limits">
                {habitLimits(h, ab.ability_label, ab.agent).map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>

            {card.spots.length > 0 && (
              <section className="habit-ledger" aria-label="Their spots">
                <h2 className="section-h">
                  Their spots{" "}
                  <span className="muted small">
                    · {nf.format(card.n_casts)} casts, {nf.format(card.plan.n_series)} series · {hasOwnSpot(card) ? `${h.shared_spots} of ${card.spots.length} also a league spot` : "all also league spots"}
                  </span>
                </h2>
                <ol className="habit-spots">
                  {card.spots.map((s) => (
                    <li key={s.rank}>
                      <button
                        type="button"
                        className="habit-spot"
                        aria-pressed={selected === s.rank}
                        onMouseEnter={() => setHovered(s.rank)}
                        onMouseLeave={() => setHovered(null)}
                        onFocus={() => setHovered(s.rank)}
                        onBlur={() => setHovered(null)}
                        onClick={() => setSelected((cur) => (cur === s.rank ? null : s.rank))}
                      >
                        <span className="habit-spot-n">{s.rank + 1}</span>
                        <span className={s.league_rank == null ? "habit-badge habit-own" : "habit-badge habit-league"}>{s.league_rank == null ? "not a league usual" : "league's usual too"}</span>
                        <span className="habit-spot-t">
                          {s.n_rounds} of their {nf.format(card.plan.n_rounds)} rounds · {s.n_series} series
                          {s.t_q1 != null && s.t_q3 != null ? ` · half cast ${s.t_q1.toFixed(0)}–${s.t_q3.toFixed(0)} s after round start` : ""}
                        </span>
                      </button>
                    </li>
                  ))}
                </ol>
              </section>
            )}
          </aside>
        )}
      </main>
    </>
  );
}
