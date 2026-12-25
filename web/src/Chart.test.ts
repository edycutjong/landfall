import { describe, expect, it } from "vitest";
import { placePins, segHitsCircle } from "./Chart";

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
