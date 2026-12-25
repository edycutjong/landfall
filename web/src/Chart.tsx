import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Card, MapBase } from "./api";
import { appearAt, easeOutBack, easeOutCubic, nf } from "./format";

// The settling fix (design.md §5, origin version): the plant clock runs and every cast appears where the caster
// stood, in the order it was thrown; then the casts outside the plan fade and red rings ink in around the spots.
export const CLOCK_MS = 1600;
export const SETTLE_MS = 900;
const T_MAX_S = 40;

const C = {
  bg: "#EFE9D8",
  ink: "#1E2A33",
  muted: "#5A6066",
  shoal: "#D9DCC8",
  before: "#2B5C7E",
  after: "#B2321B",
  rule: "#BDB49B",
};

interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

const hit = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

/** Place each spot's pin + sounding so no two labels overlap each other or another spot's ring (first free candidate,
 * in plan order). Returns the pin offset from the ring centre and which side the sounding sits on. */
export function placePins(
  centres: { x: number; y: number }[],
  labelW: number[],
  ringR: number,
  frame: Box = { x0: -1e9, y0: -1e9, x1: 1e9, y1: 1e9 },
): { dx: number; dy: number; left: boolean }[] {
  const placed: Box[] = [];
  const rings: Box[] = centres.map((c) => ({ x0: c.x - ringR, y0: c.y - ringR, x1: c.x + ringR, y1: c.y + ringR }));
  const out: { dx: number; dy: number; left: boolean }[] = [];
  const angles = [-45, -135, 45, 135, -90, 90, 0, 180, -20, -160, 20, 160];
  centres.forEach((c, i) => {
    let best: { dx: number; dy: number; left: boolean } | null = null;
    for (const dist of [ringR + 26, ringR + 48, ringR + 74]) {
      for (const a of angles) {
        const r = (a * Math.PI) / 180;
        const dx = Math.cos(r) * dist;
        const dy = Math.sin(r) * dist;
        const left = dx < -4;
        const px0 = c.x + dx;
        const box: Box = left
          ? { x0: px0 - 16 - labelW[i], y0: c.y + dy - 16, x1: px0 + 16, y1: c.y + dy + 16 }
          : { x0: px0 - 16, y0: c.y + dy - 16, x1: px0 + 16 + labelW[i], y1: c.y + dy + 16 };
        const inside = box.x0 >= frame.x0 && box.x1 <= frame.x1 && box.y0 >= frame.y0 && box.y1 <= frame.y1;
        if (!inside || placed.some((b) => hit(b, box)) || rings.some((b, j) => j !== i && hit(b, box)) || hit(rings[i], box)) continue;
        best = { dx, dy, left };
        placed.push(box);
        break;
      }
      if (best) break;
    }
    if (!best) {
      best = { dx: ringR + 26, dy: -(ringR + 26) - i * 34, left: false };
      placed.push({ x0: c.x + best.dx - 16, y0: c.y + best.dy - 16, x1: c.x + best.dx + 16 + labelW[i], y1: c.y + best.dy + 16 });
    }
    out.push(best);
  });
  return out;
}

interface View {
  k: number;
  tx: number;
  ty: number;
}

interface Props {
  card: Card;
  base: MapBase;
  revealKey: string;
  reduced: boolean;
  hovered: number | null;
  onHover: (rank: number | null) => void;
  onSettled: () => void;
}

export function Chart({ card, base, revealKey, reduced, hovered, onHover, onSettled }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const baseCanvas = useRef<HTMLCanvasElement>(null);
  const castCanvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ w: 900, h: 700 });
  const [view, setView] = useState<View>({ k: 1, tx: 0, ty: 0 });
  const [elapsed, setElapsed] = useState(reduced ? CLOCK_MS + SETTLE_MS : 0);
  const startRef = useRef<number>(0);
  const drag = useRef<{ x: number; y: number; tx: number; ty: number } | null>(null);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => {
      const r = e.contentRect;
      setSize({ w: Math.max(320, Math.round(r.width)), h: Math.max(320, Math.round(r.height)) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // reset the view when the map changes
  useEffect(() => setView({ k: 1, tx: 0, ty: 0 }), [base.map]);

  // fit transform (cm -> px), y up
  const fit = useMemo(() => {
    const [x0, y0, x1, y1] = base.bounds_cm;
    const pad = 36;
    const s = Math.min((size.w - pad * 2) / (x1 - x0), (size.h - pad * 2) / (y1 - y0));
    const ox = (size.w - (x1 - x0) * s) / 2;
    const oy = (size.h - (y1 - y0) * s) / 2;
    return { s, ox, oy, x0, y1 };
  }, [base.bounds_cm, size]);

  const s = fit.s * view.k;
  const px = useCallback((x: number) => (fit.ox + (x - fit.x0) * fit.s) * view.k + view.tx, [fit, view]);
  const py = useCallback((y: number) => (fit.oy + (fit.y1 - y) * fit.s) * view.k + view.ty, [fit, view]);

  // ---- reveal clock
  useEffect(() => {
    if (reduced) {
      setElapsed(CLOCK_MS + SETTLE_MS);
      onSettled();
      return;
    }
    let raf = 0;
    let done = false;
    startRef.current = performance.now();
    setElapsed(0);
    const tick = (now: number) => {
      const e = now - startRef.current;
      setElapsed(e);
      if (e < CLOCK_MS + SETTLE_MS + 50) raf = requestAnimationFrame(tick);
      else if (!done) {
        done = true;
        onSettled();
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [revealKey, reduced]);

  const dpr = typeof window !== "undefined" ? Math.min(2, window.devicePixelRatio || 1) : 1;

  // ---- base layer: silhouette, graticule, plants
  useEffect(() => {
    const cv = baseCanvas.current;
    if (!cv) return;
    cv.width = size.w * dpr;
    cv.height = size.h * dpr;
    const g = cv.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, size.w, size.h);
    const cell = base.cell_cm * s;
    const { ix, iy, v } = base.cells;
    // pass 1: a hard coastline (cells dilated in the rule colour)
    g.fillStyle = C.rule;
    for (let i = 0; i < ix.length; i++) g.fillRect(px(ix[i] * base.cell_cm) - 1.1, py((iy[i] + 1) * base.cell_cm) - 1.1, cell + 2.2, cell + 2.2);
    // pass 2: land
    g.fillStyle = "#E4E3D0";
    for (let i = 0; i < ix.length; i++) g.fillRect(px(ix[i] * base.cell_cm), py((iy[i] + 1) * base.cell_cm), cell + 0.6, cell + 0.6);
    // pass 3: shoals = density of observed positions
    g.fillStyle = C.shoal;
    for (let i = 0; i < ix.length; i++) {
      g.globalAlpha = 0.25 + 0.75 * (v[i] / 255);
      g.fillRect(px(ix[i] * base.cell_cm), py((iy[i] + 1) * base.cell_cm), cell + 0.6, cell + 0.6);
    }
    g.globalAlpha = 1;
    // graticule every 10 m
    g.strokeStyle = C.rule;
    g.lineWidth = 0.6;
    g.globalAlpha = 0.55;
    const [bx0, by0, bx1, by1] = base.bounds_cm;
    for (let x = Math.ceil(bx0 / 1000) * 1000; x <= bx1; x += 1000) {
      g.beginPath();
      g.moveTo(px(x), py(by0));
      g.lineTo(px(x), py(by1));
      g.stroke();
    }
    for (let y = Math.ceil(by0 / 1000) * 1000; y <= by1; y += 1000) {
      g.beginPath();
      g.moveTo(px(bx0), py(y));
      g.lineTo(px(bx1), py(y));
      g.stroke();
    }
    g.globalAlpha = 1;
    // spike plants: small crosses, darker where more plants happened
    const pc = base.plants.cell_cm;
    const maxN = Math.max(1, ...base.plants.n);
    g.strokeStyle = C.muted;
    g.lineWidth = 1;
    for (let i = 0; i < base.plants.ix.length; i++) {
      const n = base.plants.n[i];
      if (n < 2) continue;
      const cx = px((base.plants.ix[i] + 0.5) * pc);
      const cy = py((base.plants.iy[i] + 0.5) * pc);
      const r = Math.max(1.6, Math.min(3.2, pc * s * 0.22));
      g.globalAlpha = 0.25 + 0.6 * (Math.log1p(n) / Math.log1p(maxN));
      g.beginPath();
      g.moveTo(cx - r, cy - r);
      g.lineTo(cx + r, cy + r);
      g.moveTo(cx + r, cy - r);
      g.lineTo(cx - r, cy + r);
      g.stroke();
    }
    g.globalAlpha = 1;
  }, [base, size, s, px, py, dpr]);

  // ---- cast layer (animated)
  const focus = !!card.focus;
  useEffect(() => {
    const cv = castCanvas.current;
    if (!cv) return;
    if (cv.width !== size.w * dpr) {
      cv.width = size.w * dpr;
      cv.height = size.h * dpr;
    }
    const g = cv.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, size.w, size.h);
    const { x, y, t, spot, team } = card.casts;
    const settle = easeOutCubic((elapsed - CLOCK_MS) / SETTLE_MS);
    const r0 = Math.max(2, Math.min(3.4, s * 30));
    const drawPass = (wantTeam: boolean) => {
      for (let i = 0; i < x.length; i++) {
        const isTeam = team[i] === 1;
        if (isTeam !== wantTeam) continue;
        const at = appearAt(t[i], T_MAX_S, CLOCK_MS);
        const age = elapsed - at;
        if (age < 0) continue;
        const pop = easeOutBack(age / 260);
        const inPlan = spot[i] >= 0;
        let alpha = 0.78;
        let col = C.before;
        if (!inPlan) {
          alpha = 0.78 - 0.5 * settle;
          if (settle > 0.5) col = "#5E7A8C";
        } else if (hovered != null && spot[i] !== hovered) {
          alpha = 0.45;
        }
        if (focus && !isTeam) alpha *= 0.55;
        const r = r0 * Math.max(0, pop) * (isTeam && focus ? 1.35 : 1);
        g.globalAlpha = Math.max(0, alpha);
        g.fillStyle = col;
        g.beginPath();
        g.arc(px(x[i]), py(y[i]), r, 0, Math.PI * 2);
        g.fill();
        if (isTeam && focus) {
          g.globalAlpha = 1;
          g.strokeStyle = C.ink;
          g.lineWidth = 1.3;
          g.stroke();
        }
      }
    };
    drawPass(false);
    drawPass(true);
    g.globalAlpha = 1;
  }, [card, elapsed, size, s, px, py, dpr, hovered, focus]);

  // ---- interaction: wheel zoom about the cursor, drag pan, buttons
  const zoomAt = (factor: number, cx: number, cy: number) =>
    setView((v) => {
      const k = Math.max(1, Math.min(8, v.k * factor));
      const f = k / v.k;
      if (k === 1) return { k: 1, tx: 0, ty: 0 };
      return { k, tx: cx - (cx - v.tx) * f, ty: cy - (cy - v.ty) * f };
    });

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const clockT = Math.min(T_MAX_S, (Math.min(elapsed, CLOCK_MS) / CLOCK_MS) * T_MAX_S);
  const settled = elapsed >= CLOCK_MS + SETTLE_MS;
  const settleP = easeOutCubic((elapsed - CLOCK_MS) / SETTLE_MS);
  const ringR = Math.max(9, card.plan.radius_m * 100 * s);
  const refWord = card.scope.phase === "post" ? "after the plant" : "after round start";

  const pins = placePins(
    card.spots.map((sp) => ({ x: px(sp.x), y: py(sp.y) })),
    card.spots.map((sp, i) => {
      const n = card.focus ? card.focus.per_spot[i] : sp.n_rounds;
      return 22 + String(n).length * 12 + 58;
    }),
    ringR,
    { x0: 18, y0: 18, x1: size.w - 18, y1: size.h - 18 },
  );

  // scale bar: 10 m, or 20 m when 10 m would be too short to label
  const barM = s * 1000 >= 70 ? 10 : s * 2000 >= 70 ? 20 : 50;
  const barPx = barM * 100 * s;

  return (
    <div
      className="chart"
      ref={wrap}
      onPointerDown={(e) => {
        if ((e.target as Element).closest("button, [data-spot]")) return;
        drag.current = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty };
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        if (!d || view.k === 1) return;
        setView((v) => ({ ...v, tx: d.tx + e.clientX - d.x, ty: d.ty + e.clientY - d.y }));
      }}
      onPointerUp={() => (drag.current = null)}
      data-zoomed={view.k > 1 ? "true" : "false"}
    >
      <canvas ref={baseCanvas} className="layer" style={{ width: size.w, height: size.h }} aria-hidden="true" />
      <canvas ref={castCanvas} className="layer" style={{ width: size.w, height: size.h }} aria-hidden="true" />
      <svg className="layer overlay" width={size.w} height={size.h} role="group" aria-label={`Chart of ${card.scope.map}: ${nf.format(card.n_casts)} cast origins and ${card.spots.length} spots`}>
        <defs>
          <filter id="ink" x="-20%" y="-20%" width="140%" height="140%">
            <feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="1" seed="7" result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale="1.1" />
          </filter>
        </defs>
        {/* plate frame: double rule like a chart's neat line */}
        <rect x={8} y={8} width={size.w - 16} height={size.h - 16} fill="none" stroke={C.ink} strokeWidth={1.4} />
        <rect x={13} y={13} width={size.w - 26} height={size.h - 26} fill="none" stroke={C.rule} strokeWidth={0.8} />

        {/* aim wedges (measured aim spread at the spot; heading, not landing) */}
        {card.spots.map((sp) => {
          if (sp.heading_deg == null || sp.aim_spread_deg == null) return null;
          const L = Math.max(46, 900 * s);
          const cx = px(sp.x);
          const cy = py(sp.y);
          const a = (sp.heading_deg * Math.PI) / 180;
          const w = (Math.min(sp.aim_spread_deg, 60) * Math.PI) / 180;
          const pt = (ang: number) => [cx + Math.cos(ang) * L, cy - Math.sin(ang) * L];
          const [ax, ay] = pt(a - w);
          const [bx, by] = pt(a + w);
          const [hx, hy] = pt(a);
          const show = settleP > 0.35;
          return (
            <g key={`w${sp.rank}`} className="wedge" style={{ opacity: show ? (hovered == null || hovered === sp.rank ? 0.9 : 0.25) : 0 }}>
              <path d={`M${cx},${cy} L${ax},${ay} A${L},${L} 0 0 0 ${bx},${by} Z`} fill={C.ink} fillOpacity={0.05} stroke="none" />
              <line x1={cx} y1={cy} x2={ax} y2={ay} stroke={C.ink} strokeWidth={0.9} strokeDasharray="3 4" />
              <line x1={cx} y1={cy} x2={bx} y2={by} stroke={C.ink} strokeWidth={0.9} strokeDasharray="3 4" />
              <line x1={cx} y1={cy} x2={hx} y2={hy} stroke={C.ink} strokeWidth={1.2} strokeDasharray="8 4" />
            </g>
          );
        })}

        {/* spots to clear: red rings at the true 2.5 m radius, numbered pins, n rounds as italic soundings */}
        {card.spots.map((sp, i) => {
          const cx = px(sp.x);
          const cy = py(sp.y);
          const circ = 2 * Math.PI * ringR;
          const local = reduced ? 1 : easeOutCubic((elapsed - CLOCK_MS - i * 140) / (SETTLE_MS - 280));
          const pinP = reduced ? 1 : easeOutBack((elapsed - CLOCK_MS - 260 - i * 140) / 420);
          const active = hovered === sp.rank;
          const dim = hovered != null && !active;
          const n = card.focus ? card.focus.per_spot[i] : sp.n_rounds;
          const nShown = Math.round(n * Math.max(0, Math.min(1, local)));
          const pl = pins[i];
          return (
            <g
              key={`s${sp.rank}`}
              data-spot={sp.rank}
              tabIndex={0}
              role="button"
              aria-label={`Spot ${sp.rank + 1}: origin in ${sp.n_rounds} rounds across ${sp.n_series} series${
                card.focus ? `; ${card.focus.label}: ${card.focus.per_spot[i]} rounds` : ""
              }`}
              className={`spot${active ? " is-active" : ""}`}
              style={{ opacity: dim ? 0.45 : 1 }}
              onPointerEnter={() => onHover(sp.rank)}
              onPointerLeave={() => onHover(null)}
              onFocus={() => onHover(sp.rank)}
              onBlur={() => onHover(null)}
            >
              <circle cx={cx} cy={cy} r={ringR + 10} fill="transparent" />
              <circle
                cx={cx}
                cy={cy}
                r={ringR}
                fill={C.after}
                fillOpacity={0.07 * Math.max(0, local)}
                stroke={C.after}
                strokeWidth={active ? 3.2 : 2.4}
                strokeDasharray={circ}
                strokeDashoffset={circ * (1 - Math.max(0, Math.min(1, local)))}
                transform={`rotate(-90 ${cx} ${cy})`}
                filter="url(#ink)"
              />
              {local > 0.9 && (
                <g stroke={C.after} strokeWidth={1.2}>
                  <line x1={cx - 5} y1={cy} x2={cx + 5} y2={cy} />
                  <line x1={cx} y1={cy - 5} x2={cx} y2={cy + 5} />
                </g>
              )}
              <line
                x1={cx + (pl.dx / Math.hypot(pl.dx, pl.dy)) * ringR}
                y1={cy + (pl.dy / Math.hypot(pl.dx, pl.dy)) * ringR}
                x2={cx + pl.dx}
                y2={cy + pl.dy}
                stroke={C.after}
                strokeWidth={1.2}
                style={{ opacity: Math.max(0, Math.min(1, pinP)) }}
              />
              <g style={{ opacity: Math.max(0, Math.min(1, pinP)) }} transform={`translate(${cx + pl.dx} ${cy + pl.dy}) scale(${Math.max(0.01, pinP)})`}>
                <circle r={14} fill={C.after} />
                <text className="pin-num" textAnchor="middle" dy="0.36em" fill="#FBF7EC">
                  {sp.rank + 1}
                </text>
                <text className="sounding" x={pl.left ? -22 : 22} textAnchor={pl.left ? "end" : "start"} dy="0.34em" fill={C.ink}>
                  {nf.format(nShown)}
                  <tspan className="sounding-unit"> {n === 1 ? "round" : "rounds"}</tspan>
                </text>
              </g>
            </g>
          );
        })}

        {/* plant clock */}
        <g className="clock" transform="translate(32 54)" aria-live="off">
          {!settled ? (
            <text className="clock-t">
              +{clockT.toFixed(0)} s <tspan className="clock-sub">{refWord}</tspan>
            </text>
          ) : (
            <text className="clock-t settled">
              {nf.format(card.n_casts)} casts <tspan className="clock-sub">· {nf.format(card.plan.n_series)} series · every team</tspan>
            </text>
          )}
        </g>

        {/* scale bar */}
        <g transform={`translate(${size.w - 40 - barPx} ${size.h - 40})`} className="scale">
          <rect width={barPx / 2} height={5} fill={C.ink} />
          <rect x={barPx / 2} width={barPx / 2} height={5} fill="none" stroke={C.ink} strokeWidth={1} />
          <text x={0} y={-7}>0</text>
          <text x={barPx} y={-7} textAnchor="end">
            {barM} m
          </text>
        </g>
      </svg>

      <div className="zoom" role="group" aria-label="Zoom">
        <button type="button" onClick={() => zoomAt(1.5, size.w / 2, size.h / 2)} aria-label="Zoom in">
          +
        </button>
        <button type="button" onClick={() => zoomAt(1 / 1.5, size.w / 2, size.h / 2)} aria-label="Zoom out">
          −
        </button>
        <button type="button" onClick={() => setView({ k: 1, tx: 0, ty: 0 })} aria-label="Fit map" disabled={view.k === 1}>
          Fit
        </button>
      </div>
    </div>
  );
}
