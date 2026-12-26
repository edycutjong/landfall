import { describe, expect, it } from "vitest";
import { placePins, segHitsBox, segHitsCircle, yieldAreaLabels } from "./Chart";

type B = { x0: number; y0: number; x1: number; y1: number };
const boxOf = (c: { x: number; y: number }, p: { dx: number; dy: number; left: boolean }, w: number): B => {
  const px0 = c.x + p.dx;
  return p.left
    ? { x0: px0 - 16 - w, y0: c.y + p.dy - 16, x1: px0 + 16, y1: c.y + p.dy + 16 }
    : { x0: px0 - 16, y0: c.y + p.dy - 16, x1: px0 + 16 + w, y1: c.y + p.dy + 16 };
};
const overlaps = (a: B, b: B) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

describe("placePins", () => {
  // three spots ~5 m apart on a narrow chart (the 1280 px and 768 px layouts that printed "633 rounds" in QA round 3)
  const cases = [
    { name: "tight triangle", centres: [{ x: 300, y: 300 }, { x: 330, y: 312 }, { x: 314, y: 340 }], frame: { x0: 18, y0: 66, x1: 560, y1: 520 } },
    { name: "tight row near the right edge", centres: [{ x: 470, y: 250 }, { x: 500, y: 252 }, { x: 485, y: 280 }], frame: { x0: 18, y0: 66, x1: 560, y1: 420 } },
  ];
  for (const c of cases) {
    it(`keeps labels apart and leaders off other rings: ${c.name}`, () => {
      const w = [94, 94, 94];
      const ringR = 12;
      const out = placePins(c.centres, w, ringR, c.frame);
      const boxes = out.map((p, i) => boxOf(c.centres[i], p, w[i]));
      for (let i = 0; i < boxes.length; i++) {
        const b = boxes[i];
        expect(b.x0 >= c.frame.x0 && b.x1 <= c.frame.x1 && b.y0 >= c.frame.y0 && b.y1 <= c.frame.y1).toBe(true);
        for (let j = i + 1; j < boxes.length; j++) expect(overlaps(b, boxes[j])).toBe(false);
        c.centres.forEach((o, j) => {
          if (j !== i) expect(segHitsCircle(c.centres[i].x, c.centres[i].y, c.centres[i].x + out[i].dx, c.centres[i].y + out[i].dy, o.x, o.y, ringR + 3)).toBe(false);
        });
      }
    });
  }
});

describe("segHitsBox", () => {
  const b = { x0: 10, y0: 10, x1: 20, y1: 20 };
  it("finds a crossing, a segment inside, and a miss", () => {
    expect(segHitsBox(0, 15, 30, 15, b)).toBe(true);
    expect(segHitsBox(12, 12, 18, 18, b)).toBe(true);
    expect(segHitsBox(0, 0, 30, 5, b)).toBe(false);
    expect(segHitsBox(25, 0, 25, 30, b)).toBe(false);
  });
});

describe("placePins (P4: data, controls and leaders)", () => {
  const frame = { x0: 18, y0: 66, x1: 760, y1: 620 };
  const ringR = 12;
  const inBox = (p: { x: number; y: number }, b: B) => p.x > b.x0 && p.x < b.x1 && p.y > b.y0 && p.y < b.y1;

  it("keeps a label off a dense cluster of cast points when a clear side exists", () => {
    const c = { x: 400, y: 340 };
    // a thick cloud up-left and up-right of the spot (where the first candidates sit), nothing below it
    const pts: { x: number; y: number }[] = [];
    for (let x = 180; x <= 640; x += 8) for (let y = 200; y <= 330; y += 8) pts.push({ x, y });
    const [p] = placePins([c], [180], ringR, frame, [], pts);
    const box = boxOf(c, p, 180);
    expect(pts.filter((q) => inBox(q, box)).length).toBe(0);
  });

  it("never parks a pin under an HTML control laid over the chart (the Replay button)", () => {
    const c = { x: 120, y: 150 };
    const replay = { x0: 18, y0: 68, x1: 280, y1: 122 };
    const [p] = placePins([c], [160], ringR, frame, [replay]);
    expect(overlaps(boxOf(c, p, 160), replay)).toBe(false);
  });

  it("does not run a leader through a label already placed (an area label)", () => {
    const c = { x: 400, y: 300 };
    const area = { x0: 300, y0: 230, x1: 420, y1: 262 }; // sits where the first (up-left) candidate's leader would pass
    const [p] = placePins([c], [120], ringR, frame, [area]);
    const L = Math.hypot(p.dx, p.dy);
    expect(segHitsBox(c.x + (p.dx / L) * ringR, c.y + (p.dy / L) * ringR, c.x + p.dx, c.y + p.dy, area)).toBe(false);
  });

  it("keeps a later label off an earlier pin's leader", () => {
    const centres = [{ x: 380, y: 300 }, { x: 420, y: 330 }, { x: 395, y: 360 }];
    const w = [200, 200, 200];
    const out = placePins(centres, w, ringR, frame);
    out.forEach((p, i) => {
      const box = boxOf(centres[i], p, w[i]);
      out.forEach((q, j) => {
        if (j >= i) return;
        const L = Math.hypot(q.dx, q.dy);
        const c = centres[j];
        expect(segHitsBox(c.x + (q.dx / L) * ringR, c.y + (q.dy / L) * ringR, c.x + q.dx, c.y + q.dy, box)).toBe(false);
      });
    });
  });
});

describe("landmark labels yield to the pins", () => {
  const frame = { x0: 0, y0: 0, x1: 800, y1: 800 };
  const label = (id: number, x: number, ay: number, dy = 34) => ({ id, x, y: ay + dy, ay, box: { x0: x - 62, y0: ay + dy - 18, x1: x + 62, y1: ay + dy + 6 } });
  it("moves a label that a pin leader runs through, and keeps one nothing touches", () => {
    // spot at (400,400); its pin goes straight down 120 px, so the leader crosses a label centred under the spot
    const pins = [{ dx: 0, dy: 120, left: false }];
    const struck = label(1, 400, 420, 34); // box y 436-460, x 338-462: on the leader's path (x = 400)
    const clear = label(2, 100, 100);
    const out = yieldAreaLabels([struck, clear], pins, [{ x: 400, y: 400 }], [80], 12, frame);
    expect(out[1]).toEqual(clear);
    const b = out[0].box;
    expect(segHitsBox(400, 412, 400, 505, b)).toBe(false);
    expect(Math.abs(out[0].x - 400) + Math.abs(out[0].y - 454)).toBeGreaterThan(0);
  });
  it("leaves the label in place when no slot is free", () => {
    const pins = [{ dx: 0, dy: 120, left: false }];
    const struck = label(1, 400, 420, 34);
    const tiny = { x0: 330, y0: 430, x1: 470, y1: 470 };
    expect(yieldAreaLabels([struck], pins, [{ x: 400, y: 400 }], [80], 12, tiny)[0]).toEqual(struck);
  });
});
