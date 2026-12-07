/* Quick check: organ-map label overlap + side packing helpers (mirrors app.js). */
function organLabelDefaultBox(ax, ay, text) {
  const charW = /[\u3400-\u9fff]/.test(text) ? 1.35 : 0.72;
  const w = Math.min(42, Math.max(8, text.length * charW + 2));
  const h = 3.6;
  const cx = ax;
  const cy = ay + 5.5;
  return { left: cx - w / 2, right: cx + w / 2, top: cy - h / 2, bottom: cy + h / 2 };
}

function organLabelBoxesOverlap(a, b, pad = 0.8) {
  return !(
    a.right + pad < b.left ||
    b.right + pad < a.left ||
    a.bottom + pad < b.top ||
    b.bottom + pad < a.top
  );
}

function packSideLabelYs(items, labelH, minY, maxY) {
  const gap = labelH + 1.2;
  items.sort((a, b) => a.ay - b.ay);
  let prev = minY - gap;
  items.forEach((it) => {
    let y = Math.max(minY, Math.min(maxY, it.ay));
    if (y < prev + gap) y = prev + gap;
    it.labelY = y;
    prev = y;
  });
  for (let i = items.length - 2; i >= 0; i -= 1) {
    if (items[i].labelY > items[i + 1].labelY - gap) {
      items[i].labelY = Math.max(minY, items[i + 1].labelY - gap);
    }
  }
}

const dense = [
  { ax: 50, ay: 31.5, text: "肺 · 實熱" },
  { ax: 53.5, ay: 35.5, text: "心 · 虛熱" },
  { ax: 44, ay: 41.5, text: "肝 · 實寒" },
  { ax: 41.5, ay: 44.5, text: "膽 · 濕氣" },
  { ax: 56.5, ay: 43.5, text: "脾 · 虛寒" },
  { ax: 60, ay: 48, text: "胃 · 實熱" },
];
const boxes = dense.map((d) => organLabelDefaultBox(d.ax, d.ay, d.text));
let hits = 0;
for (let i = 0; i < boxes.length; i += 1) {
  for (let j = i + 1; j < boxes.length; j += 1) {
    if (organLabelBoxesOverlap(boxes[i], boxes[j])) hits += 1;
  }
}
if (hits < 1) throw new Error("expected dense organ labels to overlap");

const farA = organLabelDefaultBox(50, 18, "肺");
const farB = organLabelDefaultBox(50, 82, "膀胱");
if (organLabelBoxesOverlap(farA, farB)) throw new Error("distant labels should not overlap");

const packed = [
  { ay: 40, labelY: 0 },
  { ay: 42, labelY: 0 },
  { ay: 44, labelY: 0 },
];
packSideLabelYs(packed, 3.8, 8, 92);
for (let i = 1; i < packed.length; i += 1) {
  if (packed[i].labelY - packed[i - 1].labelY < 4.9) {
    throw new Error("side labels not spaced: " + JSON.stringify(packed));
  }
}

console.log("organ label side helpers ok", { denseOverlaps: hits, packedYs: packed.map((p) => p.labelY) });
