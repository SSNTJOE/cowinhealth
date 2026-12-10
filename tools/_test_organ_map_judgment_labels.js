/**
 * Smoke: organ-map callout text is judgment-driven, not sticker-gated.
 * Mirrors BodyMap.applyBodyOverlays / app.js drawOrgans label rules.
 */
function patternLabel(score, pattern) {
  const n = Number(score);
  const real = Number.isFinite(n) && n >= 1 && n <= 10;
  if (!real) return pattern || "";
  if (n >= 8) return "健康";
  if (n === 5 && (!pattern || pattern === "未定")) return "待觀察";
  return pattern || "";
}

function labelPlans(organs, { scores = {}, patterns = {}, overlays = {}, female = false } = {}) {
  const plans = [];
  for (const org of organs) {
    if (org.femaleOnly && !female) continue;
    const score = scores[org.score];
    const raw = patterns[org.pattern] || "";
    const patternLoc = patternLabel(score, raw);
    const real = Number.isFinite(Number(score)) && Number(score) >= 1 && Number(score) <= 10;
    if (!real && !patternLoc) continue;
    const name = org.name;
    plans.push({
      key: org.key,
      text: patternLoc ? `${name} · ${patternLoc}` : name,
      hasSticker: !!(overlays[org.key]),
    });
  }
  return plans;
}

const organs = [
  { key: "heart", name: "心", score: "heart_score", pattern: "heart_pattern" },
  { key: "lung", name: "肺", score: "lung_score", pattern: "lung_pattern" },
  { key: "liver", name: "肝", score: "liver_score", pattern: "liver_pattern" },
  { key: "uterus", name: "子宮", score: "uterus_score", pattern: "uterus_pattern", femaleOnly: true },
];

// Healthy organs clear overlays → old code: GONE. New: still labeled.
const healthy = labelPlans(organs, {
  scores: { heart_score: 9, lung_score: 8, liver_score: 9 },
  patterns: { heart_pattern: "健康", lung_pattern: "健康", liver_pattern: "健康" },
  overlays: {},
});
if (healthy.length !== 3) throw new Error(`expected 3 healthy labels, got ${healthy.length}`);
if (!healthy.every((p) => p.text.includes("健康") && !p.hasSticker)) {
  throw new Error(`healthy labels wrong: ${JSON.stringify(healthy)}`);
}

// Pathology keeps sticker + judgment.
const hot = labelPlans(organs, {
  scores: { heart_score: 4 },
  patterns: { heart_pattern: "實證熱證" },
  overlays: { heart: "strong-hot.png" },
});
if (hot.length !== 1 || hot[0].text !== "心 · 實證熱證" || !hot[0].hasSticker) {
  throw new Error(`hot label wrong: ${JSON.stringify(hot)}`);
}

// Missing sources → no label (score cards show shoot prompt instead).
const missing = labelPlans(organs, { scores: {}, patterns: {}, overlays: {} });
if (missing.length !== 0) throw new Error(`expected 0 missing labels, got ${missing.length}`);

// en-style localization is upstream; raw zh judgment is what we pass to localize.
const observe = labelPlans(organs, {
  scores: { liver_score: 5 },
  patterns: { liver_pattern: "未定" },
});
if (observe[0].text !== "肝 · 待觀察") throw new Error(`observe wrong: ${JSON.stringify(observe)}`);

console.log("organ-map-judgment-labels ok", {
  healthy: healthy.map((p) => p.text),
  hot: hot.map((p) => p.text),
  observe: observe.map((p) => p.text),
});
