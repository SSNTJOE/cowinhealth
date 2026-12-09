/* Smoke: always-side organ label packing helpers (mirrors app.js). */
function packSideLabelYsPx(items, mapH, gapPx) {
  if (!items.length || mapH < 1) return;
  items.sort((a, b) => a.ay - b.ay);
  const minY = 8;
  const maxY = mapH - 8;
  let prevBottom = -Infinity;
  items.forEach((it) => {
    const h = Math.max(16, it.height || 18);
    let y = (it.ay / 100) * mapH;
    y = Math.max(minY + h / 2, Math.min(maxY - h / 2, y));
    if (y - h / 2 < prevBottom + gapPx) y = prevBottom + gapPx + h / 2;
    it.labelYpx = y;
    prevBottom = y + h / 2;
  });
  for (let i = 1; i < items.length; i += 1) {
    const prev = items[i - 1];
    const cur = items[i];
    const need = prev.labelYpx + (prev.height || 18) / 2 + gapPx + (cur.height || 18) / 2;
    if (cur.labelYpx < need) cur.labelYpx = need;
  }
}

const denseEn = [
  { ay: 31.5, height: 34, text: "Lung · Excess heat" },
  { ay: 35.5, height: 34, text: "Heart · Deficiency heat" },
  { ay: 41.5, height: 34, text: "Liver · Excess cold" },
  { ay: 44.5, height: 48, text: "Gallbladder · Dampness" },
  { ay: 43.5, height: 34, text: "Spleen · Deficiency cold" },
  { ay: 48, height: 34, text: "Stomach · Excess heat" },
].map((d) => ({ ...d, labelYpx: 0 }));

packSideLabelYsPx(denseEn, 520, 6);
for (let i = 1; i < denseEn.length; i += 1) {
  const prev = denseEn[i - 1];
  const cur = denseEn[i];
  const gap =
    cur.labelYpx - cur.height / 2 - (prev.labelYpx + prev.height / 2);
  if (gap < 5.5) {
    throw new Error("en side labels overlap: " + JSON.stringify(denseEn));
  }
}

const denseKo = [
  { ay: 31.5, height: 28, text: "폐 · 실열" },
  { ay: 52, height: 42, text: "대장 · 허열" },
  { ay: 54, height: 28, text: "소장 · 실한" },
  { ay: 61, height: 28, text: "신 · 허한" },
  { ay: 64.5, height: 28, text: "방광 · 습기" },
].map((d) => ({ ...d, labelYpx: 0 }));
packSideLabelYsPx(denseKo, 520, 6);
for (let i = 1; i < denseKo.length; i += 1) {
  const prev = denseKo[i - 1];
  const cur = denseKo[i];
  const gap =
    cur.labelYpx - cur.height / 2 - (prev.labelYpx + prev.height / 2);
  if (gap < 5.5) throw new Error("ko side labels overlap");
}

console.log("organ label always-side helpers ok", {
  enYs: denseEn.map((p) => Math.round(p.labelYpx)),
  koYs: denseKo.map((p) => Math.round(p.labelYpx)),
});
