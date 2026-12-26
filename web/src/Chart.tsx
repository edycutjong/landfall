import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Card, MapBase } from "./api";
import { appearAt, clockMax, easeOutBack, easeOutCubic, halfRange, lockOn, nf, plateTitle } from "./format";

// The settling fix (design.md §5, origin version, no landing drawn): the plant clock runs and every cast appears where
// the caster stood, in the order it was thrown; the casts outside the plan fade, red rings ink in around the spots,
// and each spot opens into a loupe in the margin that shows its real casts at true positions with the measured aim.
export const CLOCK_MS = 1600;
export const SETTLE_MS = 900;
export const LOUPE_MS = 700;
export const REVEAL_MS = CLOCK_MS + SETTLE_MS + LOUPE_MS + 700; // leaders finish fading at loupeEnd + 500
const LOUPE_RADIUS_CM = 600;

const C = {
  bg: "#EFE9D8",
  ink: "#1E2A33",
  muted: "#5A6066",
  shoal: "#D9DCC8",
  before: "#2B5C7E",
  after: "#B2321B",
  rule: "#BDB49B",
  // one step darker than the paper rule: the walkable silhouette has to read on a projector and in a thumbnail (P4 M13)
  wall: "#8E866B",
  floor: "#D5D8BF",
  // the density shoal inside the silhouette, two steps darker than the paper token (QA round 2: the map vanished on a projector)
  shoalDeep: "#BFC7A9",
};

interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

const hit = (a: Box, b: Box) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
const clamp01 = (x: number) => Math.max(0, Math.min(1, x));

/** Does the segment (x0,y0)-(x1,y1) pass within r of (cx,cy)? */
export function segHitsCircle(x0: number, y0: number, x1: number, y1: number, cx: number, cy: number, r: number): boolean {
  const dx = x1 - x0;
  const dy = y1 - y0;
  const L2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((cx - x0) * dx + (cy - y0) * dy) / L2));
  return Math.hypot(x0 + t * dx - cx, y0 + t * dy - cy) < r;
}

function overlap(a: Box, b: Box): number {
  const w = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0);
  const h = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0);
  return w > 0 && h > 0 ? w * h : 0;
}

/** Does the segment (x0,y0)-(x1,y1) cross the box (Liang-Barsky clip)? */
export function segHitsBox(x0: number, y0: number, x1: number, y1: number, b: Box): boolean {
  let t0 = 0;
  let t1 = 1;
  const dx = x1 - x0;
  const dy = y1 - y0;
  const edges: [number, number][] = [
    [-dx, x0 - b.x0],
    [dx, b.x1 - x0],
    [-dy, y0 - b.y0],
    [dy, b.y1 - y0],
  ];
  for (const [p, q] of edges) {
    if (p === 0) {
      if (q < 0) return false;
      continue;
    }
    const r = q / p;
    if (p < 0) t0 = Math.max(t0, r);
    else t1 = Math.min(t1, r);
    if (t0 > t1) return false;
  }
  return true;
}

/** Place each spot's pin + sounding (in plan order) at the candidate with the least collision: overlap area with labels
 * already placed, with other spots' rings and with its own ring, a heavy cost for a leader through another ring, a label
 * box or another pin's leader, and a cost per data point the label would cover (the casts are the evidence; a label
 * parked on them hides it). A candidate outside ``frame`` is used only if nothing fits inside. Returns the pin offset
 * and the sounding side. */
export function placePins(
  centres: { x: number; y: number }[],
  labelW: number[],
  ringR: number,
  frame: Box = { x0: -1e9, y0: -1e9, x1: 1e9, y1: 1e9 },
  obstacles: Box[] = [],
  points: { x: number; y: number }[] = [],
): { dx: number; dy: number; left: boolean }[] {
  // greedy in a given order; with up to 4 spots every order is tried and the cheapest total kept (a pin placed early
  // can otherwise take the only slot that keeps a later pin's leader off its label)
  const orders: number[][] = [];
  const idx = centres.map((_, i) => i);
  const permute = (rest: number[], acc: number[]) => {
    if (!rest.length) orders.push(acc);
    else rest.forEach((r, k) => permute([...rest.slice(0, k), ...rest.slice(k + 1)], [...acc, r]));
  };
  if (centres.length <= 4) permute(idx, []);
  else orders.push(idx);
  let bestRun: { out: { dx: number; dy: number; left: boolean }[]; total: number } | null = null;
  for (const order of orders) {
    const run = placeInOrder(order, centres, labelW, ringR, frame, obstacles, points);
    if (!bestRun || run.total < bestRun.total - 1e-6) bestRun = run;
  }
  return bestRun ? bestRun.out : [];
}

function placeInOrder(
  order: number[],
  centres: { x: number; y: number }[],
  labelW: number[],
  ringR: number,
  frame: Box,
  obstacles: Box[],
  points: { x: number; y: number }[],
): { out: { dx: number; dy: number; left: boolean }[]; total: number } {
  const placed: Box[] = [...obstacles];
  const leaders: [number, number, number, number][] = [];
  const rings: Box[] = centres.map((c) => ({ x0: c.x - ringR, y0: c.y - ringR, x1: c.x + ringR, y1: c.y + ringR }));
  const out: { dx: number; dy: number; left: boolean }[] = centres.map(() => ({ dx: 0, dy: 0, left: false }));
  let total = 0;
  const angles = [-45, -135, 45, 135, -90, 90, 0, 180, -20, -160, 20, 160, -65, -115, 65, 115];
  order.forEach((i) => {
    const c = centres[i];
    let best: { dx: number; dy: number; left: boolean; box: Box; cost: number } | null = null;
    [26, 48, 74, 104, 140].forEach((gap, gi) => {
      const dist = ringR + gap;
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
        const crosses = centres.filter((o, j) => j !== i && segHitsCircle(c.x, c.y, c.x + dx, c.y + dy, o.x, o.y, ringR + 3)).length;
        // the leader runs from the ring's edge to the badge; it must not strike a label already placed (incl. area labels)
        const ux = dx / dist;
        const uy = dy / dist;
        const lx0 = c.x + ux * ringR;
        const ly0 = c.y + uy * ringR;
        const strikes = placed.filter((b) => segHitsBox(lx0, ly0, c.x + dx - ux * 15, c.y + dy - uy * 15, b)).length;
        const overLeader = leaders.filter(([a0, b0, a1, b1]) => segHitsBox(a0, b0, a1, b1, box)).length;
        // this pin's leader through a pin label placed earlier is counted in strikes; its own label over an earlier
        // leader in overLeader, so the order search sees both directions
        let cover = 0;
        for (const p of points) if (p.x > box.x0 && p.x < box.x1 && p.y > box.y0 && p.y < box.y1) cover += 1;
        // order of costs: off the frame > a leader through a ring > a label over a label > a leader through a label > hiding data (capped, so a
        // dense map never pushes a label to the far end of a long leader) > a longer leader
        let cost = crosses * 1e6 + (strikes + overLeader) * 2e5 + gi * 4000 + (inside ? 0 : 1e9) + Math.min(cover * 30, 6000);
        // a label box over another label (a pin's, a landmark's, a control's) hides text: worse than a leader through a
        // label, ramped so a 1-2 px graze is not treated like a badge sitting on a word
        for (const b of placed) { const o = overlap(b, box); cost += Math.min(1, o / 240) * 4e5 + o * 20; }
        rings.forEach((b, j) => { cost += overlap(b, box) * (j === i ? 4 : 8); });
        if (!best || cost < best.cost) best = { dx, dy, left, box, cost };
      }
    });
    const b = best!;
    placed.push(b.box);
    total += b.cost;
    const L = Math.hypot(b.dx, b.dy) || 1;
    leaders.push([c.x + (b.dx / L) * ringR, c.y + (b.dy / L) * ringR, c.x + b.dx, c.y + b.dy]);
    out[i] = { dx: b.dx, dy: b.dy, left: b.left };
  });
  return { out, total };
}

export interface AreaLabel {
  id: number;
  x: number;
  y: number;
  /** the plant area's own position (the label sits at x, y = ay + an offset) */
  ay: number;
  box: Box;
}

/** Landmark labels yield to the pins. Pins are placed with the landmark labels as obstacles, but in a dense corner the
 * cheapest pin can still run its leader through "plant area N" or park its count on it; that label then moves to the
 * nearest slot (within ~110 px of its area) that no leader, pin label, ring, scale bar or other landmark label touches. It stays
 * where it was when no slot is free. The pins are the answer; the landmark is context. */
export function yieldAreaLabels(
  labels: AreaLabel[],
  pins: { dx: number; dy: number; left: boolean }[],
  centres: { x: number; y: number }[],
  labelW: number[],
  ringR: number,
  frame: Box,
  fixed: Box[] = [],
): AreaLabel[] {
  const segs: [number, number, number, number][] = [];
  const boxes: Box[] = [];
  const rings: Box[] = centres.map((c) => ({ x0: c.x - ringR - 4, y0: c.y - ringR - 4, x1: c.x + ringR + 4, y1: c.y + ringR + 4 }));
  pins.forEach((pl, i) => {
    const c = centres[i];
    const L = Math.hypot(pl.dx, pl.dy) || 1;
    const ux = pl.dx / L;
    const uy = pl.dy / L;
    segs.push([c.x + ux * ringR, c.y + uy * ringR, c.x + pl.dx - ux * 15, c.y + pl.dy - uy * 15]);
    const bx = c.x + pl.dx;
    const by = c.y + pl.dy;
    const w = labelW[i] ?? 0;
    boxes.push(pl.left ? { x0: bx - 16 - w, y0: by - 16, x1: bx + 16, y1: by + 16 } : { x0: bx - 16, y0: by - 16, x1: bx + 16 + w, y1: by + 16 });
  });
  const clash = (b: Box) =>
    segs.some(([a0, b0, a1, b1]) => segHitsBox(a0, b0, a1, b1, b)) || boxes.some((o) => hit(o, b)) || rings.some((r) => hit(r, b)) || fixed.some((f) => hit(f, b));
  const inFrame = (b: Box) => b.x0 >= frame.x0 && b.x1 <= frame.x1 && b.y0 >= frame.y0 && b.y1 <= frame.y1;
  const cands: [number, number][] = [];
  for (const dy of [34, -26, 58, -50, 82, -74, 106]) for (const dx of [0, -48, 48, -96, 96]) cands.push([dx, dy]);
  cands.sort((a, b) => Math.hypot(a[0], a[1]) - Math.hypot(b[0], b[1]));
  const out: AreaLabel[] = [];
  labels.forEach((a, i) => {
    const others = [...out.map((o) => o.box), ...labels.slice(i + 1).map((o) => o.box)];
    if (!clash(a.box)) {
      out.push(a);
      return;
    }
    const halfW = (a.box.x1 - a.box.x0) / 2;
    const cx = (a.box.x0 + a.box.x1) / 2;
    for (const [dx, dy] of cands) {
      const y = a.ay + dy;
      const box = { x0: cx + dx - halfW, y0: y - 18, x1: cx + dx + halfW, y1: y + 6 };
      if (!clash(box) && inFrame(box) && !others.some((o) => hit(o, box))) {
        out.push({ ...a, x: cx + dx, y, box });
        return;
      }
    }
    out.push(a);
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
  selected: number | null;
  onHover: (rank: number | null) => void;
  onSelect: (rank: number) => void;
  onSettled: () => void;
  /** overprinted on the chart itself, so a crop of the map still says it (the synthetic scope) */
  stamp?: string | null;
  /** where the numbers come from, printed in the plate's scope line ("Full scope", "Demo scope", "Data scope unknown");
   * null for the synthetic scope, whose own stamp is already on the plate */
  provenance?: string | null;
}

export function Chart({ card, base, revealKey, reduced, active, selected, onHover, onSelect, onSettled, stamp, provenance }: Props) {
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
  const K = card.spots.length;
  const keyTwo = size.w < 900; // the opponent key entry wraps to its own row (reserved always, so the map never jumps)
  const keyH = size.w >= 640 ? (keyTwo ? 64 : 40) : 0;
  // phones reserve a band under the header for the Replay pill (M12): it never sits on the map
  const top = size.w < 640 ? 122 : 74;
  // wide: loupe column with text beside it; col (700-859 px): narrower column, text under each loupe; row: band under map.
  // A col chart too short for readable under-text close-ups (1280x720 laptops, 820 px tablets) takes the beside layout in
  // the same 300 px column instead, so the close-ups roughly double in radius (QA round 3)
  const slotH0 = K ? (size.h - keyH - 20 - (top + 18)) / K : 0;
  const widthMode: "wide" | "col" | "row" = size.w >= 860 ? "wide" : size.w >= 700 ? "col" : "row";
  const besideCol = widthMode === "col" && (slotH0 - 92) / 2 < 44 && slotH0 / 2 - 10 >= 44;
  const mode: "wide" | "col" | "row" = besideCol ? "wide" : widthMode;
  const wideL = mode !== "row" && K > 0;
  const loupeW = !wideL ? 0 : mode === "wide" ? 300 : 210;
  const Rn = Math.max(34, Math.min(62, (size.w - 40) / Math.max(1, K) / 2 - 14));
  const rowAim = (size.w - 40) / Math.max(1, K) >= 150;
  const bandH = !wideL && K > 0 ? 2 * Rn + 24 + 6 + 26 + 22 + (rowAim ? 22 : 0) + 22 : 0; // +10 px keeps the times clear of the frame

  const fit = useMemo(() => {
    const [x0, y0, x1, y1] = base.bounds_cm;
    const pad = 26;
    const w = size.w - loupeW - pad * 2;
    const h = size.h - top - keyH - pad - bandH;
    const s = Math.min(w / (x1 - x0), h / (y1 - y0));
    const ox = pad + (w - (x1 - x0) * s) / 2;
    const oy = top + (h - (y1 - y0) * s) / 2;
    return { s, ox, oy, x0, y1 };
  }, [base.bounds_cm, size, loupeW, keyH, bandH]);
  // the plot rectangle: map, rings, pins and labels never paint outside it (zoomed, the map used to run under the header,
  // the close-ups and the key; QA round 3). At zoom 1 the whole map sits inside it.
  const plot = useMemo(
    () => ({ x: 14, y: top - 12, w: Math.max(0, size.w - loupeW - (loupeW > 0 ? 8 : 14) - 14), h: Math.max(0, size.h - keyH - bandH - 10 - (top - 12)) }),
    [size.w, size.h, loupeW, keyH, bandH, top],
  );
  const inPlot = (x: number, y: number) => x >= plot.x && x <= plot.x + plot.w && y >= plot.y && y <= plot.y + plot.h;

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
    g.beginPath();
    g.rect(plot.x, plot.y, plot.w, plot.h);
    g.clip();
    const cell = base.cell_cm * s;
    const { ix, iy, v } = base.cells;
    g.fillStyle = C.wall;
    for (let i = 0; i < ix.length; i++) g.fillRect(px(ix[i] * base.cell_cm) - 1.1, py((iy[i] + 1) * base.cell_cm) - 1.1, cell + 2.2, cell + 2.2);
    g.fillStyle = C.floor;
    for (let i = 0; i < ix.length; i++) g.fillRect(px(ix[i] * base.cell_cm), py((iy[i] + 1) * base.cell_cm), cell + 0.6, cell + 0.6);
    g.fillStyle = C.shoalDeep;
    for (let i = 0; i < ix.length; i++) {
      g.globalAlpha = 0.45 + 0.55 * (v[i] / 255);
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
    g.beginPath();
    g.rect(plot.x, plot.y, plot.w, plot.h);
    g.clip();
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
        // strays settle to 0.30, not 0.16: the still keeps the field the rings were picked from (a2a r04: settled frames read as
        // three small rings on a blank plan, unlike the thumbnail)
        let alpha = inPlan ? 0.68 : 0.6 - 0.3 * settle;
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
      card.spots.map((sp, si) => {
        const groups = new Map<string, { x: number; y: number; n: number; mine: boolean; team: boolean }>();
        const { x, y, spot, team } = card.casts;
        for (let i = 0; i < x.length; i++) {
          if (Math.hypot(x[i] - sp.x, y[i] - sp.y) > LOUPE_RADIUS_CM + 50) continue;
          const mine = spot[i] === si;
          const tm = team[i] === 1;
          const key = `${Math.round(x[i] / 20)}|${Math.round(y[i] / 20)}|${mine ? 1 : 0}|${tm ? 1 : 0}`;
          const g = groups.get(key);
          if (g) g.n += 1;
          else groups.set(key, { x: x[i], y: y[i], n: 1, mine, team: tm });
        }
        return Array.from(groups.values()).sort((a, b) => Number(a.mine) - Number(b.mine));
      }),
    [card],
  );
  const loupeCells = useMemo(
    () =>
      card.spots.map((sp) => {
        const out: [number, number][] = [];
        const { ix, iy } = base.cells;
        const c = base.cell_cm;
        for (let i = 0; i < ix.length; i++) {
          if (Math.abs((ix[i] + 0.5) * c - sp.x) <= LOUPE_RADIUS_CM + c && Math.abs((iy[i] + 0.5) * c - sp.y) <= LOUPE_RADIUS_CM + c) out.push([ix[i], iy[i]]);
        }
        return out;
      }),
    [card, base],
  );

  const clockT = Math.min(tMax, (Math.min(elapsed, CLOCK_MS) / CLOCK_MS) * tMax);
  const settled = elapsed >= CLOCK_MS + SETTLE_MS;
  const settleP = easeOutCubic((elapsed - CLOCK_MS) / SETTLE_MS);
  const ringR = Math.max(9, card.plan.radius_m * 100 * s);
  const refWord = card.scope.phase === "post" ? "after the plant" : "after round start";
  const refShort = card.scope.phase === "post" ? "after plant" : "after start";
  const focusShort = card.focus ? card.focus.label.replace(/^Opponent /, "Opp. ") : "";
  // every count carries its denominator ("2 of 21 rds": the overlaid team's rounds; else the plan's own rounds). The chart
  // header names the overlaid team, so no team prefix. A phone's loupe cell is ~110 px wide: a long count drops to a
  // smaller size there and in the wide column (the ledger repeats every "x of n").
  // the plan's own evidence is the number beside each spot (the 10-second test: the decision with ITS sample size); an
  // overlaid opponent's per-spot count lives in the ledger, the chart header and the accessible names
  const soundingFor = (i: number) => `${nf.format(card.spots[i].n_rounds)} of ${nf.format(card.plan.n_rounds)}`;
  // one size per card, set by its longest count (QA round 3: the biggest count must not get the smallest type)
  const anyLong = mode !== "col" && card.spots.some((_, j) => soundingFor(j).length > 7);
  const longCount = (_i: number) => anyLong;

  const areaLabels: AreaLabel[] = [];
  // a landmark label avoids the spot rings when any slot is free (dy 82 is the fallback, taken even if it overlaps): the rings are the answer
  const ringBoxes: Box[] = card.spots.map((sp) => {
    const r = ringR + 6;
    return { x0: px(sp.x) - r, y0: py(sp.y) - r, x1: px(sp.x) + r, y1: py(sp.y) + r };
  });
  for (const a of base.plant_areas) {
    const x = px(a.x);
    for (const dy of [34, -26, 58, -50, 82]) {
      const y = py(a.y) + dy;
      const box = { x0: x - 62, y0: y - 18, x1: x + 62, y1: y + 6 };
      if (dy === 82 || (!areaLabels.some((o) => hit(o.box, box)) && !ringBoxes.some((r) => hit(r, box)))) {
        areaLabels.push({ id: a.id, x, y, ay: py(a.y), box });
        break;
      }
    }
  }
  // the HTML controls laid over the plate (Replay top-left, zoom top-right of the map area) are obstacles too: a pin
  // under a button cannot be read or clicked
  const barMin = size.w < 640 ? 40 : 70; // px; a phone gets the shorter bar so it fits beside the area labels
  const barM = s * 1000 >= barMin ? 10 : s * 2000 >= barMin ? 20 : 50;
  const barPx = barM * 100 * s;
  const barX = size.w < 640 ? 24 : size.w - loupeW - 34 - barPx;
  const barY = size.h - keyH - bandH - 22;
  // the scale bar (with its "0" and "N m" above it) is an obstacle like the controls
  const controlBoxes: Box[] = [{ x0: 18, y0: 68, x1: 280, y1: 122 }, { x0: barX - 6, y0: barY - 30, x1: barX + barPx + 6, y1: barY + 8 }];
  if (size.w >= 640) {
    const zx1 = size.w - loupeW - 22;
    const zy0 = size.w < 900 ? 80 : 22;
    controlBoxes.push({ x0: zx1 - 52, y0: zy0, x1: zx1 + 4, y1: zy0 + 150 });
  }
  // ---- the plate's title cartouche (a2a r04: a crop of the plate carried no scope, decision, evidence or provenance).
  // Line 1: map · ability · side · phase · provenance, in the short form when the long one would reach the zoom buttons.
  const scopeRoom = (size.w >= 640 ? size.w - loupeW - 74 : size.w) - 42; // left of the zoom buttons and the close-ups
  // four-digit counts need the room: the opponent clause takes its short form before it can reach the zoom buttons
  const focusLong = card.focus ? `· ${focusShort} used them in ${card.focus.m_rounds} of ${card.focus.n_rounds} rds` : "";
  const { scopeLine, decisionHead, decisionSub } = plateTitle(card, provenance ?? null, size.w, scopeRoom);
  const castPts = useMemo(() => {
    const { x, y } = card.casts;
    const pts: { x: number; y: number }[] = [];
    for (let j = 0; j < x.length; j++) pts.push({ x: px(x[j]), y: py(y[j]) });
    return pts;
  }, [card, px, py]);
  const showSoundings = mode !== "row"; // a phone's loupe row already prints each spot's count; the map keeps the numbered pins
  // placement depends on geometry only (never on the reveal clock), so it is computed once per scope/size/zoom, not per frame
  const obstacleKey = [...areaLabels.map((a) => a.box), ...controlBoxes].map((b) => `${Math.round(b.x0)},${Math.round(b.y0)},${Math.round(b.x1)},${Math.round(b.y1)}`).join(";");
  const pins = useMemo(
    () =>
      placePins(
        card.spots.map((sp) => ({ x: px(sp.x), y: py(sp.y) })),
        card.spots.map((_, i) => (showSoundings ? soundingFor(i).length * 10.5 + 52 : 0)),
        ringR,
        { x0: 18, y0: top - 8, x1: size.w - loupeW - 14, y1: size.h - keyH - bandH - 14 },
        [...areaLabels.map((a) => a.box), ...controlBoxes],
        castPts,
      ),
    // obstacleKey stands for the area-label and control boxes (fresh arrays each render)
    [card, px, py, ringR, showSoundings, top, size.w, size.h, loupeW, keyH, bandH, obstacleKey, castPts],
  );

  const areaShown = yieldAreaLabels(
    areaLabels,
    pins,
    card.spots.map((sp) => ({ x: px(sp.x), y: py(sp.y) })),
    card.spots.map((_, i) => (showSoundings ? soundingFor(i).length * 10.5 + 52 : 0)),
    ringR,
    { x0: 18, y0: top - 8, x1: size.w - loupeW - 14, y1: size.h - keyH - bandH - 14 },
    [{ x0: barX - 6, y0: barY - 30, x1: barX + barPx + 6, y1: barY + 8 }],
  );

  // loupe slots: a margin column (wide) or a row under the map (narrow)
  const slotTop = top + 18;
  const slotH = K ? (size.h - keyH - 20 - slotTop) / K : 0;
  const Rw = Math.max(34, Math.min(74, slotH / 2 - 10, (loupeW - 134) / 2));
  const Rc = Math.max(28, Math.min(64, (slotH - 92) / 2, loupeW / 2 - 14)); // room for the pin badge above + 2 text lines below (aim is in the ledger)
  const loupeAt = (i: number) =>
    mode === "wide" && wideL
      ? { cx: size.w - 24 - Rw, cy: slotTop + slotH * (i + 0.5), R: Rw, below: false }
      : wideL
        ? { cx: size.w - 12 - loupeW / 2, cy: slotTop + slotH * i + Rc + 22, R: Rc, below: true }
        : { cx: 20 + ((size.w - 40) / Math.max(1, K)) * (i + 0.5), cy: size.h - keyH - bandH + 24 + 6 + Rn, R: Rn, below: true };
  const loupeEnd = CLOCK_MS + SETTLE_MS * 0.55 + (K - 1) * 160 + LOUPE_MS;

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
      {stamp && (
        <div className="chart-stamp" aria-hidden="true">
          {stamp}
        </div>
      )}
      <canvas ref={baseCanvas} className="layer" style={{ width: size.w, height: size.h }} aria-hidden="true" />
      <canvas ref={castCanvas} className="layer" style={{ width: size.w, height: size.h }} aria-hidden="true" />
      <svg
        className="layer overlay"
        width={size.w}
        height={size.h}
        role="group"
        aria-label={`Chart of ${card.scope.map}: ${nf.format(card.n_casts)} cast origins and ${
          card.mode === "scout" ? `${card.spots.length} of our spots` : card.mode === "habit" ? `${card.spots.length} of their spots` : `${card.spots.length} spots to clear`
        }`}
      >
        <defs>
          <clipPath id="plotclip">
            <rect x={plot.x} y={plot.y} width={plot.w} height={plot.h} />
          </clipPath>
          <filter id="ink" x="-20%" y="-20%" width="140%" height="140%">
            <feTurbulence type="fractalNoise" baseFrequency="1.6" numOctaves="1" seed="7" result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale="1.1" />
          </filter>
          {/* a paper slip under each pin's sounding, sized to the text's own box: map marks never show through it */}
          <filter id="plate" x="-0.05" y="-0.14" width="1.1" height="1.28">
            <feFlood floodColor="#F6F1E3" floodOpacity="0.92" />
            <feComposite in="SourceGraphic" operator="over" />
          </filter>
          {card.spots.map((sp, i) => {
            const L = loupeAt(i);
            return (
              <clipPath id={`lp${i}`} key={`c${sp.rank}`}>
                <circle cx={L.cx} cy={L.cy} r={L.R} />
              </clipPath>
            );
          })}
        </defs>
        <rect x={8} y={8} width={size.w - 16} height={size.h - 16} fill="none" stroke={C.ink} strokeWidth={1.4} />
        <rect x={13} y={13} width={size.w - 26} height={size.h - 26} fill="none" stroke={C.rule} strokeWidth={0.8} />
        {loupeW > 0 && <line x1={size.w - loupeW} y1={top - 6} x2={size.w - loupeW} y2={size.h - keyH - 16} stroke={C.rule} strokeWidth={0.8} strokeDasharray="2 4" />}

        <g clipPath="url(#plotclip)">
        {/* aim wedges: measured aim spread at the spot (a heading, not a landing) */}
        {card.spots.map((sp) => {
          if (sp.heading_deg == null || sp.aim_spread_deg == null || active !== sp.rank) return null;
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
            <g key={`w${sp.rank}`} className="wedge" style={{ opacity: settleP > 0.35 ? 0.85 : 0 }}>
              <path d={`M${cx},${cy} L${ax},${ay} A${L},${L} 0 0 0 ${bx},${by} Z`} fill={C.ink} fillOpacity={0.05} />
              <line x1={cx} y1={cy} x2={ax} y2={ay} stroke={C.ink} strokeWidth={0.9} strokeDasharray="3 4" />
              <line x1={cx} y1={cy} x2={bx} y2={by} stroke={C.ink} strokeWidth={0.9} strokeDasharray="3 4" />
              <line x1={cx} y1={cy} x2={hx} y2={hy} stroke={C.ink} strokeWidth={1.2} strokeDasharray="8 4" />
            </g>
          );
        })}

        {/* data-derived landmarks: groups of spike plants, numbered by plant count (no site letters are guessed);
            drawn over the wedges, nudged apart when two groups sit close */}
        {/* pin leaders run under the landmark labels: where a leader has to cross one, it passes behind the label's paper
            halo instead of striking through the words (the badge and its label stay on top, in the spot group) */}
        {card.spots.map((sp, i) => {
          const cx = px(sp.x);
          const cy = py(sp.y);
          const pl = pins[i];
          const len = Math.hypot(pl.dx, pl.dy) || 1;
          const pinP = reduced ? 1 : easeOutBack((elapsed - CLOCK_MS - 260 - i * 140) / 420);
          const dim = active != null && active !== sp.rank;
          return (
            <line
              key={`ld${sp.rank}`}
              x1={cx + (pl.dx / len) * ringR}
              y1={cy + (pl.dy / len) * ringR}
              x2={cx + pl.dx}
              y2={cy + pl.dy}
              stroke={C.after}
              strokeWidth={1.2}
              style={{ opacity: clamp01(pinP) * (dim ? 0.4 : 1) }}
              pointerEvents="none"
            />
          );
        })}

        {areaShown.map((a) => (
          <text key={`pa${a.id}`} className="area-label" x={a.x} y={a.y} textAnchor="middle">
            plant area {a.id}
          </text>
        ))}

        </g>
        {/* leaders: drawn once during the reveal, then gone (no permanent wiring across the map); drawn under the
            spots and every loupe, and the pin labels and close-up text carry a paper halo, so a line passes behind
            the text instead of over it */}
        {!reduced &&
          card.spots.map((sp, i) => {
            const { cx: lx, cy: ly, R, below } = loupeAt(i);
            const p = easeOutCubic((elapsed - CLOCK_MS - SETTLE_MS * 0.55 - i * 160) / LOUPE_MS);
            const after = elapsed - loupeEnd;
            const leadOp = after < 0 ? 0.55 : Math.max(0, 0.55 * (1 - after / 500)); // none once settled: number + highlight link ring and loupe
            if (p <= 0 || leadOp <= 0) return null;
            const mx = px(sp.x);
            const my = py(sp.y);
            const dx = lx - mx;
            const dy = ly - my;
            const d = Math.hypot(dx, dy) || 1;
            const sx = mx + (dx / d) * ringR;
            const sy = my + (dy / d) * ringR;
            let ex = lx - (dx / d) * (R + 4);
            let ey = ly - (dy / d) * (R + 4);
            // side-by-side close-ups: their text sits left of each circle, so the leader stops at the column edge, aimed
            // at its close-up (the numbered badges finish the link) instead of running through the text
            const colX = size.w - loupeW - 6;
            if (loupeW > 0 && !below && sx < colX && ex > colX) {
              ey = sy + ((ey - sy) * (colX - sx)) / (ex - sx);
              ex = colX;
            }
            const lead = Math.hypot(ex - sx, ey - sy);
            return (
              <line
                key={`ld${sp.rank}`}
                x1={sx}
                y1={sy}
                x2={ex}
                y2={ey}
                stroke={C.after}
                strokeWidth={1.1}
                strokeDasharray={lead}
                strokeDashoffset={lead * (1 - p)}
                opacity={active != null && active !== sp.rank ? leadOp * 0.5 : leadOp}
              />
            );
          })}

        <g clipPath="url(#plotclip)">
        {/* habit view: the league's usual spots (forced to the team's K) as dashed blue rings, so a coach sees where the
            team differs; a red ring with no blue dash around it is the team's own spot */}
        {card.mode === "habit" &&
          (card.habit?.league_spots ?? []).map((ls, i) => {
            const op = reduced ? 1 : clamp01((elapsed - CLOCK_MS - i * 140) / (SETTLE_MS - 280));
            return (
              <circle
                key={`l${ls.rank}`}
                className="league-ring"
                cx={px(ls.x)}
                cy={py(ls.y)}
                r={ringR + 5}
                fill="none"
                stroke={C.before}
                strokeWidth={1.6}
                strokeDasharray="4 3"
                style={{ opacity: op * (active != null ? 0.5 : 1) }}
              >
                <title>{`League's usual spot ${ls.rank + 1}: ${ls.n_rounds} rounds of other teams`}</title>
              </circle>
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
          if (view.k > 1 && !inPlot(cx, cy)) return null;
          return (
            <g
              key={`s${sp.rank}`}
              data-spot={sp.rank}
              tabIndex={0}
              role="button"
              aria-pressed={selected === sp.rank}
              aria-label={`${sp.rank + 1}${showSoundings ? ` ${soundingFor(i)} rds` : ""}. Spot ${sp.rank + 1}: origin in ${sp.n_rounds} rounds across ${sp.n_series} series${card.focus ? `; ${card.focus.label} used it in ${card.focus.per_spot[i]} of its ${card.focus.n_rounds} rounds` : ""}`}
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
              {selected === sp.rank && <circle cx={cx} cy={cy} r={ringR + 6} fill="none" stroke={C.after} strokeWidth={1.2} strokeDasharray="2 3" />}
              {/* a paper halo under the ring keeps it legible on the darker silhouette and dense casts */}
              <circle
                cx={cx}
                cy={cy}
                r={ringR}
                className="ring-halo"
                fill="none"
                stroke="#F6F1E3"
                strokeOpacity={0.85}
                strokeWidth={on ? 7.6 : 6.6}
                strokeDasharray={circ}
                strokeDashoffset={circ * (1 - clamp01(local))}
                pointerEvents="none"
              />
              <circle
                className="spot-ring"
                cx={cx}
                cy={cy}
                r={ringR}
                fill={C.after}
                fillOpacity={0.1 * clamp01(local)}
                stroke={C.after}
                strokeWidth={on ? 4.4 : 3.4}
                strokeDasharray={circ}
                strokeDashoffset={circ * (1 - clamp01(local))}
                transform={`rotate(-90 ${cx} ${cy})`}
                filter="url(#ink)"
              />
              {/* lock-on: while the ring draws, a wide circle contracts onto it, so the eye finds each spot as it is picked
                  (only while the reveal animates: Replay or a scope change; never with reduced motion; over by
                  CLOCK_MS + 280 + LOCK_MS = 2.52 s, well before REVEAL_MS) */}
              {!reduced && lockOn(elapsed - CLOCK_MS - i * 140) && (
                <circle
                  cx={cx}
                  cy={cy}
                  r={ringR * lockOn(elapsed - CLOCK_MS - i * 140)!.scale}
                  fill="none"
                  stroke={C.after}
                  strokeWidth={2}
                  opacity={lockOn(elapsed - CLOCK_MS - i * 140)!.opacity}
                  pointerEvents="none"
                />
              )}
              {local > 0.9 && (
                <g stroke={C.after} strokeWidth={1.2}>
                  <line x1={cx - 5} y1={cy} x2={cx + 5} y2={cy} />
                  <line x1={cx} y1={cy - 5} x2={cx} y2={cy + 5} />
                </g>
              )}
              <g style={{ opacity: clamp01(pinP) }} transform={`translate(${cx + pl.dx} ${cy + pl.dy}) scale(${Math.max(0.01, pinP)})`}>
                <circle className="pin-badge" r={15} fill={C.after} />
                {/* WCAG 2.5.3 (label in name): axe joins sibling elements with no separator and trims each, so the spaces
                    between the visible words are text nodes at the level where the elements meet (SVG never paints them) */}
                <text className="pin-num" textAnchor="middle" dy="0.36em" fill="#FBF7EC">
                  {sp.rank + 1}
                </text>
                {showSoundings && " "}
                {showSoundings && (
                  <text className="sounding" x={pl.left ? -23 : 23} textAnchor={pl.left ? "end" : "start"} dy="0.34em" fill={C.ink} filter="url(#plate)">
                    {soundingFor(i)} <tspan className="sounding-unit">rds</tspan>
                  </text>
                )}
              </g>
            </g>
          );
        })}

        </g>
        {/* loupes ("walk-up cards"): 6 m radius around each spot: the walkable footprint (observed positions, walls are
            what is left), the real casts sized by how many stack on one position, the measured aim fan, the 2.5 m ring */}
        {card.spots.map((sp, i) => {
          const { cx: lx, cy: ly, R, below } = loupeAt(i);
          const p = reduced ? 1 : easeOutCubic((elapsed - CLOCK_MS - SETTLE_MS * 0.55 - i * 160) / LOUPE_MS);
          if (p <= 0) return null;
          const k = (R * 0.94) / LOUPE_RADIUS_CM;
          const on = active === sp.rank;
          const pinned = selected === sp.rank;
          const heading = sp.heading_deg != null && sp.aim_spread_deg != null ? (sp.heading_deg * Math.PI) / 180 : null;
          const w = sp.aim_spread_deg != null ? (Math.min(sp.aim_spread_deg, 60) * Math.PI) / 180 : 0;
          const L = R * 0.92;
          const cell = base.cell_cm * k;
          // "50% in 10-14 s" = the middle half of this spot's throws; a narrow row cell (phone) has no room for the prefix,
          // and the strip caption says what the range means
          const cellW = mode === "row" ? (size.w - 40) / Math.max(1, K) : loupeW;
          const timeShort = sp.t_q1 != null && sp.t_q3 != null ? `${cellW < 150 ? "" : "50% in "}${halfRange(sp.t_q1, sp.t_q3)} s` : "";
          const timeTxt = timeShort ? `${timeShort} ${refShort}` : "";
          // the column layout has no strip caption, so its time line carries its own reference ("after plant")
          const timeBelow = wideL && timeShort ? timeTxt : timeShort;
          // a spread that rounds to 0° reads as "<1°" (a "±0°" looked like a bug)
          const deg = (d: number) => (d < 0.5 ? "<1°" : `±${d.toFixed(0)}°`);
          const aimTxt =
            sp.aim_spread_deg != null ? `${sp.lineup ? "lineup" : "aim"} ${deg(sp.aim_spread_deg)}` : sp.lineup ? "lineup" : `spread ${sp.spread_m?.toFixed(1)} m`;
          // the accessible name starts with the visible words in DOM order (WCAG 2.5.3); the spaces between them are text
          // nodes where the elements meet (see the pin above)
          // a stack of 20+ casts on one point is counted beside its ring; the count leads the accessible name (DOM order)
          let stack: (typeof loupeCasts)[number][number] | null = null;
          for (const g of loupeCasts[i]) if (!stack || g.n > stack.n) stack = g;
          if (stack && stack.n < 20) stack = null;
          const stackTxt = stack ? `×${nf.format(stack.n)}` : "";
          const countTxt = mode === "row" && soundingFor(i).length * 8 + 24 > cellW ? nf.format(sp.n_rounds) : soundingFor(i);
          const shownTxt = (below ? [`${countTxt} rds`, timeBelow, !wideL && rowAim ? aimTxt : ""] : [`${countTxt} rds`, timeShort, timeShort ? refShort : "", aimTxt]).filter(Boolean).join(" ");
          return (
            <g
              key={`l${sp.rank}`}
              className={`loupe${on ? " is-active" : ""}`}
              style={{ opacity: active != null && !on ? 0.5 : p }}
              tabIndex={0}
              role="button"
              aria-pressed={pinned}
              aria-label={`${stackTxt ? `${stackTxt} ` : ""}${sp.rank + 1} ${shownTxt}. Spot ${sp.rank + 1} close-up${card.focus ? `: ${card.focus.label} used it in ${card.focus.per_spot[i]} of its ${card.focus.n_rounds} rounds` : ""}${timeTxt ? `, ${timeTxt}` : ""}${stack ? `; ${stackTxt}: ${nf.format(stack.n)} casts share one point` : ""}`}
              onPointerEnter={() => onHover(sp.rank)}
              onPointerLeave={() => onHover(null)}
              onFocus={() => onHover(sp.rank)}
              onBlur={() => onHover(null)}
              onClick={() => onSelect(sp.rank)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(sp.rank);
                }
              }}
            >
              <g transform={`translate(${lx} ${ly}) scale(${0.6 + 0.4 * p}) translate(${-lx} ${-ly})`}>
                <circle cx={lx} cy={ly} r={R} fill="#CFC7AE" />
                <g clipPath={`url(#lp${i})`}>
                  {loupeCells[i].map(([cix, ciy]) => (
                    <rect key={`${cix},${ciy}`} x={lx + (cix * base.cell_cm - sp.x) * k} y={ly - ((ciy + 1) * base.cell_cm - sp.y) * k} width={cell + 0.6} height={cell + 0.6} fill="#F1EDDF" />
                  ))}
                  {heading != null && (
                    <path
                      d={`M${lx},${ly} L${lx + Math.cos(heading - w) * L},${ly - Math.sin(heading - w) * L} A${L},${L} 0 0 0 ${lx + Math.cos(heading + w) * L},${ly - Math.sin(heading + w) * L} Z`}
                      fill={C.ink}
                      fillOpacity={0.07}
                      stroke={C.ink}
                      strokeWidth={0.9}
                      strokeDasharray="3 3"
                    />
                  )}
                  {loupeCasts[i].map((g, gi) => {
                    const full = (g.mine ? 2.4 : 2) * Math.sqrt(g.n);
                    const r = Math.min(R * 0.13, full);
                    const gx = lx + (g.x - sp.x) * k;
                    const gy = ly - (g.y - sp.y) * k;
                    return (
                      <g key={gi}>
                        <circle
                          cx={gx}
                          cy={gy}
                          r={r}
                          fill={g.mine ? C.before : "#7D8E99"}
                          fillOpacity={g.mine ? 0.55 : 0.3}
                          stroke={card.focus && g.team ? C.ink : "none"}
                          strokeWidth={card.focus && g.team ? 1.2 : 0}
                        />
                        {/* a capped dot hides how many casts share the point: a thin ring marks the stack (QA round 3) */}
                        {full > r && <circle cx={gx} cy={gy} r={r + 3.5} fill="none" stroke={g.mine ? C.before : "#7D8E99"} strokeOpacity={0.7} strokeWidth={1.1} />}
                      </g>
                    );
                  })}
                  {stack && (
                    <text className="loupe-stack" x={lx + (stack.x - sp.x) * k + Math.min(R * 0.13, 2.4 * Math.sqrt(stack.n)) + 7} y={ly - (stack.y - sp.y) * k + 4}>
                      {stackTxt}
                    </text>
                  )}
                  <circle cx={lx} cy={ly} r={card.plan.radius_m * 100 * k} fill="none" stroke={C.after} strokeWidth={2.4} filter="url(#ink)" />
                </g>
                {stack && " "}
                <circle className="loupe-frame" cx={lx} cy={ly} r={R} fill="none" stroke={C.ink} strokeWidth={on || pinned ? 2.2 : 1.4} />
                <circle className="loupe-halo" cx={lx} cy={ly} r={R + 4} fill="none" stroke={pinned ? C.after : C.rule} strokeWidth={pinned ? 1.4 : 0.8} strokeDasharray={pinned ? "2 3" : undefined} />
                <circle cx={lx - R * 0.72} cy={ly - R * 0.72} r={14} fill={C.after} />
                <text x={lx - R * 0.72} y={ly - R * 0.72} dy="0.36em" textAnchor="middle" className="pin-num" fill="#FBF7EC">
                  {sp.rank + 1}
                </text>
              </g>{" "}
              {below ? (
                <g className="loupe-text" transform={`translate(${lx} ${ly + R + 26})`}>
                  <text className={`loupe-n${longCount(i) ? " is-long" : ""}`} textAnchor="middle">
                    {countTxt} <tspan className="sounding-unit">rds</tspan>
                  </text>{" "}
                  <text className={`loupe-meta${mode === "col" && timeBelow.length > 24 ? " is-long" : ""}`} textAnchor="middle" y={22}>
                    {timeBelow}
                  </text>
                  {!wideL && rowAim && " "}
                  {!wideL && rowAim && (
                    <text className="loupe-meta" textAnchor="middle" y={44}>
                      {aimTxt}
                    </text>
                  )}
                </g>
              ) : (
                <g className="loupe-text" transform={`translate(${lx - R - 16} ${ly})`}>
                  <text className={`loupe-n${longCount(i) ? " is-long" : ""}`} textAnchor="end" y={-14}>
                    {countTxt} <tspan className="sounding-unit">rds</tspan>
                  </text>{" "}
                  <text className="loupe-meta" textAnchor="end" y={12}>
                    {timeShort}
                  </text>{" "}
                  <text className="loupe-meta" textAnchor="end" y={34}>
                    {timeShort ? refShort : ""}
                  </text>{" "}
                  <text className="loupe-meta" textAnchor="end" y={56}>
                    {aimTxt}
                  </text>
                </g>
              )}
            </g>
          );
        })}
        {K > 0 && (
          <text
            className="loupe-cap"
            x={wideL ? size.w - 24 : size.w / 2}
            y={wideL ? slotTop - 12 : size.h - keyH - bandH + 18}
            textAnchor={wideL ? "end" : "middle"}
            style={{ opacity: reduced ? 1 : clamp01((elapsed - CLOCK_MS - SETTLE_MS * 0.55) / LOUPE_MS) }}
          >
            {mode === "wide"
              ? "close-ups: 6 m radius · pale = walkable"
              : wideL
                ? "close-ups · 6 m radius"
                : size.w < 640
                  ? `times: middle half of casts, s ${refShort}`
                  : `close-ups 6 m · times = middle 50% of casts, s ${refShort}`}
          </text>
        )}

        {/* plant clock / settled header */}
        <g transform={`translate(30 52)`}>
          {/* below 768 px the synthetic stamp is set into the top frame line, so the scope line sits just under it */}
          <text className="plate-scope" y={size.w < 768 ? -20 : -27}>
            {scopeLine}
          </text>
          {!settled ? (
            <text className="clock-t">
              +{clockT.toFixed(0)} s{clockT >= tMax ? " or later" : ""} <tspan className="clock-sub">{refWord}</tspan>
            </text>
          ) : card.focus ? (
            <text className="clock-t settled">
              {card.mode !== "scout" && card.mode !== "habit" ? decisionHead : "League spots"} <tspan className="clock-sub">
                {size.w < 900 || decisionHead.length * 12 + focusLong.length * 8.4 > scopeRoom ? `· ${focusShort}: ${card.focus.m_rounds} of ${card.focus.n_rounds} rds` : focusLong}
              </tspan>
            </text>
          ) : card.mode !== "scout" && card.mode !== "habit" ? (
            <text className="clock-t settled plate-decision">
              {decisionHead} <tspan className={`clock-sub${card.floorView ? " is-withheld" : ""}`}>{decisionSub}</tspan>
            </text>
          ) : (
            <text className="clock-t settled">
              {nf.format(card.n_casts)} casts <tspan className="clock-sub">· {nf.format(card.plan.n_series)} series · {card.mode === "scout" ? `${card.scout?.team ?? "our team"} only` : card.mode === "habit" ? `${card.habit?.team.label ?? "one team"} only` : "every team"}</tspan>
            </text>
          )}
        </g>

        {/* key strip + scale bar */}
        {keyH > 0 && (
          <g className="keystrip" transform={`translate(30 ${size.h - 30})`}>
            <circle cx={5} cy={-5} r={4.5} fill={C.before} />
            <text x={16}>where the caster stood</text>
            <circle cx={214} cy={-5} r={7} fill="none" stroke={C.after} strokeWidth={2.2} />
            <text x={228}>{card.mode === "scout" ? "our spot" : card.mode === "habit" ? "their spot" : card.scope.kind === "placed" ? "usual spot" : "spot to clear"}, {card.plan.radius_m} m</text>
            <path d="M398,0 L408,-12 M398,0 L414,-4" stroke={C.ink} strokeDasharray="2 2" />
            <text x={420}>aim spread</text>
            <text x={520} className="kx">×</text>
            <text x={534}>spike plants</text>
            {card.mode === "habit" && (
              <>
                <circle cx={keyTwo ? 9 : 676} cy={keyTwo ? -29 : -5} r={8} fill="none" stroke={C.before} strokeWidth={1.6} strokeDasharray="4 3" />
                <text x={keyTwo ? 24 : 690} y={keyTwo ? -24 : 0}>
                  league&rsquo;s usual spot
                </text>
              </>
            )}
            {card.focus && (
              <>
                <circle cx={keyTwo ? 5 : 672} cy={keyTwo ? -29 : -5} r={5.5} fill={C.before} fillOpacity={0.6} stroke={C.ink} strokeWidth={1.3} />
                <text x={keyTwo ? 16 : 684} y={keyTwo ? -24 : 0}>
                  {card.focus.label}&rsquo;s casts
                </text>
              </>
            )}
          </g>
        )}
        <g
          transform={`translate(${barX} ${barY})`}
          className="scale"
        >
          <rect width={barPx / 2} height={5} fill={C.ink} />
          <rect x={barPx / 2} width={barPx / 2} height={5} fill="none" stroke={C.ink} strokeWidth={1} />
          {barPx >= 70 && <text x={0} y={-8}>0</text>}
          <text x={barPx} y={-8} textAnchor="end">
            {barM} m
          </text>
        </g>
      </svg>

      <div className="zoom" role="group" aria-label="Zoom (or ctrl/cmd + scroll)" style={{ right: loupeW + 26, top: size.w < 900 ? 84 : undefined, display: size.w < 640 ? "none" : undefined }}>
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
