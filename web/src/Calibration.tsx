// Calibration page: the honesty exhibit. Every number comes from /api/calibration (evidence/calibration.json +
// evidence/ellipse.json, or the demo's own evidence under make demo). The model is the only red mark; baselines are ink.
import { useEffect, useMemo, useState } from "react";
import { ApiError, api, type CalibrationResponse, type CovRow, type ErrRow } from "./api";
import { nf, pct } from "./format";

const ROW_H = 48;
// stacked rows: the label sits on its own line above its mark, so no label is ever clipped and the plot keeps the
// full width on a phone (the old side-label layout lost a third of a 375 px screen to labels)
const W = 480;
const PAD = 8;

/** The pre-registered gate rule as a list: split on its own " AND "s, "<=" printed as "≤"; no other word changes. */
function gateParts(rule: string): string[] {
  return rule.split(/\s+AND\s+/).map((p) => p.replace(/<=/g, "≤").trim());
}

/** A vertical reference line drawn only through each row's mark band (never through the label line above it). */
function BandLine({ x, n, className }: { x: number; n: number; className: string }) {
  return (
    <>
      {Array.from({ length: n }, (_, i) => (
        <line key={i} x1={x} x2={x} y1={6 + i * ROW_H + 22} y2={6 + (i + 1) * ROW_H} className={className} />
      ))}
    </>
  );
}

export function CalibrationPage(props: {
  ability: string | null;
  onAbility: (a: string) => void;
  abilities: Record<string, { label: string; agent: string }>;
  demo: boolean;
}) {
  const { ability, onAbility, abilities, demo } = props;
  const [data, setData] = useState<CalibrationResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const ac = new AbortController();
    api
      .calibration(ac.signal)
      .then(setData)
      .catch((e: unknown) => {
        if (e instanceof DOMException) return;
        setErr(e instanceof ApiError ? `API ${e.status}: ${String(e.detail ?? "")}` : String(e));
      });
    return () => ac.abort();
  }, []);

  const keys = useMemo(() => (data ? Object.keys(data.abilities) : []), [data]);
  const cur = ability && data?.abilities[ability] ? ability : keys[0];
  const a = cur ? data?.abilities[cur] : undefined;
  const label = cur ? abilities[cur]?.label ?? cur : "";

  if (err) return <div className="cal"><p className="banner" role="alert">Could not load the calibration evidence ({err}). Run make calibrate.</p></div>;
  if (!data || !a || !cur) return <div className="cal"><div className="skeleton"><span>Loading the calibration evidence…</span></div></div>;

  const model = a.errors.find((r) => r.id === "model");
  const medrange = a.errors.find((r) => r.id === "medrange");
  const failed = (a.gate ?? data.gate) === "FAIL";

  return (
    <main className="cal">
      <div className="cal-head">
        <p className="eyebrow">Calibration · checked on series the model never saw{demo ? " · demo scope" : ""}</p>
        <h1 className="headline cal-title">Where does the {label.toLowerCase()} land? We tried, and we show the miss.</h1>
        <p className="cal-verdict">
          {failed ? (
            <>
              <strong>Gate: FAIL.</strong>{" "}
              {model && medrange
                ? `On held-out series the pre-registered throw model missed by a median ${model.median_m.toFixed(1)} m; a constant-range guess missed by ${medrange.median_m.toFixed(1)} m. It failed the rule below`
                : "The pre-registered throw model failed the rule below"}
              , so every card shows only where throws come from, and the landing layer stays off.
            </>
          ) : (
            <>
              <strong>Gate: {a.gate ?? data.gate}.</strong> See the rule below.
            </>
          )}
        </p>
        <div className="chips" role="radiogroup" aria-label="Ability">
          {keys.map((k) => (
            <button key={k} type="button" role="radio" aria-checked={k === cur} className="chip" onClick={() => onAbility(k)}>
              {abilities[k]?.label ?? k}
              <span className="chip-hint">{abilities[k]?.agent}</span>
            </button>
          ))}
        </div>
      </div>

      {a.gate_rule && (
        <div className="small cal-rule">
          <p>Gate rule, fixed before the test. The model passes only if all {gateParts(a.gate_rule).length} hold:</p>
          <ol className="cal-rule-list" role="list">
            {gateParts(a.gate_rule).map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ol>
          <p>
            In the chart, median-range is the &ldquo;Constant range&rdquo; baseline and aim-ray is &ldquo;Aim ray to the floor&rdquo;. Here c is the contamination estimate: the time-shifted placebo&rsquo;s evidence yield divided by the real yield.
          </p>
        </div>
      )}

      <div className="cal-panels">
      <section className="cal-panel" aria-label="Held-out landing error">
        <h2 className="section-h">How far off, on held-out series</h2>
        <p className="small muted">
          Median distance from each guess to the damage-evidenced point, the proxy for where it landed (dot, 95% interval as the whisker; tick = 80th percentile). Evidence: {nf.format(a.evidenced)} of {nf.format(a.casts)} casts
          ({pct(a.yield, 1)}); those {nf.format(a.casts)} casts come from {nf.format(a.series)} series. Lower is better. The Placebo row is the model scored against time-shifted, deliberately wrong evidence.
        </p>
        <ErrorPlot rows={a.errors} floor={a.noise_floor_m} />
        {a.noise_floor_m != null && (
          <p className="small muted">
            Dashed line: proxy noise floor, {a.noise_floor_m} m: on casts with two or more damage events, the median distance between the centres of the odd and even events. It shows how fuzzy one cast&rsquo;s proxy is; the whiskers show how uncertain these medians are.
            {cur === "snake-bite" ? " For snake bite it comes from repeated ticks on one spot, so it is not a precision measure." : ""}
          </p>
        )}
      </section>

      <section className="cal-panel" aria-label="Error ellipse coverage">
        <h2 className="section-h">Do the error ellipses hold what they claim?</h2>
        {a.coverage.length ? (
          <>
            <p className="small muted">
              Share of held-out damage-evidenced points inside the 68% and 90% ellipses (dot, 95% interval; dashed line = the claim). ✓ when the interval holds the claim. {coverageSummary(a.coverage)}
            </p>
            <CoveragePlot rows={a.coverage} />
          </>
        ) : (
          <p className="small">No ellipse coverage yet: run make ellipse (make demo runs it on the subset).</p>
        )}
      </section>
      </div>

      <details className="cal-table">
        <summary>Table view</summary>
        <table>
          <thead>
            <tr>
              <th>Guess</th>
              <th>n</th>
              <th>Median miss (m)</th>
              <th>95% interval</th>
              <th>80th pct (m)</th>
              <th>Within 6 m</th>
            </tr>
          </thead>
          <tbody>
            {a.errors.map((r) => (
              <tr key={r.id}>
                <td>{r.label}</td>
                <td className="mono">{nf.format(r.n)}</td>
                <td className="mono">{r.median_m.toFixed(2)}</td>
                <td className="mono">{r.median_ci ? `${r.median_ci[0].toFixed(2)}–${r.median_ci[1].toFixed(2)}` : "—"}</td>
                <td className="mono">{r.p80_m.toFixed(2)}</td>
                <td className="mono">{pct(r.within_6m, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </main>
  );
}

function ErrorPlot({ rows, floor }: { rows: ErrRow[]; floor: number | null }) {
  const max = Math.max(10, Math.ceil(Math.max(...rows.map((r) => Math.max(r.p80_m, r.median_ci?.[1] ?? 0))) / 5) * 5);
  const x = (m: number) => PAD + (m / max) * (W - 2 * PAD);
  const H = rows.length * ROW_H + 30;
  const ticks = Array.from({ length: Math.floor(max / 5) + 1 }, (_, i) => i * 5);
  return (
    <svg className="cal-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Held-out median landing error per guess, metres">
      {ticks.map((t) => (
        <g key={t}>
          <BandLine x={x(t)} n={rows.length} className="cal-grid" />
          <text x={x(t)} y={H - 6} className="cal-axis" textAnchor={t === 0 ? "start" : t === max ? "end" : "middle"}>
            {t} m
          </text>
        </g>
      ))}
      {floor != null && <BandLine x={x(floor)} n={rows.length} className="cal-floor" />}
      {rows.map((r, i) => {
        const top = 6 + i * ROW_H;
        const y = top + 32;
        const isModel = r.id === "model";
        return (
          <g key={r.id} className={`cal-row${isModel ? " is-model" : ""}`}>
            <title>{`${r.label}: median ${r.median_m.toFixed(2)} m${r.median_ci ? ` [${r.median_ci[0].toFixed(2)}, ${r.median_ci[1].toFixed(2)}]` : ""}, 80th pct ${r.p80_m.toFixed(1)} m, n ${nf.format(r.n)}`}</title>
            <rect x={0} y={top} width={W} height={ROW_H} className="cal-hit" />
            <text x={PAD} y={top + 16} className="cal-label">
              {r.label}
            </text>
            <text x={W - PAD} y={top + 16} textAnchor="end" className="cal-val">
              {r.median_m.toFixed(1)} m
            </text>
            {r.median_ci && <line x1={x(r.median_ci[0])} x2={x(r.median_ci[1])} y1={y} y2={y} className="cal-ci" />}
            <line x1={x(r.p80_m)} x2={x(r.p80_m)} y1={y - 6} y2={y + 6} className="cal-p80" />
            <circle cx={x(r.median_m)} cy={y} r={5.5} className="cal-dot" />
          </g>
        );
      })}
    </svg>
  );
}

const EST_LABEL: Record<string, string> = { ballistic: "Throw model", median_range: "Constant range", range_curve: "Range curve (post hoc)" };
const RULE_LABEL: Record<string, string> = { gaussian: "Gaussian", conformal: "conformal" };

const holds = (r: CovRow) => r.ci.length === 2 && r.ci[0] <= r.nominal && r.nominal <= r.ci[1];

/** Generated from the marks, never hard-coded: how many ellipses of each sizing rule hold their claim. */
export function coverageSummary(rows: CovRow[]): string {
  const part = (rule: string, name: string) => {
    const rr = rows.filter((r) => r.rule === rule);
    return rr.length ? `${name}: ${rr.filter(holds).length} of ${rr.length} hold` : "";
  };
  const out = [part("gaussian", "Gaussian ellipses"), part("conformal", "conformal ones (sized on held-out errors)")].filter(Boolean);
  return out.length ? `${out.join("; ")}.` : "";
}

function CoveragePlot({ rows }: { rows: CovRow[] }) {
  const lo = 0.5;
  const x = (v: number) => PAD + ((v - lo) / (1 - lo)) * (W - 2 * PAD);
  const H = rows.length * ROW_H + 30;
  return (
    <svg className="cal-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Observed versus nominal coverage of the error ellipses">
      {[0.5, 0.68, 0.8, 0.9, 1].map((t) => (
        <g key={t}>
          <BandLine x={x(t)} n={rows.length} className={t === 0.68 || t === 0.9 ? "cal-nominal" : "cal-grid"} />
          <text x={x(t)} y={H - 6} className="cal-axis" textAnchor={t === 0.5 ? "start" : t === 1 ? "end" : "middle"}>
            {Math.round(t * 100)}%
          </text>
        </g>
      ))}
      {rows.map((r, i) => {
        const top = 6 + i * ROW_H;
        const y = top + 32;
        const ok = holds(r);
        return (
          <g key={`${r.estimator}-${r.rule}-${r.nominal}`} className={`cal-row${r.rule === "conformal" ? " is-conformal" : ""}`}>
            <title>{`${EST_LABEL[r.estimator] ?? r.estimator}, ${r.rule}, ${Math.round(r.nominal * 100)}% ellipse: ${pct(r.observed, 1)} inside${r.ci.length === 2 ? ` [${pct(r.ci[0], 1)}, ${pct(r.ci[1], 1)}]` : ""}, n ${nf.format(r.n)}`}</title>
            <rect x={0} y={top} width={W} height={ROW_H} className="cal-hit" />
            <text x={PAD} y={top + 16} className="cal-label">
              {EST_LABEL[r.estimator] ?? r.estimator} · {RULE_LABEL[r.rule] ?? r.rule} · {Math.round(r.nominal * 100)}%
            </text>
            <text x={W - PAD} y={top + 16} textAnchor="end" className="cal-val">
              {pct(r.observed, 0)} {ok ? "✓" : "✗"}
            </text>
            <line x1={x(r.nominal)} x2={x(Math.max(lo, r.observed))} y1={y} y2={y} className="cal-gap" />
            {r.ci.length === 2 && <line x1={x(Math.max(lo, r.ci[0]))} x2={x(Math.max(lo, r.ci[1]))} y1={y} y2={y} className="cal-ci" />}
            <circle cx={x(Math.max(lo, r.observed))} cy={y} r={5} className={`cal-dot${ok ? " is-ok" : " is-miss"}`} />
          </g>
        );
      })}
    </svg>
  );
}
