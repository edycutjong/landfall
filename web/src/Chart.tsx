import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Card, MapBase } from "./api";
import { appearAt, clockMax, easeOutBack, easeOutCubic, nf } from "./format";

// The settling fix (design.md §5, origin version, no landing drawn): the plant clock runs and every cast appears where
// the caster stood, in the order it was thrown; the casts outside the plan fade, red rings ink in around the spots,
// and each spot opens into a loupe in the margin that shows its real casts at true positions with the measured aim.
export const CLOCK_MS = 1600;
export const SETTLE_MS = 900;
export const LOUPE_MS = 700;
export const REVEAL_MS = CLOCK_MS + SETTLE_MS + LOUPE_MS + 300;
const LOUPE_RADIUS_CM = 600;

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
const clamp01 = (x: number) => Math.max(0, Math.min(1, x));

/** Place each spot's pin + sounding so no two labels overlap each other or another spot's ring (first free candidate,
 * in plan order), inside ``frame``. Returns the pin offset from the ring centre and which side the sounding sits on. */
export function placePins(
  centres: { x: number; y: number }[],
  labelW: number[],
  ringR: number,
  frame: Box = { x0: -1e9, y0: -1e9, x1: 1e9, y1: 1e9 },
  obstacles: Box[] = [],
): { dx: number; dy: number; left: boolean }[] {
  const placed: Box[] = [...obstacles];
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
  active: number | null;
  onHover: (rank: number | null) => void;
  onSelect: (rank: number) => void;
  onSettled: () => void;
}

export function Chart({ card, base, revealKey, reduced, active, onHover, onSelect, onSettled }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const baseCanvas = useRef<HTMLCanvasElement>(null);
  const castCanvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ w: 900, h: 700 });
  const [view, setView] = useState<View>({ k: 1, tx: 0, ty: 0 });
  const [elapsed, setElapsed] = useState(reduced ? REVEAL_MS : 0);
  const drag = useRef<{ x: number; y: number; tx: number; ty: number } | null>(null);
  const viewK = useRef(1);
  viewK.current = view.k;

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => {
      const r = e.contentRect;
      setSize({ w: Math.max(300, Math.round(r.width)), h: Math.max(300, Math.round(r.height)) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => setView({ k: 1, tx: 0, ty: 0 }), [base.map]);

  // margin column for the loupes on wide charts; a key strip along the bottom
  const loupeW = size.w >= 860 && card.spots.length > 0 ? 290 : 0;
  const keyH = size.w >= 640 ? 40 : 0;
  const top = 74;

  const fit = useMemo(() => {
    const [x0, y0, x1, y1] = base.bounds_cm;
    const pad = 26;
    const w = size.w - loupeW - pad * 2;
    const h = size.h - top - keyH - pad;
    const s = Math.min(w / (x1 - x0), h / (y1 - y0));
    const ox = pad + (w - (x1 - x0) * s) / 2;
    const oy = top + (h - (y1 - y0) * s) / 2;
    return { s, ox, oy, x0, y1 };
  }, [base.bounds_cm, size, loupeW, keyH]);

  const s = fit.s * view.k;
  const px = useCallback((x: number) => (fit.ox + (x - fit.x0) * fit.s) * view.k + view.tx, [fit, view]);
  const py = useCallback((y: number) => (fit.oy + (fit.y1 - y) * fit.s) * view.k + view.ty, [fit, view]);
  const tMax = useMemo(() => clockMax(card.casts.t), [card]);

  // ---- reveal clock
  useEffect(() => {
    if (reduced) {
      setElapsed(REVEAL_MS);
      onSettled();
      return;
    }
    let raf = 0;
    let done = false;
    const t0 = performance.now();
    setElapsed(0);
    const tick = (now: number) => {
      const e = now - t0;
      setElapsed(e);
      if (e < REVEAL_MS) raf = requestAnimationFrame(tick);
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
    g.fillStyle = C.rule;
    for (let i = 0; i < ix.length; i++) g.fillRect(px(ix[i] * base.cell_cm) - 1.1, py((iy[i] + 1) * base.cell_cm) - 1.1, cell + 2.2, cell + 2.2);
    g.fillStyle = "#E4E3D0";
    for (let i = 0; i < ix.length; i++) g.fillRect(px(ix[i] * base.cell_cm), py((iy[i] + 1) * base.cell_cm), cell + 0.6, cell + 0.6);
    g.fillStyle = C.shoal;
    for (let i = 0; i < ix.length; i++) {
      g.globalAlpha = 0.25 + 0.75 * (v[i] / 255);
      g.fillRect(px(ix[i] * base.cell_cm), py((iy[i] + 1) * base.cell_cm), cell + 0.6, cell + 0.6);
    }
    g.globalAlpha = 0.5;
    g.strokeStyle = C.rule;
    g.lineWidth = 0.6;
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
      g.globalAlpha = 0.2 + 0.5 * (Math.log1p(n) / Math.log1p(maxN));
      g.beginPath();
      g.moveTo(cx - r, cy - r);
      g.lineTo(cx + r, cy + r);
      g.moveTo(cx + r, cy - r);
      g.lineTo(cx - r, cy + r);
      g.stroke();
    }
    g.globalAlpha = 1;
  }, [base, size, s, px, py, dpr]);

  // ---- cast layer (animated). Low alpha on purpose: casts stacked on one spot darken it (density, not one dot).
  const focus = !!card.focus;
  useEffect(() => {
    const cv = castCanvas.current;
    if (!cv) return;
    if (cv.width !== size.w * dpr || cv.height !== size.h * dpr) {
      cv.width = size.w * dpr;
      cv.height = size.h * dpr;
    }
    const g = cv.getContext("2d");
    if (!g) return;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, size.w, size.h);
    const { x, y, t, spot, team } = card.casts;
    const settle = easeOutCubic((elapsed - CLOCK_MS) / SETTLE_MS);
    const r0 = Math.max(2.1, Math.min(3.6, s * 32));
    const pass = (wantTeam: boolean) => {
      for (let i = 0; i < x.length; i++) {
        const isTeam = team[i] === 1;
        if (isTeam !== wantTeam) continue;
        const age = elapsed - appearAt(t[i], tMax, CLOCK_MS);
        if (age < 0) continue;
        const pop = easeOutBack(age / 260);
        const inPlan = spot[i] >= 0;
        let alpha = inPlan ? 0.5 : 0.5 - 0.32 * settle;
        if (inPlan && active != null && spot[i] !== active) alpha = 0.22;
        if (focus && !isTeam) alpha *= 0.5;
        g.globalAlpha = Math.max(0, alpha);
        g.fillStyle = !inPlan && settle > 0.5 ? "#5E7A8C" : C.before;
        g.beginPath();
        g.arc(px(x[i]), py(y[i]), r0 * Math.max(0, pop) * (isTeam && focus ? 1.35 : 1), 0, Math.PI * 2);
        g.fill();
        if (isTeam && focus) {
          g.globalAlpha = 1;
          g.strokeStyle = C.ink;
          g.lineWidth = 1.3;
          g.stroke();
        }
      }
    };
    pass(false);
    pass(true);
    g.globalAlpha = 1;
  }, [card, elapsed, size, s, px, py, dpr, active, focus, tMax]);

  // ---- interaction: ctrl/cmd + wheel zooms (plain wheel scrolls the page until zoomed), drag pans, buttons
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
      if (!(e.ctrlKey || e.metaKey) && viewK.current === 1) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  // ---- loupe contents: every cast within 6 m of each spot (real positions), computed once per card
  const loupeCasts = useMemo(
    () =>
      card.spots.map((sp) => {
        const idx: number[] = [];
        const { x, y } = card.casts;
        for (let i = 0; i < x.length; i++) if (Math.hypot(x[i] - sp.x, y[i] - sp.y) <= LOUPE_RADIUS_CM) idx.push(i);
        return idx;
      }),
    [card],
  );

  const clockT = Math.min(tMax, (Math.min(elapsed, CLOCK_MS) / CLOCK_MS) * tMax);
  const settled = elapsed >= CLOCK_MS + SETTLE_MS;
  const settleP = easeOutCubic((elapsed - CLOCK_MS) / SETTLE_MS);
  const ringR = Math.max(9, card.plan.radius_m * 100 * s);
  const refWord = card.scope.phase === "post" ? "after the plant" : "after round start";
  const soundingFor = (i: number) => (card.focus ? `${card.focus.per_spot[i]} of ${card.focus.n_rounds}` : nf.format(card.spots[i].n_rounds));

  const pins = placePins(
    card.spots.map((sp) => ({ x: px(sp.x), y: py(sp.y) })),
    card.spots.map((_, i) => soundingFor(i).length * 12 + 70),
    ringR,
    { x0: 18, y0: top - 8, x1: size.w - loupeW - 14, y1: size.h - keyH - 14 },
    base.plant_areas.map((a) => ({ x0: px(a.x) - 62, y0: py(a.y) + 34 - 18, x1: px(a.x) + 62, y1: py(a.y) + 34 + 6 })),
  );

  const barM = s * 1000 >= 70 ? 10 : s * 2000 >= 70 ? 20 : 50;
  const barPx = barM * 100 * s;

  // loupe slots in the margin column
  const K = card.spots.length;
  const slotTop = top + 4;
  const slotH = K ? (size.h - keyH - 20 - slotTop) / K : 0;
  const R = Math.max(34, Math.min(70, slotH / 2 - 10));
  const loupeCx = size.w - 22 - R;

  return (
    <div
      className="chart"
      ref={wrap}
      style={{ touchAction: view.k === 1 ? "pan-y" : "none" }}
      onPointerDown={(e) => {
        if ((e.target as Element).closest("button, [data-spot]") || view.k === 1) return;
        drag.current = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty };
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
      }}
      onPointerMove={(e) => {
        const d = drag.current;
        if (!d) return;
        setView((v) => ({ ...v, tx: d.tx + e.clientX - d.x, ty: d.ty + e.clientY - d.y }));
      }}
      onPointerUp={() => (drag.current = null)}
      data-zoomed={view.k > 1 ? "true" : "false"}
    >
      <canvas ref={baseCanvas} className="layer" style={{ width: size.w, height: size.h }} aria-hidden="true" />
      <canvas ref={castCanvas} className="layer" style={{ width: size.w, height: size.h }} aria-hidden="true" />
      <svg
        className="layer overlay"
        width={size.w}
        height={size.h}
        role="group"
        aria-label={`Chart of ${card.scope.map}: ${nf.format(card.n_casts)} cast origins and ${card.spots.length} spots to clear`}
      >
        <defs>
          <filter id="ink" x="-20%" y="-20%" width="140%" height="140%">
            <feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="1" seed="7" result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale="1.1" />
          </filter>
          {card.spots.map((sp, i) => (
            <clipPath id={`lp${i}`} key={`c${sp.rank}`}>
              <circle cx={loupeCx} cy={slotTop + slotH * (i + 0.5)} r={R} />
            </clipPath>
          ))}
        </defs>
        <rect x={8} y={8} width={size.w - 16} height={size.h - 16} fill="none" stroke={C.ink} strokeWidth={1.4} />
        <rect x={13} y={13} width={size.w - 26} height={size.h - 26} fill="none" stroke={C.rule} strokeWidth={0.8} />
        {loupeW > 0 && <line x1={size.w - loupeW} y1={top - 6} x2={size.w - loupeW} y2={size.h - keyH - 16} stroke={C.rule} strokeWidth={0.8} strokeDasharray="2 4" />}

        {/* data-derived landmarks: groups of spike plants, numbered by plant count (no site letters are guessed) */}
        {base.plant_areas.map((a) => (
          <text key={`pa${a.id}`} className="area-label" x={px(a.x)} y={py(a.y) + 34} textAnchor="middle">
            plant area {a.id}
          </text>
        ))}

        {/* aim wedges: measured aim spread at the spot (a heading, not a landing) */}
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
          return (
            <g key={`w${sp.rank}`} className="wedge" style={{ opacity: settleP > 0.35 ? (active == null || active === sp.rank ? 0.85 : 0.2) : 0 }}>
              <path d={`M${cx},${cy} L${ax},${ay} A${L},${L} 0 0 0 ${bx},${by} Z`} fill={C.ink} fillOpacity={0.05} />
              <line x1={cx} y1={cy} x2={ax} y2={ay} stroke={C.ink} strokeWidth={0.9} strokeDasharray="3 4" />
              <line x1={cx} y1={cy} x2={bx} y2={by} stroke={C.ink} strokeWidth={0.9} strokeDasharray="3 4" />
              <line x1={cx} y1={cy} x2={hx} y2={hy} stroke={C.ink} strokeWidth={1.2} strokeDasharray="8 4" />
            </g>
          );
        })}

        {/* spots: red rings at the true 2.5 m radius, numbered pins, n as italic soundings (faded in at their real value) */}
        {card.spots.map((sp, i) => {
          const cx = px(sp.x);
          const cy = py(sp.y);
          const circ = 2 * Math.PI * ringR;
          const local = reduced ? 1 : easeOutCubic((elapsed - CLOCK_MS - i * 140) / (SETTLE_MS - 280));
          const pinP = reduced ? 1 : easeOutBack((elapsed - CLOCK_MS - 260 - i * 140) / 420);
          const on = active === sp.rank;
          const dim = active != null && !on;
          const pl = pins[i];
          const len = Math.hypot(pl.dx, pl.dy) || 1;
          return (
            <g
              key={`s${sp.rank}`}
              data-spot={sp.rank}
              tabIndex={0}
              role="button"
              aria-pressed={on}
              aria-label={`Spot ${sp.rank + 1}: origin in ${sp.n_rounds} rounds across ${sp.n_series} series${card.focus ? `; ${card.focus.label}: ${soundingFor(i)} rounds` : ""}`}
              className={`spot${on ? " is-active" : ""}`}
              style={{ opacity: dim ? 0.4 : 1 }}
              onPointerEnter={() => onHover(sp.rank)}
              onPointerLeave={() => onHover(null)}
              onClick={() => onSelect(sp.rank)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(sp.rank);
                }
              }}
            >
              <circle cx={cx} cy={cy} r={ringR + 10} fill="transparent" />
              <circle
                cx={cx}
                cy={cy}
                r={ringR}
                fill={C.after}
                fillOpacity={0.08 * clamp01(local)}
                stroke={C.after}
                strokeWidth={on ? 3.4 : 2.4}
                strokeDasharray={circ}
                strokeDashoffset={circ * (1 - clamp01(local))}
                transform={`rotate(-90 ${cx} ${cy})`}
                filter="url(#ink)"
              />
              {local > 0.9 && (
                <g stroke={C.after} strokeWidth={1.2}>
                  <line x1={cx - 5} y1={cy} x2={cx + 5} y2={cy} />
                  <line x1={cx} y1={cy - 5} x2={cx} y2={cy + 5} />
                </g>
              )}
              <line x1={cx + (pl.dx / len) * ringR} y1={cy + (pl.dy / len) * ringR} x2={cx + pl.dx} y2={cy + pl.dy} stroke={C.after} strokeWidth={1.2} style={{ opacity: clamp01(pinP) }} />
              <g style={{ opacity: clamp01(pinP) }} transform={`translate(${cx + pl.dx} ${cy + pl.dy}) scale(${Math.max(0.01, pinP)})`}>
                <circle r={15} fill={C.after} />
                <text className="pin-num" textAnchor="middle" dy="0.36em" fill="#FBF7EC">
                  {sp.rank + 1}
                </text>
                <text className="sounding" x={pl.left ? -23 : 23} textAnchor={pl.left ? "end" : "start"} dy="0.34em" fill={C.ink}>
                  {soundingFor(i)}
                  <tspan className="sounding-unit"> rounds</tspan>
                </text>
              </g>
            </g>
          );
        })}

        {/* loupes: each spot magnified (6 m radius around its centre), its real casts at true positions */}
        {loupeW > 0 &&
          card.spots.map((sp, i) => {
            const lcy = slotTop + slotH * (i + 0.5);
            const p = reduced ? 1 : easeOutCubic((elapsed - CLOCK_MS - SETTLE_MS * 0.55 - i * 160) / LOUPE_MS);
            if (p <= 0) return null;
            const k = (R * 0.94) / LOUPE_RADIUS_CM;
            const mx = px(sp.x);
            const my = py(sp.y);
            const dx = loupeCx - mx;
            const dy = lcy - my;
            const d = Math.hypot(dx, dy) || 1;
            const sx = mx + (dx / d) * ringR;
            const sy = my + (dy / d) * ringR;
            const ex = loupeCx - (dx / d) * R;
            const ey = lcy - (dy / d) * R;
            const lead = Math.hypot(ex - sx, ey - sy);
            const on = active === sp.rank;
            const { x, y, spot, team } = card.casts;
            const heading = sp.heading_deg != null && sp.aim_spread_deg != null ? (sp.heading_deg * Math.PI) / 180 : null;
            const w = sp.aim_spread_deg != null ? (Math.min(sp.aim_spread_deg, 60) * Math.PI) / 180 : 0;
            const L = R * 0.9;
            const textX = loupeCx - R - 14;
            return (
              <g
                key={`l${sp.rank}`}
                className={`loupe${on ? " is-active" : ""}`}
                style={{ opacity: active != null && !on ? 0.45 : p }}
                onPointerEnter={() => onHover(sp.rank)}
                onPointerLeave={() => onHover(null)}
                onClick={() => onSelect(sp.rank)}
              >
                <line x1={sx} y1={sy} x2={ex} y2={ey} stroke={C.after} strokeWidth={on ? 1.6 : 1} strokeDasharray={lead} strokeDashoffset={lead * (1 - p)} opacity={on ? 0.9 : 0.5} />
                <g transform={`translate(${loupeCx} ${lcy}) scale(${0.6 + 0.4 * p}) translate(${-loupeCx} ${-lcy})`}>
                  <circle cx={loupeCx} cy={lcy} r={R} fill="#F6F1E3" />
                  <g clipPath={`url(#lp${i})`}>
                    {heading != null && (
                      <path
                        d={`M${loupeCx},${lcy} L${loupeCx + Math.cos(heading - w) * L},${lcy - Math.sin(heading - w) * L} A${L},${L} 0 0 0 ${loupeCx + Math.cos(heading + w) * L},${lcy - Math.sin(heading + w) * L} Z`}
                        fill={C.ink}
                        fillOpacity={0.06}
                        stroke={C.ink}
                        strokeWidth={0.8}
                        strokeDasharray="3 3"
                      />
                    )}
                    {loupeCasts[i].map((j) => {
                      const mine = spot[j] === i;
                      const fo = card.focus && team[j] === 1;
                      return (
                        <circle
                          key={j}
                          cx={loupeCx + (x[j] - sp.x) * k}
                          cy={lcy - (y[j] - sp.y) * k}
                          r={fo ? 3.4 : 2.6}
                          fill={mine ? C.before : "#7D8E99"}
                          fillOpacity={mine ? 0.4 : 0.22}
                          stroke={fo ? C.ink : "none"}
                          strokeWidth={fo ? 1.1 : 0}
                        />
                      );
                    })}
                    <circle cx={loupeCx} cy={lcy} r={card.plan.radius_m * 100 * k} fill="none" stroke={C.after} strokeWidth={2.2} filter="url(#ink)" />
                  </g>
                  <circle cx={loupeCx} cy={lcy} r={R} fill="none" stroke={C.ink} strokeWidth={1.4} />
                  <circle cx={loupeCx} cy={lcy} r={R + 4} fill="none" stroke={C.rule} strokeWidth={0.8} />
                </g>
                <g className="loupe-text" transform={`translate(${textX} ${lcy})`}>
                  <circle cx={-12} cy={-34} r={13} fill={C.after} />
                  <text x={-12} y={-34} dy="0.36em" textAnchor="middle" className="pin-num" fill="#FBF7EC">
                    {sp.rank + 1}
                  </text>
                  <text className="loupe-n" textAnchor="end" y={-2}>
                    {soundingFor(i)}
                    <tspan className="sounding-unit"> rds</tspan>
                  </text>
                  <text className="loupe-meta" textAnchor="end" y={20}>
                    {sp.t_q1 != null && sp.t_q3 != null ? `+${sp.t_q1.toFixed(0)}–${sp.t_q3.toFixed(0)} s` : ""}
                  </text>
                  <text className="loupe-meta" textAnchor="end" y={40}>
                    {sp.lineup ? `lineup ±${sp.aim_spread_deg?.toFixed(0)}°` : sp.aim_spread_deg != null ? `aim ±${sp.aim_spread_deg.toFixed(0)}°` : `spread ${sp.spread_m?.toFixed(1)} m`}
                  </text>
                </g>
              </g>
            );
          })}
        {loupeW > 0 && card.spots.length > 0 && (
          <text className="loupe-cap" x={loupeCx + R} y={slotTop - 8} textAnchor="end">
            each loupe: 6 m around the spot
          </text>
        )}

        {/* plant clock / settled header */}
        <g transform={`translate(30 52)`}>
          {!settled ? (
            <text className="clock-t">
              +{clockT.toFixed(0)} s{clockT >= tMax ? " or later" : ""} <tspan className="clock-sub">{refWord}</tspan>
            </text>
          ) : card.focus ? (
            <text className="clock-t settled">
              {card.focus.label} <tspan className="clock-sub">· {nf.format(card.focus.n_casts)} casts · {card.focus.m_rounds} of {card.focus.n_rounds} rounds from these spots</tspan>
            </text>
          ) : (
            <text className="clock-t settled">
              {nf.format(card.n_casts)} casts <tspan className="clock-sub">· {nf.format(card.plan.n_series)} series · every team</tspan>
            </text>
          )}
        </g>

        {/* key strip + scale bar */}
        {keyH > 0 && (
          <g className="keystrip" transform={`translate(30 ${size.h - 30})`}>
            <circle cx={5} cy={-5} r={4.5} fill={C.before} />
            <text x={16}>where the caster stood</text>
            <circle cx={214} cy={-5} r={7} fill="none" stroke={C.after} strokeWidth={2.2} />
            <text x={228}>spot to clear, {card.plan.radius_m} m</text>
            <path d="M398,0 L408,-12 M398,0 L414,-4" stroke={C.ink} strokeDasharray="2 2" />
            <text x={420}>aim spread</text>
            <text x={520} className="kx">×</text>
            <text x={534}>spike plants</text>
          </g>
        )}
        <g transform={`translate(${size.w - loupeW - 34 - barPx} ${size.h - keyH - 22})`} className="scale">
          <rect width={barPx / 2} height={5} fill={C.ink} />
          <rect x={barPx / 2} width={barPx / 2} height={5} fill="none" stroke={C.ink} strokeWidth={1} />
          <text x={0} y={-8}>0</text>
          <text x={barPx} y={-8} textAnchor="end">
            {barM} m
          </text>
        </g>
      </svg>

      <div className="zoom" role="group" aria-label="Zoom (or ctrl/cmd + scroll)" style={{ right: loupeW + 26 }}>
        <button type="button" onClick={() => zoomAt(1.5, (size.w - loupeW) / 2, size.h / 2)} aria-label="Zoom in">
          +
        </button>
        <button type="button" onClick={() => zoomAt(1 / 1.5, (size.w - loupeW) / 2, size.h / 2)} aria-label="Zoom out">
          −
        </button>
        <button type="button" onClick={() => setView({ k: 1, tx: 0, ty: 0 })} aria-label="Fit map" disabled={view.k === 1}>
          Fit
        </button>
      </div>
    </div>
  );
}
