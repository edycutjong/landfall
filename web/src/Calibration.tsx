// Calibration page: the honesty exhibit. Every number comes from /api/calibration (evidence/calibration.json +
// evidence/ellipse.json, or the demo's own evidence under make demo). The model is the only red mark; baselines are ink.
import { useEffect, useMemo, useState } from "react";
import { ApiError, api, type CalibrationResponse, type CovRow, type ErrRow } from "./api";
import { nf, pct } from "./format";

const ROW_H = 34;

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
              <strong>Gate: FAIL.</strong> The pre-registered throw model{model && medrange ? ` (median miss ${model.median_m.toFixed(1)} m)` : ""} did not beat a constant-range guess
              {medrange ? ` (${medrange.median_m.toFixed(1)} m)` : ""}. So every card shows only where throws come from, and the landing layer stays off.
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

      <section className="cal-panel" aria-label="Held-out landing error">
        <h2 className="section-h">How far off, on held-out series</h2>
        <p className="small muted">
          Median distance from each guess to the damage-evidenced landing (dot, 95% interval as the whisker; tick = 80th percentile). Evidence: {nf.format(a.evidenced)} of {nf.format(a.casts)} casts
          ({pct(a.yield, 1)}) over {nf.format(a.series)} series. Lower is better.
        </p>
        <ErrorPlot rows={a.errors} floor={a.noise_floor_m} />
      </section>

      <section className="cal-panel" aria-label="Error ellipse coverage">
        <h2 className="section-h">Do the error ellipses hold what they claim?</h2>
        {a.coverage.length ? (
          <>
            <p className="small muted">
              Share of held-out landings inside the 68% and 90% ellipses (dot, 95% interval). On the line = honest size. Gaussian ellipses miss; conformal ones are sized on held-out
              errors.
            </p>
            <CoveragePlot rows={a.coverage} />
          </>
        ) : (
          <p className="small">No ellipse coverage yet: run make ellipse (make demo runs it on the subset).</p>
        )}
      </section>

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
        {a.gate_rule && <p className="small muted">Gate rule: {a.gate_rule}</p>}
      </details>
    </main>
  );
}

function ErrorPlot({ rows, floor }: { rows: ErrRow[]; floor: number | null }) {
  const W = 640;
  const L = 250;
  const R = 92;
  const max = Math.max(10, Math.ceil(Math.max(...rows.map((r) => Math.max(r.p80_m, r.median_ci?.[1] ?? 0))) / 5) * 5);
  const x = (m: number) => L + (m / max) * (W - L - R);
  const H = rows.length * ROW_H + 30;
  const ticks = Array.from({ length: Math.floor(max / 5) + 1 }, (_, i) => i * 5);
  return (
    <svg className="cal-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Held-out median landing error per guess, metres">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={6} y2={H - 22} className="cal-grid" />
          <text x={x(t)} y={H - 6} className="cal-axis" textAnchor="middle">
            {t} m
          </text>
        </g>
      ))}
      {floor != null && (
        <g>
          <line x1={x(floor)} x2={x(floor)} y1={6} y2={H - 22} className="cal-floor" />
          <title>Proxy noise floor {floor} m: the damage evidence itself is this uncertain</title>
        </g>
      )}
      {rows.map((r, i) => {
        const y = 12 + i * ROW_H + ROW_H / 2;
        const isModel = r.id === "model";
        return (
          <g key={r.id} className={`cal-row${isModel ? " is-model" : ""}`}>
            <title>{`${r.label}: median ${r.median_m.toFixed(2)} m${r.median_ci ? ` [${r.median_ci[0].toFixed(2)}, ${r.median_ci[1].toFixed(2)}]` : ""}, 80th pct ${r.p80_m.toFixed(1)} m, n ${nf.format(r.n)}`}</title>
            <rect x={0} y={y - ROW_H / 2} width={W} height={ROW_H} className="cal-hit" />
            <text x={L - 12} y={y + 4} textAnchor="end" className="cal-label">
              {r.label}
            </text>
            {r.median_ci && <line x1={x(r.median_ci[0])} x2={x(r.median_ci[1])} y1={y} y2={y} className="cal-ci" />}
            <line x1={x(r.p80_m)} x2={x(r.p80_m)} y1={y - 6} y2={y + 6} className="cal-p80" />
            <circle cx={x(r.median_m)} cy={y} r={5.5} className="cal-dot" />
            <text x={W - R + 10} y={y + 4} className="cal-val">
              {r.median_m.toFixed(1)} m
            </text>
          </g>
        );
      })}
      {floor != null && (
        <text x={x(floor) + 4} y={14} className="cal-axis">
          noise floor
        </text>
      )}
    </svg>
  );
}

const EST_LABEL: Record<string, string> = { ballistic: "Throw model", median_range: "Constant range", range_curve: "Range curve (post hoc)" };

function CoveragePlot({ rows }: { rows: CovRow[] }) {
  const W = 640;
  const L = 250;
  const R = 70;
  const lo = 0.5;
  const x = (v: number) => L + ((v - lo) / (1 - lo)) * (W - L - R);
  const H = rows.length * 26 + 30;
  return (
    <svg className="cal-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Observed versus nominal coverage of the error ellipses">
      {[0.5, 0.68, 0.8, 0.9, 1].map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={6} y2={H - 22} className={t === 0.68 || t === 0.9 ? "cal-nominal" : "cal-grid"} />
          <text x={x(t)} y={H - 6} className="cal-axis" textAnchor="middle">
            {Math.round(t * 100)}%
          </text>
        </g>
      ))}
      {rows.map((r, i) => {
        const y = 12 + i * 26 + 13;
        const ok = r.ci.length === 2 && r.ci[0] <= r.nominal && r.nominal <= r.ci[1];
        return (
          <g key={`${r.estimator}-${r.rule}-${r.nominal}`} className={`cal-row${r.rule === "conformal" ? " is-conformal" : ""}`}>
            <title>{`${EST_LABEL[r.estimator] ?? r.estimator}, ${r.rule}, ${Math.round(r.nominal * 100)}% ellipse: ${pct(r.observed, 1)} inside${r.ci.length === 2 ? ` [${pct(r.ci[0], 1)}, ${pct(r.ci[1], 1)}]` : ""}, n ${nf.format(r.n)}`}</title>
            <rect x={0} y={y - 13} width={W} height={26} className="cal-hit" />
            <text x={L - 12} y={y + 4} textAnchor="end" className="cal-label">
              {EST_LABEL[r.estimator] ?? r.estimator} · {r.rule} · {Math.round(r.nominal * 100)}%
            </text>
            <line x1={x(r.nominal)} x2={x(r.observed)} y1={y} y2={y} className="cal-gap" />
            {r.ci.length === 2 && <line x1={x(Math.max(lo, r.ci[0]))} x2={x(r.ci[1])} y1={y} y2={y} className="cal-ci" />}
            <circle cx={x(Math.max(lo, r.observed))} cy={y} r={5} className={`cal-dot${ok ? " is-ok" : " is-miss"}`} />
            <text x={W - R + 10} y={y + 4} className="cal-val">
              {pct(r.observed, 0)} {ok ? "✓" : "✗"}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
