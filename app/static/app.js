const mysqlStatus = document.getElementById("mysql-status");
const authCard = document.getElementById("auth-card");
const appCard = document.getElementById("app-card");
const authMsg = document.getElementById("auth-msg");
const profileMsg = document.getElementById("profile-msg");
const camMsg = document.getElementById("cam-msg");
const video = document.getElementById("camera");
const canvas = document.getElementById("snap");
const dailyDialog = document.getElementById("daily-dialog");
const lastShots = { face: null, tongue: null };
let lastFacePreviewUrl = null;
let lastTonguePreviewUrl = null;
/** Matches --align-* on #camera-stage (fractions of the stage). Video, yellow frame, and dim hole share this box. */
const ALIGN_FRAMES = {
  face: { left: 0.275, top: 0.10, width: 0.45, height: 0.80, zoom: 2, yBias: 0 },
  /* Body 0.36×0.28; top flared ±width/6 → left 0.36-0.28/6, width 0.28×4/3. */
  tongue: { left: 0.36 - 0.28 / 6, top: 0.22, width: 0.28 * 4 / 3, height: 0.52, zoom: 3.7, yBias: 0.08 },
  stool: { left: 0.27, top: 0.14, width: 0.46, height: 0.72, zoom: 2, yBias: 0 },
  urine: { left: 0.27, top: 0.14, width: 0.46, height: 0.72, zoom: 2, yBias: 0 },
};
const CIRCLE_SHOTS = new Set(["stool", "urine"]);
/**
 * Face color JPEG vs the yellow guides. Guides stay put. Tongue capture does not use this.
 * One cell is 1/4 of the analysis frame. The face itself moves UP by 1/4 of a cell,
 * and the captured window is 1/0.9 of the guide so the face draws at 0.9×.
 */
const FACE_SHIFT_UP_CELLS = 0.25;
const FACE_SCALE = 0.9;
/** i18n keys for #align-hint (zh/en/ja/ko via UI_I18N / uiText). */
const ALIGN_HINT_KEYS = {
  face: "alignHintFace",
  tongue: "alignHintTongue",
  stool: "alignHintStool",
  urine: "alignHintUrine",
};
let alignMode = "face";
let lastFaceGrid = null;
let lastTongueGrid = null;
let complexionHistory = [];
/** Today's modality short lines (persist until that modality is re-shot). */
let lastDayLines = { face: "", tongue: "", stool: "", urine: "", pulse: "", mst: "" };
/** @deprecated alias kept for stool/urine helpers */
let lastCircleLines = lastDayLines;

const organs = [
  { key: "lung", name: "肺", score: "lung_score", pattern: "lung_pattern", spots: [{ x: 44, y: 31.5 }, { x: 56, y: 31.5 }] },
  { key: "heart", name: "心", score: "heart_score", pattern: "heart_pattern", spots: [{ x: 53.5, y: 35.5 }] },
  { key: "liver", name: "肝", score: "liver_score", pattern: "liver_pattern", spots: [{ x: 44, y: 41.5 }] },
  { key: "gallbladder", name: "膽", score: "gallbladder_score", pattern: "gallbladder_pattern", spots: [{ x: 41.5, y: 44.5 }] },
  { key: "spleen", name: "脾", score: "spleen_score", pattern: "spleen_pattern", spots: [{ x: 56.5, y: 43.5 }] },
  { key: "stomach", name: "胃", score: "stomach_score", pattern: "stomach_pattern", spots: [{ x: 60, y: 48 }] },
  { key: "large_intestine", name: "大腸", score: "large_intestine_score", pattern: "large_intestine_pattern", spots: [{ x: 38, y: 52 }, { x: 62, y: 52 }] },
  { key: "small_intestine", name: "小腸", score: "small_intestine_score", pattern: "small_intestine_pattern", spots: [{ x: 50, y: 54 }] },
  { key: "kidney", name: "腎", score: "kidney_score", pattern: "kidney_pattern", spots: [{ x: 44, y: 61 }, { x: 56, y: 61 }] },
  { key: "bladder", name: "膀胱", score: "bladder_score", pattern: "bladder_pattern", spots: [{ x: 50, y: 64.5 }] },
  { key: "uterus", name: "子宮", score: "uterus_score", pattern: "uterus_pattern", femaleOnly: true, spots: [{ x: 50, y: 62.5 }] },
];
const SPLEEN_STOMACH_PATTERNS = ["脾實熱", "脾實寒", "脾虛熱", "脾虛寒", "胃實熱", "胃實寒", "胃虛熱", "胃虛寒"];
let currentBody = "boy";
let lastResult = null;

function showsFemaleOrgans() {
  return currentBody === "girl";
}

function visibleOrgans() {
  if (showsFemaleOrgans()) return organs;
  return organs.filter((org) => !org.femaleOnly);
}

function stripUterusOrganBits(text) {
  const value = String(text || "");
  let prefix = "";
  let body = value;
  const m = body.match(/^(臉(?:色)?[：:])\s*/);
  if (m) {
    prefix = "臉：";
    body = body.slice(m[0].length);
  }
  const bits = body
    .split(/[、，,]/)
    .map((bit) => bit.trim())
    .filter((bit) => bit && !bit.includes("子宮"));
  if (!bits.length) return "";
  return prefix + bits.join("、");
}

function withoutUterusStatement(text) {
  const value = String(text || "");
  if (showsFemaleOrgans() || !value.includes("子宮")) return value;
  if (/[、，,]/.test(value) && !/[。；\n]/.test(value)) {
    return stripUterusOrganBits(value);
  }
  const kept = [];
  let buf = "";
  for (const ch of value) {
    buf += ch;
    if (ch === "。" || ch === "；" || ch === "\n") {
      if (!buf.includes("子宮")) kept.push(buf);
      buf = "";
    }
  }
  if (buf && !buf.includes("子宮")) kept.push(buf);
  else if (buf && /[、，,]/.test(buf)) kept.push(stripUterusOrganBits(buf));
  return kept.join("").trim();
}

function syncUterusNotes() {
  document.querySelectorAll(".uterus-note").forEach((node) => {
    node.classList.toggle("hidden", !showsFemaleOrgans());
  });
}
let trendChart = null;
let lastTrendData = null;
let mealIntakeChart = null;
let mealSurplusChart = null;
let mealNutrientTrendChart = null;
let mealTrendData = null;
const MEAL_TREND_DAYS = 90;
const RECIPE_PICKER_CATEGORIES = ["餐點", "點心", "飲料"];

function normalizeRecipePickerCategory(raw) {
  const text = String(raw || "").trim();
  if (RECIPE_PICKER_CATEGORIES.includes(text)) return text;
  if (text === "食品" || text === "主食") return "餐點";
  if (text === "甜點" || text === "甜点") return "點心";
  return "餐點";
}
let mealSelectedDate = "";
let mealViewYear = 0;
let mealViewMonth = 0;
let mealMonthData = null;
let mealDayData = null;
/** When set, meal-add button PATCHes this meal_id instead of POSTing a new row. */
let mealEditId = null;

function mealSlotAllowsMultiple(slot) {
  return String(slot || "").trim() === "餐點";
}

function syncMealEditChrome() {
  const addBtn = document.getElementById("meal-add-btn");
  const cancelBtn = document.getElementById("meal-cancel-edit-btn");
  if (addBtn) {
    addBtn.textContent = mealEditId != null ? uiText("mealSaveEdit") : uiText("mealAdd");
  }
  if (cancelBtn) {
    cancelBtn.hidden = mealEditId == null;
    cancelBtn.textContent = uiText("mealCancelEdit");
  }
}

function clearMealEditMode() {
  mealEditId = null;
  syncMealEditChrome();
}

function beginMealEdit(meal) {
  if (!meal || meal.meal_id == null) return;
  mealEditId = meal.meal_id;
  const slotEl = document.getElementById("meal-slot");
  if (slotEl && meal.meal_slot) slotEl.value = meal.meal_slot;
  const servingsEl = document.getElementById("meal-servings");
  if (servingsEl && meal.servings != null) servingsEl.value = String(meal.servings);
  if (meal.recipe_id != null && meal.recipe_id !== "") {
    selectedRecipeId = meal.recipe_id;
    const nameEl = document.getElementById("recipe-name");
    if (nameEl) nameEl.value = meal.recipe_name || "";
    const countryEl = document.getElementById("recipe-country");
    if (countryEl && meal.country) countryEl.value = meal.country;
  }
  syncMealEditChrome();
  const mealMsg = document.getElementById("meal-msg");
  if (mealMsg) {
    mealMsg.textContent = uiText("mealEdit");
    mealMsg.className = "status";
  }
}

const MEAL_TREND_COLORS = [
  "#2a6f97", "#c45a3c", "#2e8b57", "#8b5a2b", "#6a5acd",
  "#d2691e", "#20b2aa", "#b22222", "#708090", "#daa520",
  "#4169e1", "#cd5c5c", "#556b2f", "#9932cc",
];

/** Distinct marker shapes for each nutrient series on the surplus scatter trend. */
const MEAL_TREND_POINT_STYLES = [
  "circle", "triangle", "rect", "rectRot", "cross", "crossRot", "star",
  "dash", "line", "rectRounded", "circle", "triangle", "rect", "cross",
];

const MEAL_CHART_WHITE_BG = {
  id: "mealChartWhiteBg",
  beforeDraw(chart) {
    const { ctx, width, height } = chart;
    ctx.save();
    ctx.globalCompositeOperation = "destination-over";
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    ctx.restore();
  },
};

function pad2(n) {
  return String(n).padStart(2, "0");
}

function todayIsoDate() {
  const now = new Date();
  return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
}

function shortNutrientLabel(key) {
  return typeof localizeNutrientLabel === "function"
    ? localizeNutrientLabel(key)
    : (String(key || "").replace(/[（(][^）)]*[）)]/g, "").trim() || key);
}

const TREND_POINT_STYLE = {
  circle: "circle",
  triangle: "triangle",
  square: "rect",
  diamond: "rectRot",
  x: "cross",
  star: "star",
  plus: "crossRot",
  rounded: "rectRounded",
  dash: "dash",
  line: "line",
};

async function checkMysql() {
  try {
    const data = await api("/api/health");
    const cat = data.catalog || {};
    const parts = [
      cat.catalog_recipes != null ? `食譜 ${cat.catalog_recipes}` : null,
      cat.catalog_foods != null ? `食材 ${cat.catalog_foods}` : null,
      cat.catalog_daily_nutrient != null ? `營養建議 ${cat.catalog_daily_nutrient}` : null,
      cat.catalog_deviations != null ? `檢測差異 ${cat.catalog_deviations}` : null,
    ].filter(Boolean);
    mysqlStatus.textContent = data.mysql
      ? uiText("mysqlOk") + (parts.length ? `（${parts.join("／")}）` : "")
      : uiText("mysqlBad");
    mysqlStatus.className = data.mysql ? "status ok" : "status err";
  } catch (err) {
    mysqlStatus.textContent = uiText("mysqlOffline") + formatApiError(err);
    mysqlStatus.className = "status err";
  }
}

async function loadBackupStatus() {
  const el = document.getElementById("backup-status");
  if (!el) return;
  if (!canShowDetailFold()) {
    hideDesignerEl(document.getElementById("backup-detail-fold"));
    return;
  }
  try {
    const data = await api("/api/backup/status");
    const c = data.counts || {};
    el.textContent =
      `MySQL 即時筆數：Recipe ${c["Recipe.xls"] ?? "—"}／Foods ${c["Foods.xls"] ?? "—"}／` +
      `daily_nutrient ${c["daily_nutrient.xlsx"] ?? "—"}／deviation ${c["deviation.xls"] ?? "—"}`;
    el.className = "status ok";
  } catch (err) {
    el.textContent = "備存狀態：" + formatApiError(err);
    el.className = "status err";
  }
}

function setBodyImage(kind) {
  currentBody = kind === "girl" ? "girl" : "boy";
  const img = document.getElementById("body-img");
  img.src = currentBody === "girl" ? "/media/girl-body.png" : "/media/boy-body.png";
  img.alt = currentBody === "girl" ? "女生五臟六腑圖" : "男生五臟六腑圖";
  syncUterusNotes();
  if (lastResult) {
    renderScoreCards(lastResult);
    drawOrgans(lastResult);
  }
}

function applyUserBodyImage(user) {
  setBodyImage(bodyKindFromGender(user && user.gender));
}

fillHealthFlags(document, {});

function fillProfile(user) {
  window.__healthingUser = user || {};
  document.getElementById("anon-id").textContent = user.user_id;
  document.getElementById("height").value = user.height ?? "";
  document.getElementById("weight").value = user.weight ?? "";
  fillHealthFlags(document, user);
  applyUserBodyImage(user);
  if (typeof updateHomeBmi === "function") updateHomeBmi();
  if (typeof refreshOrganMapWeightOverlay === "function") {
    refreshOrganMapWeightOverlay(user.height, user.weight);
  }
  applyDesignerDetailFolds();
}

/** Designer-only teaching UI: detail expands, 臉/舌分區 grids+icons, Excel backup. */
const DESIGNER_EMAIL = "cowin.parts@gmail.com";

function isDesignerAccount() {
  const email = String((window.__healthingUser && window.__healthingUser.email) || "")
    .trim()
    .toLowerCase();
  return email === DESIGNER_EMAIL;
}

function canShowDetailFold() {
  return isDesignerAccount();
}

const DESIGNER_DETAIL_FOLD_IDS = [
  "face-detail-fold",
  "tongue-detail-fold",
  "findings-detail-fold",
  "organ-score-detail-fold",
  "backup-detail-fold",
  "mst-deviation-charts-fold",
];

const DESIGNER_TEACHING_WRAP_IDS = ["face-grid-wrap", "tongue-grid-wrap"];

function hideDesignerEl(el) {
  if (!el) return;
  if ("open" in el) el.open = false;
  el.classList.add("hidden");
  el.setAttribute("hidden", "");
  el.style.display = "none";
}

function unlockDesignerEl(el) {
  if (!el) return;
  el.removeAttribute("hidden");
  el.style.display = "";
}

/** Hide/remove designer teaching UI for everyone except cowin.parts@gmail.com. */
function applyDesignerDetailFolds() {
  const allow = canShowDetailFold();
  // CSS lock: gated nodes stay display:none unless body has this class (survives stale JS).
  document.body.classList.toggle("is-designer-details", allow);
  DESIGNER_DETAIL_FOLD_IDS.forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (!allow) {
      hideDesignerEl(el);
    } else {
      unlockDesignerEl(el);
      // Content sync functions decide .hidden when there is something to show.
      // organ-score + backup + MST charts are always eligible once designer is known.
      if (
        id === "organ-score-detail-fold" ||
        id === "backup-detail-fold" ||
        id === "mst-deviation-charts-fold"
      ) {
        el.classList.remove("hidden");
      }
    }
  });
  DESIGNER_TEACHING_WRAP_IDS.forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (!allow) hideDesignerEl(el);
    // When allow=true, renderFaceGrid / renderTongueGrid own .hidden vs content.
  });
  if (allow) {
    ensureMstDeviationChartsLoaded();
  }
}

let __mstChartPayload = null;
let __mstChartSelected = 1;
let __mstChartOk = null;
let __mstChartBad = null;
let __mstChartLoading = false;

function destroyMstCharts() {
  if (__mstChartOk) {
    try {
      __mstChartOk.destroy();
    } catch (_err) {
      /* ignore */
    }
    __mstChartOk = null;
  }
  if (__mstChartBad) {
    try {
      __mstChartBad.destroy();
    } catch (_err) {
      /* ignore */
    }
    __mstChartBad = null;
  }
}

function renderMstBarChart(canvasId, title, seriesMap) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || typeof Chart === "undefined") return null;
  const labels = Object.keys(seriesMap || {});
  const values = labels.map((key) => Number(seriesMap[key]) || 0);
  return new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: title,
          data: values,
          backgroundColor: "rgba(46, 125, 90, 0.55)",
          borderColor: "rgba(46, 125, 90, 0.9)",
          borderWidth: 1,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        title: { display: false },
      },
      scales: {
        x: {
          ticks: {
            maxRotation: 60,
            minRotation: 30,
            autoSkip: false,
            font: { size: 10 },
          },
        },
        y: {
          beginAtZero: true,
          ticks: { precision: 0 },
          title: { display: true, text: "次數" },
        },
      },
    },
  });
}

function paintMstDeviationCharts() {
  const empty = document.getElementById("mst-chart-empty");
  const meta = document.getElementById("mst-chart-meta");
  const okTitle = document.getElementById("mst-chart-ok-title");
  const badTitle = document.getElementById("mst-chart-bad-title");
  const payload = __mstChartPayload;
  destroyMstCharts();
  if (!payload || !payload.mst) {
    if (empty) empty.classList.remove("hidden");
    if (meta) meta.textContent = "";
    return;
  }
  const block = payload.mst[String(__mstChartSelected)] || {};
  const okMap = block["符合"] || {};
  const badMap = block["不符合"] || {};
  const sparseMap = block["樣本不足"] || {};
  const hasMatch = Object.keys(okMap).length + Object.keys(badMap).length > 0;
  const hasSparse = Object.keys(sparseMap).length > 0;
  // When peers are still thin, still paint 樣本不足 series so real captures are visible.
  const showSparseFallback = !hasMatch && hasSparse;
  if (empty) empty.classList.toggle("hidden", hasMatch || hasSparse);
  if (okTitle) {
    okTitle.textContent = showSparseFallback
      ? `MST${__mstChartSelected} · 樣本不足（累計）`
      : `MST${__mstChartSelected} · 符合`;
  }
  if (badTitle) {
    badTitle.textContent = showSparseFallback
      ? `MST${__mstChartSelected} · 樣本不足（分系列）`
      : `MST${__mstChartSelected} · 不符合`;
  }
  const totals = payload.totals || {};
  if (meta) {
    meta.textContent =
      `累計：符合 ${totals["符合"] ?? 0}／不符合 ${totals["不符合"] ?? 0}／樣本不足 ${totals["樣本不足"] ?? 0}` +
      `（相似門檻 CCT±${payload.thresholds?.similar_cct_delta_k ?? "—"}K，亮度增益±${payload.thresholds?.similar_brightness_gain_delta ?? "—"}，同儕≥${payload.thresholds?.peer_min_n ?? "—"}）`;
  }
  __mstChartOk = renderMstBarChart(
    "mst-chart-ok",
    showSparseFallback ? "樣本不足" : "符合",
    showSparseFallback ? sparseMap : okMap
  );
  __mstChartBad = renderMstBarChart(
    "mst-chart-bad",
    showSparseFallback ? "樣本不足" : "不符合",
    showSparseFallback ? sparseMap : badMap
  );
}

function buildMstChartTabs() {
  const wrap = document.getElementById("mst-chart-mst-tabs");
  if (!wrap) return;
  wrap.innerHTML = "";
  for (let mst = 1; mst <= 10; mst += 1) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = mst === __mstChartSelected ? "secondary" : "ghost";
    btn.textContent = `MST${mst}`;
    btn.addEventListener("click", () => {
      __mstChartSelected = mst;
      buildMstChartTabs();
      paintMstDeviationCharts();
    });
    wrap.appendChild(btn);
  }
}

async function ensureMstDeviationChartsLoaded() {
  if (!canShowDetailFold() || __mstChartLoading) return;
  if (__mstChartPayload) {
    buildMstChartTabs();
    paintMstDeviationCharts();
    return;
  }
  __mstChartLoading = true;
  const meta = document.getElementById("mst-chart-meta");
  if (meta) meta.textContent = "載入 MST 差異統計…";
  try {
    __mstChartPayload = await api("/api/designer/mst-deviation-charts");
    buildMstChartTabs();
    paintMstDeviationCharts();
  } catch (err) {
    if (meta) meta.textContent = `MST 圖載入失敗：${err?.message || err}`;
  } finally {
    __mstChartLoading = false;
  }
}

async function loadMe() {
  const data = await api("/api/me?include_email=true");
  if (!data.logged_in) {
    window.__healthingUser = {};
    applyDesignerDetailFolds();
    authCard.classList.remove("hidden");
    appCard.classList.add("hidden");
    applyUiLangChrome();
    return;
  }
  if (!data.profile_complete) {
    window.location.href = "/profile";
    return;
  }
  authCard.classList.add("hidden");
  appCard.classList.remove("hidden");
  applyPreferredLangFromUser(data.user);
  // Preferred lang may differ from the lang used on first /api/flags load.
  await loadHealthFlagOptions(getUiLang());
  fillProfile(data.user);
  applyUiLangChrome();
  bindRecipePickers();
  try {
    await loadRecipeCountries();
  } catch (err) {
    const detail = document.getElementById("recipe-detail");
    if (detail) detail.textContent = formatApiError(err);
  }
  // Camera opens only on shoot buttons (拍臉/舌/大便/尿尿), then closes after capture.
  await loadRecords();
  await loadBackupStatus();
  try {
    await initMealCalendar();
  } catch (err) {
    const mealMsg = document.getElementById("meal-msg");
    if (mealMsg) {
      mealMsg.textContent = formatApiError(err);
      mealMsg.className = "status err";
    }
  }
  if (!sessionStorage.getItem("daily-asked")) {
    sessionStorage.setItem("daily-asked", "1");
    document.getElementById("dialog-symptoms").value = document.getElementById("symptoms").value;
    document.getElementById("dialog-discomfort").value = document.getElementById("discomfort").value;
    dailyDialog.showModal();
  }
}

function cameraErrorMessage(err) {
  const name = (err && err.name) || "";
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return "無法開啟相機：瀏覽器已拒絕相機權限。請允許本網站使用相機後再試。";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "無法開啟相機：找不到攝影機。";
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return "無法開啟相機：相機正被其他程式占用。";
  }
  if (name === "SecurityError") {
    return "無法開啟相機：目前網址不是安全來源。請用 http://127.0.0.1 開啟。";
  }
  const extra = (err && (err.message || err.name)) || formatApiError(err);
  return extra ? "無法開啟相機：" + extra : "無法開啟相機";
}

function cameraIsLive() {
  const stream = video && video.srcObject;
  if (!stream || typeof stream.getVideoTracks !== "function") return false;
  return stream.getVideoTracks().some((track) => track.readyState === "live");
}

async function waitForVideoMeta(timeoutMs = 2500) {
  if (video.readyState >= 1 && video.videoWidth > 0) return;
  await new Promise((resolve) => {
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      video.removeEventListener("loadedmetadata", done);
      resolve();
    };
    video.addEventListener("loadedmetadata", done);
    setTimeout(done, timeoutMs);
  });
}

async function attachCameraStream(stream) {
  video.setAttribute("playsinline", "");
  video.setAttribute("webkit-playsinline", "");
  video.muted = true;
  video.autoplay = true;
  video.playsInline = true;
  if (video.srcObject && video.srcObject !== stream) {
    video.srcObject.getTracks().forEach((track) => track.stop());
  }
  video.srcObject = stream;
  await waitForVideoMeta();
  try {
    await video.play();
    if (video.paused) await video.play();
    setAlignMode(alignMode || "face");
  } catch (playErr) {
    camMsg.textContent = "相機已連上但畫面未播放：" + ((playErr && playErr.message) || "請再按一次拍臉");
    camMsg.className = "status err";
    throw playErr;
  }
}

function stopCamera() {
  if (!video) return;
  const stream = video.srcObject;
  if (stream && typeof stream.getTracks === "function") {
    stream.getTracks().forEach((track) => {
      try { track.stop(); } catch (_) { /* ignore */ }
    });
  }
  video.srcObject = null;
}

async function startCamera() {
  if (!video) return;
  if (cameraIsLive()) {
    try { await video.play(); } catch (_) { /* already live */ }
    setAlignMode(alignMode || "face");
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    camMsg.textContent = "此瀏覽器不支援相機";
    camMsg.className = "status err";
    return;
  }
  const attempts = [
    { video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false },
    { video: { facingMode: "user" }, audio: false },
    { video: true, audio: false },
  ];
  let lastErr = null;
  for (const constraints of attempts) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia(constraints);
      await attachCameraStream(stream);
      camMsg.textContent = uiText("cameraOpenReady");
      camMsg.className = "status ok";
      setAlignMode(alignMode || "face");
      return;
    } catch (err) {
      lastErr = err;
      if (err && (err.name === "NotAllowedError" || err.name === "PermissionDeniedError")) break;
    }
  }
  camMsg.textContent = cameraErrorMessage(lastErr);
  camMsg.className = "status err";
}

function alignReadyKey(kind) {
  if (kind === "tongue") return "alignReadyTongue";
  if (kind === "stool") return "alignReadyStool";
  if (kind === "urine") return "alignReadyUrine";
  if (kind === "face") return "alignReadyFace";
  return "alignReadyGeneric";
}

/** Android-style: first press opens/aligns; second press (same mode, live) captures then closes. */
async function armOrShoot(kind) {
  const mode = CIRCLE_SHOTS.has(kind) || kind === "tongue" || kind === "face" ? kind : "face";
  try {
    const sameMode = alignMode === mode;
    setAlignMode(mode);
    if (!cameraIsLive() || !sameMode) {
      await startCamera();
      if (!cameraIsLive()) return;
      camMsg.textContent = uiText(alignReadyKey(mode)) || uiText("cameraOpenReady");
      camMsg.className = "status ok";
      return;
    }
    await sendRecord(mode);
    stopCamera();
  } catch (err) {
    camMsg.textContent = formatApiError(err);
    camMsg.className = "status err";
  }
}

function setAlignMode(mode) {
  if (mode === "tongue") alignMode = "tongue";
  else if (mode === "stool") alignMode = "stool";
  else if (mode === "urine") alignMode = "urine";
  else alignMode = "face";
  const isCircle = CIRCLE_SHOTS.has(alignMode);
  const stage = document.getElementById("camera-stage");
  const frame = document.getElementById("align-frame");
  const dim = document.getElementById("align-dim");
  const hint = document.getElementById("align-hint");
  if (stage) {
    stage.classList.toggle("is-face", alignMode === "face");
    stage.classList.toggle("is-tongue", alignMode === "tongue");
    stage.classList.toggle("is-circle", isCircle);
  }
  if (frame) {
    frame.classList.toggle("is-face", alignMode === "face");
    frame.classList.toggle("is-tongue", alignMode === "tongue");
    frame.classList.toggle("is-circle", isCircle);
  }
  if (dim) {
    dim.classList.toggle("is-face", alignMode === "face");
    dim.classList.toggle("is-tongue", alignMode === "tongue");
    dim.classList.toggle("is-circle", isCircle);
  }
  if (hint) {
    const key = ALIGN_HINT_KEYS[alignMode] || ALIGN_HINT_KEYS.face;
    hint.setAttribute("data-i18n", key);
    hint.textContent = typeof uiText === "function" ? uiText(key) : hint.textContent;
  }
  syncAlignMask();
  requestAnimationFrame(syncAlignMask);
}

function syncAlignMask() {
  const stage = document.getElementById("camera-stage");
  const frame = document.getElementById("align-frame");
  const dim = document.getElementById("align-dim");
  if (!stage || !frame || !dim) return;
  const sr = stage.getBoundingClientRect();
  const fr = frame.getBoundingClientRect();
  if (sr.width < 2 || sr.height < 2 || fr.width < 2 || fr.height < 2) return;
  const left = Math.max(0, fr.left - sr.left);
  const top = Math.max(0, fr.top - sr.top);
  if (CIRCLE_SHOTS.has(alignMode)) {
    const cx = left + fr.width / 2;
    const cy = top + fr.height / 2;
    const r = Math.min(fr.width, fr.height) / 2;
    const hole = `radial-gradient(circle ${r}px at ${cx}px ${cy}px, transparent ${r}px, #000 ${r + 0.5}px)`;
    dim.style.webkitMaskImage = hole;
    dim.style.maskImage = hole;
    dim.style.webkitMaskSize = "100% 100%";
    dim.style.maskSize = "100% 100%";
    dim.style.webkitMaskPosition = "0 0";
    dim.style.maskPosition = "0 0";
    dim.style.webkitMaskComposite = "source-over";
    dim.style.maskComposite = "overwrite";
    return;
  }
  dim.style.webkitMaskImage = "linear-gradient(#000 0 0), linear-gradient(#000 0 0)";
  dim.style.maskImage = "linear-gradient(#000 0 0), linear-gradient(#000 0 0)";
  const size = `100% 100%, ${fr.width}px ${fr.height}px`;
  const pos = `0 0, ${left}px ${top}px`;
  dim.style.webkitMaskSize = size;
  dim.style.maskSize = size;
  dim.style.webkitMaskPosition = pos;
  dim.style.maskPosition = pos;
  dim.style.webkitMaskComposite = "xor";
  dim.style.maskComposite = "exclude";
}

function objectPositionFractions(value) {
  const parts = String(value || "50% 50%").trim().split(/\s+/);
  const axis = (token) => {
    if (!token || token === "center") return 0.5;
    if (token === "left" || token === "top") return 0;
    if (token === "right" || token === "bottom") return 1;
    if (String(token).endsWith("%")) return parseFloat(token) / 100;
    return 0.5;
  };
  return { x: axis(parts[0]), y: axis(parts[1] || parts[0]) };
}

/** Teeth guide in .tongue-guides (viewBox 0 0 100 160, line y=12). */
const TONGUE_TEETH_Y = 12 / 160;

function tongueTeethFraction(clipRect) {
  const line = document.querySelector("#align-frame .tongue-guides line");
  if (!line || !clipRect || clipRect.height < 2) return TONGUE_TEETH_Y;
  const lr = line.getBoundingClientRect();
  const mid = lr.top + lr.height / 2;
  const frac = (mid - clipRect.top) / clipRect.height;
  if (!Number.isFinite(frac)) return TONGUE_TEETH_Y;
  return Math.min(0.45, Math.max(0, frac));
}

function coverSourceWindow(vw, vh, ew, eh, localX, localY, localW, localH, pos) {
  const scale = Math.max(ew / vw, eh / vh);
  const offsetX = (ew - vw * scale) * pos.x;
  const offsetY = (eh - vh * scale) * pos.y;
  return {
    sx: (localX - offsetX) / scale,
    sy: (localY - offsetY) / scale,
    srcW: localW / scale,
    srcH: localH / scale,
    destW: localW,
    destH: localH,
  };
}

/** Pixels actually shown inside the yellow tongue clip (CSS zoom + object-fit). */
function tongueClipSource(vw, vh) {
  const clip = document.getElementById("camera-clip");
  const vr = video.getBoundingClientRect();
  const cr = clip ? clip.getBoundingClientRect() : null;
  if (cr && vr.width > 2 && vr.height > 2 && cr.width > 2 && cr.height > 2) {
    const pos = objectPositionFractions(getComputedStyle(video).objectPosition);
    const localX = cr.left - vr.left;
    const localY = cr.top - vr.top;
    return {
      clipRect: cr,
      source: coverSourceWindow(vw, vh, vr.width, vr.height, localX, localY, cr.width, cr.height, pos),
    };
  }
  const stage = document.getElementById("camera-stage") || video;
  const sw = Math.max(1, stage.clientWidth || 640);
  const sh = Math.max(1, stage.clientHeight || 480);
  const frame = ALIGN_FRAMES.tongue;
  const clipW = frame.width * sw;
  const clipH = frame.height * sh;
  const zoom = frame.zoom || 1;
  const ew = clipW * zoom;
  const eh = clipH * zoom;
  const localX = -((clipW - ew) / 2);
  const localY = -((clipH - eh) / 2 + 0.12 * clipH);
  return {
    clipRect: null,
    source: coverSourceWindow(vw, vh, ew, eh, localX, localY, clipW, clipH, { x: 0.5, y: 0.62 }),
  };
}

function captureTongueFrame() {
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  const { clipRect, source } = tongueClipSource(vw, vh);
  const topFrac = tongueTeethFraction(clipRect);
  let sx = source.sx;
  let sy = source.sy + source.srcH * topFrac;
  let srcW = source.srcW;
  let srcH = source.srcH * (1 - topFrac);
  const x0 = Math.max(0, sx);
  const y0 = Math.max(0, sy);
  const x1 = Math.min(vw, sx + srcW);
  const y1 = Math.min(vh, sy + srcH);
  if (x1 - x0 >= 1 && y1 - y0 >= 1) {
    sx = x0;
    sy = y0;
    srcW = x1 - x0;
    srcH = y1 - y0;
  }
  const destW = Math.max(1, Math.round(source.destW));
  const destH = Math.max(1, Math.round(source.destH * (1 - topFrac)));
  canvas.width = destW;
  canvas.height = destH;
  const ctx = canvas.getContext("2d");
  ctx.save();
  ctx.translate(destW, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(video, sx, sy, srcW, srcH, 0, 0, destW, destH);
  ctx.restore();
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.92);
  });
}

/** Pixels shown inside the yellow face clip (2× CSS zoom + object-fit). The guides divide this window into 12 cells. */
function faceClipSource(vw, vh) {
  const clip = document.getElementById("camera-clip");
  const vr = video.getBoundingClientRect();
  const cr = clip ? clip.getBoundingClientRect() : null;
  if (cr && vr.width > 2 && vr.height > 2 && cr.width > 2 && cr.height > 2) {
    const pos = objectPositionFractions(getComputedStyle(video).objectPosition);
    const localX = cr.left - vr.left;
    const localY = cr.top - vr.top;
    return coverSourceWindow(vw, vh, vr.width, vr.height, localX, localY, cr.width, cr.height, pos);
  }
  const stage = document.getElementById("camera-stage") || video;
  const sw = Math.max(1, stage.clientWidth || 640);
  const sh = Math.max(1, stage.clientHeight || 480);
  const frame = ALIGN_FRAMES.face;
  const clipW = frame.width * sw;
  const clipH = frame.height * sh;
  const zoom = frame.zoom || 1;
  const ew = clipW * zoom;
  const eh = clipH * zoom;
  const localX = -((clipW - ew) / 2);
  const localY = -((clipH - eh) / 2 + (frame.yBias || 0) * clipH);
  return coverSourceWindow(vw, vh, ew, eh, localX, localY, clipW, clipH, { x: 0.5, y: 0.5 });
}

/** Guide window, then the face moves up 1/4 cell and shrinks to 0.9×. */
function faceAnalysisSource(vw, vh) {
  const source = faceClipSource(vw, vh);
  const srcW = source.srcW / FACE_SCALE;
  const srcH = source.srcH / FACE_SCALE;
  const sx = source.sx + (source.srcW - srcW) / 2;
  const syCentered = source.sy + (source.srcH - srcH) / 2;
  const shiftUp = srcH * (FACE_SHIFT_UP_CELLS / 4);
  return {
    sx,
    sy: syCentered + shiftUp,
    srcW,
    srcH,
    destW: source.destW,
    destH: source.destH,
    shiftUp,
  };
}

function captureFaceFrame() {
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  const source = faceAnalysisSource(vw, vh);
  let sx = source.sx;
  let sy = source.sy;
  let srcW = source.srcW;
  let srcH = source.srcH;
  const x0 = Math.max(0, sx);
  const y0 = Math.max(0, sy);
  const x1 = Math.min(vw, sx + srcW);
  const y1 = Math.min(vh, sy + srcH);
  if (x1 - x0 >= 1 && y1 - y0 >= 1) {
    sx = x0;
    sy = y0;
    srcW = x1 - x0;
    srcH = y1 - y0;
  }
  const destW = Math.max(1, Math.round(source.destW));
  const destH = Math.max(1, Math.round(source.destH));
  canvas.width = destW;
  canvas.height = destH;
  const ctx = canvas.getContext("2d");
  ctx.save();
  ctx.translate(destW, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(video, sx, sy, srcW, srcH, 0, 0, destW, destH);
  ctx.restore();
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.92);
  });
}

/** Circle ROI crop at ~2× zoom (stool / urine). No preview UI. */
function circleClipSource(vw, vh, kind) {
  const clip = document.getElementById("camera-clip");
  const vr = video.getBoundingClientRect();
  const cr = clip ? clip.getBoundingClientRect() : null;
  if (cr && vr.width > 2 && vr.height > 2 && cr.width > 2 && cr.height > 2) {
    const pos = objectPositionFractions(getComputedStyle(video).objectPosition);
    return coverSourceWindow(vw, vh, vr.width, vr.height, localXSafe(cr, vr), localYSafe(cr, vr), cr.width, cr.height, pos);
  }
  const stage = document.getElementById("camera-stage") || video;
  const sw = Math.max(1, stage.clientWidth || 640);
  const sh = Math.max(1, stage.clientHeight || 480);
  const frame = ALIGN_FRAMES[kind] || ALIGN_FRAMES.stool;
  const clipW = frame.width * sw;
  const clipH = frame.height * sh;
  const zoom = frame.zoom || 1;
  const ew = clipW * zoom;
  const eh = clipH * zoom;
  const localX = -((clipW - ew) / 2);
  const localY = -((clipH - eh) / 2 + (frame.yBias || 0) * clipH);
  return coverSourceWindow(vw, vh, ew, eh, localX, localY, clipW, clipH, { x: 0.5, y: 0.5 });
}

function localXSafe(cr, vr) {
  return cr.left - vr.left;
}

function localYSafe(cr, vr) {
  return cr.top - vr.top;
}

function captureCircleFrame(kind) {
  const vw = video.videoWidth || 640;
  const vh = video.videoHeight || 480;
  const source = circleClipSource(vw, vh, kind);
  let sx = source.sx;
  let sy = source.sy;
  let srcW = source.srcW;
  let srcH = source.srcH;
  const x0 = Math.max(0, sx);
  const y0 = Math.max(0, sy);
  const x1 = Math.min(vw, sx + srcW);
  const y1 = Math.min(vh, sy + srcH);
  if (x1 - x0 >= 1 && y1 - y0 >= 1) {
    sx = x0;
    sy = y0;
    srcW = x1 - x0;
    srcH = y1 - y0;
  }
  const destW = Math.max(1, Math.round(source.destW));
  const destH = Math.max(1, Math.round(source.destH));
  canvas.width = destW;
  canvas.height = destH;
  const ctx = canvas.getContext("2d");
  ctx.save();
  ctx.translate(destW, 0);
  ctx.scale(-1, 1);
  ctx.drawImage(video, sx, sy, srcW, srcH, 0, 0, destW, destH);
  ctx.restore();
  return new Promise((resolve) => {
    canvas.toBlob((blob) => resolve(blob), "image/jpeg", 0.92);
  });
}

function captureFrame(kind) {
  const mode = CIRCLE_SHOTS.has(kind) ? kind : kind === "tongue" ? "tongue" : "face";
  setAlignMode(mode);
  if (mode === "tongue") return captureTongueFrame();
  if (CIRCLE_SHOTS.has(mode)) return captureCircleFrame(mode);
  return captureFaceFrame();
}

/** Static teaching note under stool/urine interpretation (no checkbox questionnaire). */
const DYE_CONFUSION_NOTE =
  "火龍果, 紅色蔬果, 豬血, 深綠色蔬菜, 鐵劑, 制酸劑, 鋇劑等皆有可能染色排泄物造成混淆";

const SYNDROME_STICKERS = new Set([
  "strong-hot.png",
  "strong-cold.png",
  "weak-hot.png",
  "weak-cold.png",
  "mositure.png",
]);

/** Opacity for the four syndrome stickers. 8–10 is healthy, so those stickers are hidden. */
function syndromeStickerOpacity(score) {
  const transparency = { 1: 0, 2: 0.2, 3: 0.4, 4: 0.5, 5: 0.6, 6: 0.7, 7: 0.8 };
  if (score == null || score === "") return 1;
  const n = Math.round(Number(score));
  if (!Number.isFinite(n)) return 1;
  if (n >= 8) return 0;
  const t = transparency[Math.max(1, Math.min(7, n))];
  return 1 - t;
}

/** Pack side callouts by measured height so zh/en/ja/ko wraps do not collide. */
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
    if (y - h / 2 < prevBottom + gapPx) {
      y = prevBottom + gapPx + h / 2;
    }
    it.labelYpx = y;
    prevBottom = y + h / 2;
  });
  // Pull back if we spilled past the bottom.
  let overflow = prevBottom + 4 - mapH;
  if (overflow > 0) {
    for (let i = items.length - 1; i >= 0 && overflow > 0; i -= 1) {
      const h = Math.max(16, items[i].height || 18);
      const minCenter = minY + h / 2;
      const shift = Math.min(overflow, Math.max(0, items[i].labelYpx - minCenter));
      items[i].labelYpx -= shift;
      overflow -= shift;
    }
  }
  for (let i = 1; i < items.length; i += 1) {
    const prev = items[i - 1];
    const cur = items[i];
    const need = prev.labelYpx + (prev.height || 18) / 2 + gapPx + (cur.height || 18) / 2;
    if (cur.labelYpx < need) cur.labelYpx = need;
  }
}

function placeOrganSideLabels(mapEl, labelHost, svg, sideEntries) {
  if (!sideEntries.length || !mapEl || !labelHost || !svg) return;
  labelHost.innerHTML = "";
  while (svg.firstChild) svg.removeChild(svg.firstChild);

  const left = [];
  const right = [];
  sideEntries.forEach((entry) => {
    if (entry.ax < 50) {
      entry.side = "left";
      left.push(entry);
    } else {
      entry.side = "right";
      right.push(entry);
    }
  });

  const mapRect = mapEl.getBoundingClientRect();
  const mapH = mapRect.height || 1;
  const gapPx = 6;

  const prepare = (list) => {
    list.forEach((entry) => {
      const label = document.createElement("div");
      label.className = "sticker-label sticker-label-side side-" + entry.side;
      label.textContent = entry.text;
      label.style.top = "0px";
      labelHost.appendChild(label);
      entry.labelEl = label;
      entry.height = label.getBoundingClientRect().height || 18;
    });
    packSideLabelYsPx(list, mapH, gapPx);
    list.forEach((entry) => {
      entry.labelEl.style.top = entry.labelYpx + "px";
    });
  };
  prepare(left);
  prepare(right);

  const svgNS = "http://www.w3.org/2000/svg";
  svg.setAttribute("viewBox", `0 0 ${Math.max(1, mapRect.width)} ${Math.max(1, mapH)}`);
  svg.removeAttribute("preserveAspectRatio");
  const defs = document.createElementNS(svgNS, "defs");
  const marker = document.createElementNS(svgNS, "marker");
  marker.setAttribute("id", "organ-arrow");
  marker.setAttribute("viewBox", "0 0 10 10");
  marker.setAttribute("refX", "9");
  marker.setAttribute("refY", "5");
  marker.setAttribute("markerWidth", "6");
  marker.setAttribute("markerHeight", "6");
  marker.setAttribute("orient", "auto-start-reverse");
  const tip = document.createElementNS(svgNS, "path");
  tip.setAttribute("d", "M 0 0 L 10 5 L 0 10 z");
  tip.setAttribute("fill", "#546e7a");
  marker.appendChild(tip);
  defs.appendChild(marker);
  svg.appendChild(defs);

  const figure = document.getElementById("body-figure") || mapEl;
  const paintLines = () => {
    const br = mapEl.getBoundingClientRect();
    const fr = figure.getBoundingClientRect();
    if (br.width < 2 || br.height < 2) return;
    svg.setAttribute("viewBox", `0 0 ${br.width} ${br.height}`);
    while (svg.childNodes.length > 1) svg.removeChild(svg.lastChild);
    [...left, ...right].forEach((entry) => {
      const label = entry.labelEl;
      if (!label) return;
      const lr = label.getBoundingClientRect();
      let target = entry.spots[0];
      entry.spots.forEach((spot) => {
        const better = entry.side === "left" ? spot.x < target.x : spot.x > target.x;
        if (better) target = spot;
      });
      const x1 = entry.side === "left" ? lr.right - br.left : lr.left - br.left;
      const y1 = lr.top + lr.height / 2 - br.top;
      const x2 = fr.left - br.left + (target.x / 100) * fr.width;
      const y2 = fr.top - br.top + (target.y / 100) * fr.height;
      const line = document.createElementNS(svgNS, "line");
      line.setAttribute("x1", String(x1));
      line.setAttribute("y1", String(y1));
      line.setAttribute("x2", String(x2));
      line.setAttribute("y2", String(y2));
      line.setAttribute("class", "organ-leader-line");
      line.setAttribute("marker-end", "url(#organ-arrow)");
      svg.appendChild(line);
    });
  };
  if (typeof requestAnimationFrame === "function") {
    requestAnimationFrame(() => requestAnimationFrame(paintLines));
  } else {
    paintLines();
  }
}

function drawOrgans(result) {
  lastResult = result;
  const pins = document.getElementById("organ-pins");
  const mapEl = document.getElementById("body-map");
  const labelHost = document.getElementById("organ-side-labels");
  const svg = document.getElementById("organ-leaders");
  if (!pins) return;
  pins.innerHTML = "";
  if (labelHost) labelHost.innerHTML = "";
  if (svg) while (svg.firstChild) svg.removeChild(svg.firstChild);

  const labelEntries = [];
  visibleOrgans().forEach((org) => {
    const file = result.overlays ? result.overlays[org.key] : null;
    const score = result.scores ? result.scores[org.score] : result[org.score];
    const rawPattern = (result.patterns && result.patterns[org.pattern])
      || result[org.pattern]
      || "";
    const name = organDisplayName(org);
    // Same judgment phrase as score cards (健康 / 待觀察 / 實熱…), zh/en/ja/ko.
    let patternLoc = patternLabel(score, rawPattern);
    if (!patternLoc && rawPattern) {
      patternLoc = typeof localizeTcmText === "function" ? localizeTcmText(rawPattern) : rawPattern;
    }
    const hasJudgment = isRealOrganScore(score) || !!patternLoc;
    // Stickers only when an overlay remains; labels stay even if healthy cleared the sticker.
    if (file) {
      const opacity = SYNDROME_STICKERS.has(file) ? syndromeStickerOpacity(score) : 1;
      if (opacity > 0) {
        org.spots.forEach((spot) => {
          const img = document.createElement("img");
          img.className = "sticker";
          img.src = "/media/" + file;
          img.alt = name + (patternLoc || "");
          img.style.left = spot.x + "%";
          img.style.top = spot.y + "%";
          img.style.opacity = String(opacity);
          pins.appendChild(img);
        });
      }
    }
    if (!hasJudgment) return;
    const text = patternLoc ? `${name} · ${patternLoc}` : name;
    const ax = org.spots.reduce((s, p) => s + p.x, 0) / org.spots.length;
    const ay = org.spots.reduce((s, p) => s + p.y, 0) / org.spots.length;
    labelEntries.push({
      key: org.key,
      text,
      spots: org.spots.slice(),
      ax,
      ay,
    });
  });

  // Side callouts on figure margins with short leaders (zh/en/ja/ko).
  if (labelEntries.length) {
    placeOrganSideLabels(mapEl, labelHost, svg, labelEntries);
  }
}

function frameBox(cell) {
  const box = cell && cell.box;
  if (box && box.right > box.left && box.bottom > box.top) return box;
  const row = cell ? Number(cell.row) || 0 : 0;
  const col = cell ? Number(cell.col) || 0 : 0;
  return { left: col / 3, top: row / 4, right: (col + 1) / 3, bottom: (row + 1) / 4 };
}

function placeFrame(el, box) {
  el.style.left = (box.left * 100) + "%";
  el.style.top = (box.top * 100) + "%";
  el.style.width = ((box.right - box.left) * 100) + "%";
  el.style.height = ((box.bottom - box.top) * 100) + "%";
}

function stripWhere(part) {
  const band = part.part === "upper" ? "上" : part.part === "lower" ? "下" : "";
  const side = part.side === "left" ? "左" : part.side === "right" ? "右" : part.side === "middle" ? "中" : "";
  return band + side;
}

function syncFaceDetailFold(hasContent) {
  const fold = document.getElementById("face-detail-fold");
  if (!fold) return;
  if (!canShowDetailFold() || !hasContent) {
    fold.open = false;
    fold.classList.add("hidden");
    fold.setAttribute("hidden", "");
    fold.style.display = "none";
    return;
  }
  fold.removeAttribute("hidden");
  fold.style.display = "";
  fold.classList.remove("hidden");
}

function renderFaceGrid(grid, previewUrl) {
  const wrap = document.getElementById("face-grid-wrap");
  if (!canShowDetailFold() || !grid || !grid.cells) {
    hideDesignerEl(wrap);
    syncFaceDetailFold(false);
    return;
  }
  lastFaceGrid = grid;
  unlockDesignerEl(wrap);
  wrap.classList.remove("hidden");
  syncFaceDetailFold(true);
  const img = document.getElementById("face-preview");
  if (previewUrl) {
    img.src = previewUrl;
    img.classList.remove("hidden");
  } else if (!img.src) {
    img.removeAttribute("src");
  }
  const overlay = document.getElementById("face-grid-overlay");
  overlay.innerHTML = "";
  const orderedCells = [...grid.cells].sort((a, b) => (a.row - b.row) || (a.col - b.col) || (a.id - b.id));
  orderedCells.forEach((cell) => {
    const strips = (cell.split || []).filter((part) => part.box);
    if (strips.length) {
      strips.forEach((part) => {
        const strip = document.createElement("div");
        strip.className = "face-cell strip";
        placeFrame(strip, part.box);
        const where = stripWhere(part);
        strip.innerHTML = `<strong>${localizeTcmText(part.organs || "")}</strong>${where ? " " + where : ""}<br>${localizeTcmText(part.bias || "")}`;
        overlay.appendChild(strip);
      });
      return;
    }
    const box = document.createElement("div");
    box.className = "face-cell" + (cell.split ? " split" : "");
    placeFrame(box, frameBox(cell));
    if (cell.split) {
      cell.split.forEach((part) => {
        const half = document.createElement("div");
        half.className = "half";
        const tag = part.part === "upper" ? "上" : "下";
        const lab = part.lab ? `L${Math.round(part.lab.L)} a${part.lab.a >= 0 ? "+" : ""}${Math.round(part.lab.a)} b${part.lab.b >= 0 ? "+" : ""}${Math.round(part.lab.b)}` : "";
        half.innerHTML = `<strong>8${tag}</strong> ${localizeTcmText(part.organs || "")}<br>${lab}<br>${localizeTcmText(part.bias || "")}`;
        box.appendChild(half);
      });
    } else {
      box.innerHTML = `<strong>${cell.id}</strong> ${localizeTcmText(cell.organs || "")}<br>${localizeTcmText(cell.name || "")}<br>${cell.lab_text || ""}<br>${localizeTcmText(cell.bias || "")}`;
    }
    overlay.appendChild(box);
  });
  const flagBox = document.getElementById("face-lab-flags");
  if (flagBox) {
    const flags = (grid.flags || []).filter((item) => showsFemaleOrgans() || !String(item.text || "").includes("子宮"));
    if (flags.length) {
      flagBox.textContent = localizeTcmText(
        flags.map((item) => item.text).join("；") + "（教學示範）"
      );
      flagBox.classList.remove("hidden");
    } else {
      flagBox.textContent = "";
      flagBox.classList.add("hidden");
    }
  }
  const complexion = grid.complexion || {};
  const now = document.getElementById("complexion-now");
  const bias = stripColorMeasurementProse(complexion.bias || "");
  const interp = stripColorMeasurementProse(complexion.interpretation || "");
  now.textContent = (bias || interp)
    ? localizeTcmText(`臉色：${bias || interp}${interp && interp !== bias ? ` → ${interp}` : ""}`)
    : "";
  const list = document.getElementById("face-cells-list");
  list.innerHTML = "";
  const ordered = [...grid.cells].sort((a, b) => a.id - b.id);
  ordered.forEach((cell) => {
    const card = document.createElement("div");
    card.className = "face-cell-card";
    const splitHtml = (cell.split || [])
      .map((part) => {
        const where = stripWhere(part);
        const title = where ? `${where}${part.organs}` : (part.organs || "");
        const meaning = stripColorMeasurementProse(part.meaning || part.bias || "");
        return `<div><span class="swatch" style="background:${part.hex}"></span>${localizeTcmText(`${title} ${meaning}`)}</div>`;
      })
      .join("");
    const reading = stripColorMeasurementProse(cell.reading || cell.bias || "");
    const interpretation = stripColorMeasurementProse(cell.interpretation || "");
    card.innerHTML = `<div><span class="swatch" style="background:${cell.hex}"></span><b>${localizeTcmText(`第 ${cell.id} 格 ${cell.name || ""}`)}</b>（${localizeTcmText(cell.organs || "")}）</div>
      <div>${localizeTcmText(reading)}</div>
      <div>${localizeTcmText(interpretation)}</div>${splitHtml}`;
    list.appendChild(card);
  });
}

function syncTongueDetailFold(grid) {
  const fold = document.getElementById("tongue-detail-fold");
  if (!fold) return;
  if (!canShowDetailFold()) {
    fold.open = false;
    fold.classList.add("hidden");
    fold.setAttribute("hidden", "");
    fold.style.display = "none";
    return;
  }
  fold.removeAttribute("hidden");
  fold.style.display = "";
  const hasTongue = Boolean(grid && grid.cells && grid.cells.length);
  const colorLabel = (document.getElementById("color-label") || {}).textContent || "";
  const colorHex = (document.getElementById("color-hex") || {}).textContent || "";
  const hasColor = Boolean(String(colorLabel).trim() || String(colorHex).trim());
  if (hasTongue || hasColor) fold.classList.remove("hidden");
  else fold.classList.add("hidden");
}

function renderTongueGrid(grid, previewUrl) {
  const wrap = document.getElementById("tongue-grid-wrap");
  if (!canShowDetailFold() || !grid || !grid.cells) {
    hideDesignerEl(wrap);
    syncTongueDetailFold(null);
    return;
  }
  lastTongueGrid = grid;
  unlockDesignerEl(wrap);
  wrap.classList.remove("hidden");
  syncTongueDetailFold(grid);
  const img = document.getElementById("tongue-preview");
  if (previewUrl) {
    img.src = previewUrl;
    img.classList.remove("hidden");
  } else if (!img.src) {
    img.removeAttribute("src");
  }
  const overlay = document.getElementById("tongue-grid-overlay");
  overlay.innerHTML = "";
  (grid.cells || []).forEach((cell) => {
    const box = document.createElement("div");
    box.className = "tongue-zone";
    box.style.left = (cell.left * 100) + "%";
    box.style.top = (cell.top * 100) + "%";
    box.style.width = ((cell.right - cell.left) * 100) + "%";
    box.style.height = ((cell.bottom - cell.top) * 100) + "%";
    const bias = stripColorMeasurementProse(cell.bias || "");
    box.innerHTML = `<strong>${localizeTcmText(cell.label || "")}</strong> ${localizeTcmText(cell.organs || "")}<br>${localizeTcmText(cell.anatomy || "")}<br>${localizeTcmText(bias)}`;
    overlay.appendChild(box);
  });
  const flagEl = document.getElementById("tongue-tip-flag");
  if (flagEl) {
    const bits = [];
    if (grid.tip_heat_flag && grid.tip_heat_flag_text) {
      bits.push(stripColorMeasurementProse(grid.tip_heat_flag_text));
    }
    if (grid.liver_side_flag_text) bits.push(stripColorMeasurementProse(grid.liver_side_flag_text));
    if (grid.root_flag_text) bits.push(stripColorMeasurementProse(grid.root_flag_text));
    if (bits.length) {
      flagEl.textContent = localizeTcmText(bits.filter(Boolean).join(" "));
      flagEl.classList.remove("hidden");
    } else {
      flagEl.textContent = "";
      flagEl.classList.add("hidden");
    }
  }
  const coating = grid.coating || {};
  const now = document.getElementById("tongue-coat-now");
  const coatLine = stripColorMeasurementProse(
    coating.interpretation
      || (coating.bias ? `${coating.bias} → ${coating.meaning || ""}` : "")
      || grid.sixth_note
      || ""
  );
  now.textContent = coatLine ? localizeTcmText(`舌苔：${coatLine}`) : "";
  const list = document.getElementById("tongue-cells-list");
  list.innerHTML = "";
  (grid.cells || []).forEach((cell) => {
    const card = document.createElement("div");
    card.className = "face-cell-card";
    const reading = stripColorMeasurementProse(cell.reading || cell.bias || "");
    const interpretation = stripColorMeasurementProse(cell.interpretation || "");
    card.innerHTML = `<div><span class="swatch" style="background:${cell.hex}"></span><b>${localizeTcmText(`${cell.label || ""} ${cell.organs || ""}`.trim())}</b>（${localizeTcmText(cell.anatomy || "")}）</div>
      <div>${localizeTcmText(reading)}</div>
      <div>${localizeTcmText(interpretation)}</div>`;
    list.appendChild(card);
  });
  if (coating.bias) {
    const card = document.createElement("div");
    card.className = "face-cell-card";
    const reading = stripColorMeasurementProse(coating.reading || `${coating.bias} → ${coating.meaning || ""}`);
    const interpretation = stripColorMeasurementProse(coating.interpretation || "");
    card.innerHTML = `<div><span class="swatch" style="background:${coating.hex}"></span><b>${localizeTcmText("舌苔")}</b>（${localizeTcmText("胃／膽／大腸")}）</div>
      <div>${localizeTcmText(reading)}</div>
      <div>${localizeTcmText(interpretation)}</div>`;
    list.appendChild(card);
  }
}

function renderComplexionHistory(records) {
  complexionHistory = (records || [])
    .filter((row) => row.complexion_label || (row.face_grid && row.face_grid.complexion))
    .map((row) => {
      const complexion = (row.face_grid && row.face_grid.complexion) || {};
      return {
        date: (row.record_date || "").toString().replace("T", " ").slice(0, 19),
        label: row.complexion_label || complexion.bias || "",
        hex: row.complexion_hex || complexion.hex || "",
        pattern: complexion.pattern || "",
      };
    });
  const box = document.getElementById("complexion-history");
  if (!box) return;
  if (!complexionHistory.length) {
    box.textContent = "尚無臉色紀錄";
    return;
  }
  const rows = complexionHistory
    .map((item) => `<tr><td>${item.date}</td><td><span class="swatch" style="background:${item.hex};width:14px;height:14px;border-radius:50%;display:inline-block;vertical-align:middle;margin-right:6px;border:1px solid #ccc"></span>${item.hex}</td><td>${item.label}</td><td>${item.pattern}</td></tr>`)
    .join("");
  box.innerHTML = `<table><thead><tr><th>日期</th><th>臉色色碼</th><th>偏色</th><th>證型傾向</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function isRealOrganScore(score) {
  const n = Number(score);
  return Number.isFinite(n) && n >= 1 && n <= 10;
}

function shownScore(score) {
  return isRealOrganScore(score) ? String(Math.round(Number(score))) : "—";
}

/** Server missing_source_prompts, or a sensible local fallback by organ key. */
function organShootPrompt(result, org) {
  const oh = (result && result.organ_health) || {};
  const prompts = oh.missing_source_prompts || {};
  if (prompts[org.score]) return String(prompts[org.score]);
  if (prompts[org.key]) return String(prompts[org.key]);
  const info = (oh.organs || {})[org.key];
  if (info && info.shoot_prompt) return String(info.shoot_prompt);
  if (info && Number(info.n_sources) === 0 && info.composite == null) {
    // Fall through to defaults below.
  } else if (isRealOrganScore(result && result.scores ? result.scores[org.score] : result && result[org.score])) {
    return "";
  }
  const defaults = {
    heart: "請拍攝臉／舌以便判讀",
    liver: "請拍攝臉／舌／大便以便判讀",
    spleen: "請拍攝臉／舌／大便以便判讀",
    stomach: "請拍攝臉／舌／大便以便判讀",
    lung: "請拍攝臉／舌以便判讀",
    kidney: "請拍攝臉／舌／尿尿以便判讀",
    gallbladder: "請拍攝臉／舌／大便以便判讀",
    large_intestine: "請拍攝臉／舌／大便以便判讀",
    small_intestine: "請拍攝臉／舌／大便以便判讀",
    bladder: "請拍攝尿尿以便判讀",
    uterus: "請拍攝臉／舌以便判讀",
  };
  return defaults[org.key] || "請拍攝以便判讀";
}

function hidesSpleenStomachPatternList(text) {
  const value = String(text || "").trim();
  if (!value || SPLEEN_STOMACH_PATTERNS.includes(value)) return Boolean(value);
  if (value.startsWith("脾與胃證型分開計分")) return true;
  const counted = value.match(/^症狀「[\s\S]*」分開計入(.+)$/);
  if (!counted) return false;
  const parts = counted[1].split("、").map((part) => part.trim()).filter(Boolean);
  return parts.length > 0 && parts.every((part) => SPLEEN_STOMACH_PATTERNS.includes(part));
}

function patternLabel(score, pattern) {
  if (!isRealOrganScore(score)) return "";
  const n = Number(score);
  let zh = "";
  if (n >= 8) zh = "健康";
  else if (n === 5 && (pattern === "未定" || pattern == null || pattern === "")) zh = "待觀察";
  else zh = pattern || "";
  if (!zh) return "";
  return typeof localizeTcmText === "function" ? localizeTcmText(zh) : zh;
}

function organDisplayName(org) {
  if (!org) return "";
  if (typeof organUiLabel === "function") {
    const fromKey = organUiLabel(org.key);
    if (fromKey) return fromKey;
    const fromName = organUiLabel(org.name);
    if (fromName) return fromName;
  }
  return org.name || org.key || "";
}

function renderScoreCards(result) {
  const scores = document.getElementById("scores");
  if (!scores || !result) return;
  scores.innerHTML = "";
  visibleOrgans().forEach((org) => {
    const div = document.createElement("div");
    div.className = "score";
    const name = organDisplayName(org);
    const score = result.scores ? result.scores[org.score] : result[org.score];
    const rawPattern = result.patterns ? result.patterns[org.pattern] : result[org.pattern];
    if (!isRealOrganScore(score)) {
      const prompt = organShootPrompt(result, org);
      const promptLoc = typeof localizeTcmText === "function" ? localizeTcmText(prompt) : prompt;
      div.classList.add("score-missing");
      div.innerHTML = `<span>${name}</span><b class="shoot-prompt">${promptLoc}</b>`;
      scores.appendChild(div);
      return;
    }
    div.innerHTML = `<span>${name}</span><b>${shownScore(score)}</b><small>${patternLabel(score, rawPattern)}</small>`;
    scores.appendChild(div);
  });
}

function briefCircleLine(note, kind) {
  if (!note || typeof note !== "object") return "";
  // day_modalities.<kind>.note holds class; legacy callers may pass note or class itself.
  const hit = (note.note && note.note.class) || note.class || note.note || note;
  const label = String((hit && hit.label) || "").trim();
  if (!label) return "";
  const tag = kind === "urine" ? "尿尿" : "大便";
  // Stool nearest-standard: show class +「接近判定標準」, never「無法對照」.
  const nearStd = Boolean(
    hit &&
      (hit.near_standard ||
        label.includes("接近判定標準"))
  );
  if (nearStd && kind !== "urine") {
    const abnormal = Boolean(hit && hit.abnormal);
    return abnormal
      ? `${tag}：需留意 — ${label}`
      : `${tag}：正常 — ${label}`;
  }
  const outside = Boolean(
    hit &&
      (hit.id === "outside_palette" ||
        (hit.far_from_palette && !nearStd))
  );
  if (outside) {
    const hint = String((hit && hit.hint) || "").trim();
    return hint
      ? `${tag}：無法對照 — ${label}（${hint.slice(0, 48)}）`
      : `${tag}：無法對照 — ${label}`;
  }
  const abnormal = Boolean(hit && hit.abnormal);
  const confirm = String((hit && hit.confirm) || "").trim();
  const confirmHint =
    confirm === "diet_or_drug_matte_black" || confirm === "clear_water_diet_red"
      ? "（染色較可能）"
      : confirm === "pink_water_fresh_blood"
        ? "（水液偏粉紅）"
        : confirm === "glossy_tar_like"
          ? "（偏油亮）"
          : "";
  return abnormal
    ? `${tag}：需留意 — ${label}${confirmHint}`
    : `${tag}：正常 — ${label}`;
}

/** Face Lab teaching lines must not appear under 食療整理 / findings. */
function isFaceColorTeachingFinding(text) {
  const s = String(text || "");
  return (
    s.startsWith("教學正常值") ||
    s.includes("臉色分數") ||
    s.includes("ΔE*/20") ||
    s.includes("8–10 健康") ||
    s.includes("8-10 健康")
  );
}

/** Drop Lab / YCrCb measurement asides; keep short TCM conclusion words. */
function stripColorMeasurementProse(text) {
  let s = String(text || "").trim();
  s = s.replace(/（[^）]*(?:Cr|Cb|Δ[CELab\*]|ΔE|L\*|a\*|b\*|YCrCb|CIELAB|教學|色澤|健康分|#(?:[0-9A-Fa-f]{6}))[^）]*）/g, "");
  s = s.replace(/\([^)]*(?:Cr|Cb|Δ[CELab\*]|ΔE|L\*|a\*|b\*|YCrCb|CIELAB|#(?:[0-9A-Fa-f]{6}))[^)]*\)/g, "");
  s = s.replace(/#[0-9A-Fa-f]{6}/g, "");
  s = s.replace(/\s*[Δ]?Cr\s*[-+]?\d+(\.\d+)?/g, "");
  s = s.replace(/\s*[Δ]?Cb\s*[-+]?\d+(\.\d+)?/g, "");
  s = s.replace(/[Δ]?L\*\s*[=:]?\s*[-+]?\d+(\.\d+)?/g, "");
  s = s.replace(/[Δ]?[ab]\*\s*[=:]?\s*[-+]?\d+(\.\d+)?/g, "");
  s = s.replace(/ΔE\*?\/?\d*/g, "");
  s = s.replace(/／a\*/g, "");
  s = s.replace(/(?:L\*|a\*|b\*|YCrCb|CIELAB)/g, "");
  s = s.replace(/\s{2,}/g, " ").trim();
  return s.replace(/^[，,／/\s→\-]+|[，,／/\s→\-]+$/g, "");
}

/** Regional tongue zone lines (上中下左右／舌尖Δa*) — detail only. */
function isTongueRegionalFinding(text) {
  const s = String(text || "");
  if (!s) return false;
  const markers = [
    "（脾胃／舌中）", "（心肺／舌尖）", "（腎／舌根）",
    "（肝膽／舌邊）", "／舌中）", "／舌尖）", "／舌根）", "／舌邊）",
    "舌尖−舌中", "舌尖-舌中", "心肺區偏紅", "上區舌質",
    "上（腎", "中（脾胃", "下（心肺", "左（肝膽", "右（肝膽",
  ];
  if (markers.some((m) => s.includes(m))) return true;
  return /^[上下中左右]（[^）]+）/.test(s);
}

/**
 * Face/tongue grid-cell teaching (第N格 / 第9、11格…).
 * Designer-only detail; never on normal-user judgment summary.
 */
function isGridCellFinding(text) {
  const s = String(text || "");
  // Multi-id: 第9、11格黃褐斑； single: 第8格下半； spaced: 第 5 格
  return /第\s*\d+(?:\s*[、，,]\s*\d+)*\s*格/.test(s);
}

/**
 * Long face/tongue/stool/urine teaching bullets → 「細部說明」 only.
 * Short conclusions stay on the main findings list / circle panel.
 */
function isLongTeachingDetailFinding(text) {
  const s = String(text || "").trim();
  if (!s) return false;
  if (isFaceColorTeachingFinding(s)) return true;
  if (isGridCellFinding(s)) return true;
  if (
    s.includes("ΔCr") || s.includes("ΔCb") || s.includes("L*") ||
    s.includes("a*") || s.includes("b*") || s.includes("YCrCb")
  ) return true;
  if (/\bCr\s*[-+]?\d/.test(s) || /\bCb\s*[-+]?\d/.test(s)) return true;
  if (
    /^(面色|臉色|唇|額頭)/.test(s) ||
    s.includes("滿面") || s.includes("兩頰") || s.includes("下頜") ||
    s.includes("白睛") || s.includes("眼眥") || s.includes("眼瞼") || s.includes("瞼內")
  ) return true;
  if (
    s.includes("未見明顯偏色") || s.includes("未見全臉色偏") || s.includes("未見明顯色差")
  ) return true;
  if (isTongueRegionalFinding(s)) return true;
  if (
    s.startsWith("舌質") || s.startsWith("舌苔") || s.startsWith("舌苔（") ||
    s.startsWith("黃苔") || s.startsWith("白苔") || s.startsWith("剝苔") ||
    s.startsWith("焦黃") || s.startsWith("黑灰苔") || s.startsWith("光剝")
  ) return true;
  if (s.includes("舌質") || s.includes("舌苔") || (s.includes("舌") && s.includes("→"))) {
    // Keep ultra-short 「舌：…」 conclusions on summary when already brief.
    if (/^舌[：:]/.test(s) && s.length <= 24 && !s.includes("教學")) return false;
    return true;
  }
  if (s.startsWith("大便色觀察")) return true;
  if (s.startsWith("大便") && (s.includes("臟腑聯想") || s.includes("飲食／藥物") || s.includes("混淆"))) {
    return true;
  }
  if (s === DYE_CONFUSION_NOTE || s.startsWith("火龍果,") || s.startsWith("火龍果，")) return true;
  if (s.includes("火龍果") && (s.includes("染色") || s.includes("混淆"))) return true;
  if (
    s.includes("取景限制") || s.includes("泡沫時序限制") || s.includes("泡沫：面積比") ||
    s.includes("GLCM") || s.includes("泡沫衰減")
  ) return true;
    if (
    s.includes("Steatorrhea") || s.includes("帶油光教學") || s.includes("油光線索") ||
    s.includes("大便外觀帶油光") || s.includes("浮水／水面線")
  ) return true;
  if (
    s.includes("紅色確認") || s.includes("綠色確認") || s.includes("灰白確認") ||
    s.includes("周圍水液") || s.includes("教育提醒") || s.includes("就醫參考")
  ) return true;
  if (s === "教學示範，非診斷" || s === "教學示範，非中醫診斷") return true;
  // Long stool/urine teaching prose with teaching tag; keep brief status lines.
  if (s.includes("教學示範") && s.length > 48) {
    if (/^(大便|尿尿)[：:]\s*(正常|需留意|無法對照)/.test(s) && s.length <= 56) return false;
    return true;
  }
  if (/^(尿尿|大便)[：:]/.test(s) && s.length > 56) return true;
  return false;
}

function isFaceGateJargon(text) {
  const s = String(text || "");
  return ["門檻", "對比", "擴散", "訊號", "未達", "局部對比"].some((t) => s.includes(t));
}

/** Strip tip parentheticals from day-summary lines; keep underlying judgment. */
function stripSummaryTipParens(text) {
  let s = String(text || "").trim();
  if (!s) return "";
  const tip = /[（(]\s*(?:與臉色不一致\s*[，,]\s*暫[時待]觀察|與臉色相符|面舌相符(?:\s*[，,]\s*並參考特殊疾病)?|面舌與特殊疾病／今日感覺相符|面舌與今日感覺相符|與特殊疾病／今日感覺相符|與特殊疾病相符|與今日感覺相符)\s*[）)]/g;
  let prev = null;
  while (prev !== s) {
    prev = s;
    s = s.replace(tip, "");
  }
  return s.replace(/[ \t]{2,}/g, " ").replace(/^[ 、，,]+|[ 、，,]+$/g, "");
}

function normalizeFaceOrganBrief(text) {
  let brief = stripSummaryTipParens(String(text || "").trim());
  brief = brief.replace(/^臉(?:色)?[：:]\s*/, "").trim();
  if (brief.includes("臉色簡結")) {
    const m = brief.match(/臉色簡結[：:]\s*(.+)$/);
    brief = m ? m[1].trim() : "";
  }
  const empty = new Set(["", "未見明顯偏色", "未見全臉色偏", "未見明顯色差", "接近基本色", "基本色", "臉色基準"]);
  if (empty.has(brief)) return "";
  const organish = /實熱|虛熱|實寒|虛寒|寒濕|濕熱|濕氣|陰虛|陽虛|血虛|寒凝|肺|心|肝|膽|脾|胃|腎|腸|膀胱|子宮/.test(brief);
  return organish ? brief : "";
}

function attachFaceOrganBriefWhenEmpty(core, briefSrc) {
  let cleaned = stripSummaryTipParens(String(core || "").trim()) || "未見明顯偏色";
  cleaned = cleaned.replace(/^臉[色]?[：:]\s*/, "").trim() || "未見明顯偏色";
  if (cleaned.includes("臉色簡結") || cleaned.startsWith("未見明顯偏色")) {
    const unwrapped = normalizeFaceOrganBrief(cleaned);
    if (unwrapped) return unwrapped;
    if (cleaned !== "未見明顯偏色" && !cleaned.includes("臉色簡結")) return cleaned;
    cleaned = "未見明顯偏色";
  }
  if (cleaned !== "未見明顯偏色") return cleaned;
  const brief = normalizeFaceOrganBrief(briefSrc || "");
  if (!brief) return cleaned;
  return brief;
}

/** Short face conclusions: prefer organ summary (肺實熱、腸胃實熱…) over bias / gate jargon. */
function faceFinalConclusions(result) {
  const out = [];
  const complexion =
    (result && result.face_grid && result.face_grid.complexion) ||
    (result && result.complexion) ||
    {};
  const dm = ((result && result.organ_health) || {}).day_modalities || {};
  const organBrief = normalizeFaceOrganBrief(
    complexion.organ_brief || complexion.organ_summary || complexion.interpretation || ""
  );
  const candidates = [
    complexion.organ_summary,
    complexion.interpretation,
    dm.face && dm.face.color_label,
    complexion.bias,
  ]
    .map((v) => stripSummaryTipParens(stripColorMeasurementProse(String(v || "").trim())))
    .filter(Boolean)
    .filter((s) => !isFaceGateJargon(s))
    .filter((s) => s !== "基本色" && s !== "色差基準" && s !== "臉色基準");
  // Never fall back to grid-cell / teaching prose as the short face line.
  let hit = candidates.find((s) =>
    s === "未見明顯偏色" ||
    s === "未見全臉色偏" ||
    s.startsWith("未見明顯偏色") ||
    s === "臉色已測" ||
    s === "已測" ||
    (!isLongTeachingDetailFinding(s) && s.length <= 64)
  ) || candidates.find((s) => !isLongTeachingDetailFinding(s)) || "";
  if (hit === "臉色已測" || hit === "已測") hit = "已測";
  hit = hit.replace(/^臉[色]?[：:]\s*/, "").trim();
  if (isLongTeachingDetailFinding(hit)) hit = "";
  hit = attachFaceOrganBriefWhenEmpty(hit, organBrief || hit);
  if (hit) {
    out.push(localizeTcmText(hit.startsWith("臉") ? hit : `臉：${hit}`));
  }
  const lip = String(
    (result && result.region_colors && result.region_colors.lip_color) || ""
  ).trim();
  if (lip) {
    const short = stripSummaryTipParens(
      stripColorMeasurementProse(lip.replace(/^唇/, "").trim())
    );
    if (short && !isFaceGateJargon(short)) out.push(localizeTcmText(`唇：${short}`));
  }
  return out;
}

/** Short tongue conclusions only (舌質 + 舌苔). */
function tongueFinalConclusions(result) {
  const out = [];
  const colors = (result && result.region_colors) || {};
  const bodyRaw = colors.tongue_body_color || (result && result.tongue_body_color) || "";
  const coatRaw = colors.tongue_coat_color || (result && result.tongue_coat_color) || "";
  const body = stripSummaryTipParens(stripColorMeasurementProse(bodyRaw));
  const coat = stripSummaryTipParens(stripColorMeasurementProse(coatRaw));
  if (body) out.push(localizeTcmText(`舌質：${body}`));
  if (coat) out.push(localizeTcmText(`舌苔：${coat}`));
  if (out.length) return out;
  const dm = ((result && result.organ_health) || {}).day_modalities || {};
  const label = String((dm.tongue && dm.tongue.color_label) || "").trim();
  if (!label || isTongueRegionalFinding(label)) return out;
  if (label.includes("舌質") || label.includes("舌苔") || label.includes("→") || label.includes("苔")) {
    // Prefer 「；」 so 「近淡紅舌／薄白苔」does not steal the coat half.
    const parts = label.split(/[；;]/).map((p) => p.trim()).filter(Boolean);
    if (parts.length >= 2) {
      const bodyPart = stripSummaryTipParens(
        stripColorMeasurementProse(
          parts.find((p) => p.includes("舌質") || p.startsWith("舌")) || parts[0]
        )
      );
      const coatPart = stripSummaryTipParens(
        stripColorMeasurementProse(
          parts.find(
            (p) =>
              p.includes("舌苔") ||
              p.startsWith("苔") ||
              (p.includes("苔") && !p.includes("舌質"))
          ) || parts[1]
        )
      );
      out.push(localizeTcmText(bodyPart.startsWith("舌質") ? bodyPart : `舌質：${bodyPart}`));
      out.push(
        localizeTcmText(
          coatPart.startsWith("舌苔")
            ? coatPart
            : coatPart.startsWith("苔")
              ? `舌苔：${coatPart}`
              : `舌苔：${coatPart}`
        )
      );
    } else {
      const short = stripSummaryTipParens(stripColorMeasurementProse(label));
      out.push(localizeTcmText(short.startsWith("舌") ? short : `舌：${short}`));
    }
  }
  return out;
}

/** Drop oily-shine scores / thresholds / clues; keep a plain condition line. */
function rewriteOilyShineFinding(text) {
  const s = String(text || "").trim();
  if (!s) return "";
  if (
    s.includes("油光線索") ||
    s.includes("表面高光比") ||
    s.includes("油光／淡脂線索") ||
    s.includes("油光/淡脂線索")
  ) {
    return "";
  }
  if (
    s.includes("帶油光教學") ||
    s.includes("Steatorrhea Score") ||
    (s.includes("油光") && s.includes("門檻")) ||
    (s.includes("油光") && s.includes("Score"))
  ) {
    return "大便外觀帶油光：胰臟／膽囊／小腸（教學示範，非診斷）";
  }
  return s;
}

function sanitizeOilyShineFindings(list) {
  const out = [];
  const seen = new Set();
  (Array.isArray(list) ? list : []).forEach((item) => {
    const line = rewriteOilyShineFinding(item);
    if (!line || seen.has(line)) return;
    seen.add(line);
    out.push(line);
  });
  return out;
}

/** Partition API findings into short summary lines vs expandable detail bullets. */
function splitFindingsForDisplay(result) {
  const raw = sanitizeOilyShineFindings(result && result.findings);
  const summary = [];
  const detail = [];
  const seen = new Set();
  const pushUnique = (list, text) => {
    const line = stripSummaryTipParens(withoutUterusStatement(String(text || "").trim()));
    if (!line || hidesSpleenStomachPatternList(line)) return;
    if (seen.has(line)) return;
    seen.add(line);
    list.push(line);
  };

  faceFinalConclusions(result).forEach((t) => pushUnique(summary, t));
  tongueFinalConclusions(result).forEach((t) => pushUnique(summary, t));

  const oh = (result && result.organ_health) || {};
  const su = oh.stool_urine || {};
  const dm = oh.day_modalities || {};
  const stoolNote =
    (result && result.stool) || su.stool || (dm.stool && (dm.stool.note || dm.stool.class)) || null;
  const urineNote =
    (result && result.urine) || su.urine || (dm.urine && (dm.urine.note || dm.urine.class)) || null;
  const stoolBrief = briefCircleLine(stoolNote, "stool");
  const urineBrief = briefCircleLine(urineNote, "urine");
  if (stoolBrief) pushUnique(summary, stoolBrief);
  if (urineBrief) pushUnique(summary, urineBrief);

  raw.forEach((text) => {
    const s = String(text || "").trim();
    if (!s) return;
    if (isLongTeachingDetailFinding(s)) {
      pushUnique(detail, s);
      return;
    }
    // Avoid duplicating brief stool/urine already emitted as short conclusions.
    if (/^(大便|尿尿)[：:]/.test(s) && (stoolBrief || urineBrief)) {
      if (isLongTeachingDetailFinding(s) || s.length > 40) {
        pushUnique(detail, s);
        return;
      }
      return;
    }
    pushUnique(summary, s);
  });

  if ((stoolBrief || urineBrief) && !detail.some((t) => t.includes("火龍果") || t === DYE_CONFUSION_NOTE)) {
    pushUnique(detail, DYE_CONFUSION_NOTE);
  }
  return { summary, detail };
}

function findingsFromDayModalities(organHealth) {
  const dm = (organHealth && organHealth.day_modalities) || {};
  const out = [];
  for (const key of ["face", "tongue", "stool", "urine", "pulse"]) {
    const block = dm[key];
    if (!block || typeof block !== "object") continue;
    const list = Array.isArray(block.findings) ? block.findings : [];
    list.forEach((t) => {
      const s = String(t || "").trim();
      if (s) out.push(s);
    });
  }
  return sanitizeOilyShineFindings(out);
}

/** Official MST Lab anchors (same table as app/mst.py) — nearest CIE76 → 1–10. */
const MST_LAB_ANCHORS = [
  [1, 94.2, 1.5, 5.4],
  [2, 92.3, 2.1, 7.3],
  [3, 93.1, 0.2, 14.2],
  [4, 87.6, 0.5, 17.8],
  [5, 77.9, 3.5, 23.1],
  [6, 55.1, 7.8, 26.7],
  [7, 42.5, 12.3, 20.5],
  [8, 30.7, 11.7, 13.3],
  [9, 21.1, 2.7, 6.0],
  [10, 14.6, 1.5, 3.5],
];

/** MST 1–10 from analyze payload, day_modalities.face, or stored face_grid Lab. */
function mstFromFacePayload(result) {
  if (!result || typeof result !== "object") return null;
  const direct = Number(result.mst);
  if (Number.isFinite(direct) && direct >= 1 && direct <= 10) return Math.trunc(direct);
  const dmFace =
    (result.organ_health &&
      result.organ_health.day_modalities &&
      result.organ_health.day_modalities.face) ||
    null;
  const fromDm = Number(dmFace && dmFace.mst);
  if (Number.isFinite(fromDm) && fromDm >= 1 && fromDm <= 10) return Math.trunc(fromDm);
  const lab =
    (result.face_grid &&
      result.face_grid.complexion &&
      result.face_grid.complexion.lab) ||
    (dmFace && dmFace.lab) ||
    (result.complexion && result.complexion.lab) ||
    result.complexion_lab ||
    null;
  if (!lab || typeof lab !== "object") return null;
  const L = Number(lab.L);
  const a = Number(lab.a != null ? lab.a : lab.a_star);
  const b = Number(lab.b != null ? lab.b : lab.b_star);
  if (![L, a, b].every((n) => Number.isFinite(n))) return null;
  let bestId = null;
  let bestD = null;
  for (const [id, rL, rA, rB] of MST_LAB_ANCHORS) {
    const d = (L - rL) ** 2 + (a - rA) ** 2 + (b - rB) ** 2;
    if (bestD == null || d < bestD) {
      bestD = d;
      bestId = id;
    }
  }
  return bestId;
}

function updateCircleLinesFromResult(result) {
  if (!result) return;
  const oh = result.organ_health || {};
  const dm = oh.day_modalities || {};
  const su = oh.stool_urine || {};
  if (
    dm.face &&
    dm.face.color_label &&
    !isFaceGateJargon(dm.face.color_label) &&
    !isGridCellFinding(dm.face.color_label) &&
    !isLongTeachingDetailFinding(dm.face.color_label)
  ) {
    const faceLabel = String(dm.face.color_label).replace(/^臉[色]?[：:]\s*/, "").trim();
    lastDayLines.face = faceLabel.startsWith("臉") ? faceLabel : `臉：${faceLabel}`;
  } else {
    const faceHit = faceFinalConclusions(result)[0];
    if (faceHit) lastDayLines.face = faceHit;
  }
  // Prefer tongueFinalConclusions (舌質／舌苔); fall back to composite day label.
  const tongueHits = tongueFinalConclusions(result);
  if (tongueHits.length) {
    lastDayLines.tongue = tongueHits.join("\n");
  } else if (dm.tongue && dm.tongue.color_label) {
    lastDayLines.tongue = `舌：${dm.tongue.color_label}`;
  }
  const mstN = mstFromFacePayload(result);
  // Show MST whenever we have a value and today's face line (or face modality).
  const hasFace =
    !!lastDayLines.face ||
    !!(dm.face && (dm.face.color_label || dm.face.mst || dm.face.lab));
  if (mstN != null && hasFace) {
    lastDayLines.mst = `MST：${mstN}`;
  } else {
    lastDayLines.mst = "";
  }
  if (dm.pulse && (dm.pulse.present || (dm.pulse.findings || []).length)) {
    lastDayLines.pulse = "脈：已測";
  }
  const stoolNote =
    result.stool || su.stool || (dm.stool && (dm.stool.note || dm.stool.class)) || null;
  const urineNote =
    result.urine || su.urine || (dm.urine && (dm.urine.note || dm.urine.class)) || null;
  const stoolLine = briefCircleLine(stoolNote, "stool");
  const urineLine = briefCircleLine(urineNote, "urine");
  if (stoolLine) lastDayLines.stool = stoolLine;
  else if (dm.stool && dm.stool.color_label) lastDayLines.stool = `大便：${dm.stool.color_label}`;
  if (urineLine) lastDayLines.urine = urineLine;
  else if (dm.urine && dm.urine.color_label) lastDayLines.urine = `尿尿：${dm.urine.color_label}`;
  // Fallback: newest matching finding (re-shots append; first match was stale).
  if (Array.isArray(result.findings)) {
    let stoolHit = "";
    let urineHit = "";
    result.findings.forEach((t) => {
      const s = String(t || "");
      if (s.startsWith("大便")) stoolHit = s.split("（")[0].trim();
      if (s.startsWith("尿尿")) urineHit = s.split("（")[0].trim();
    });
    if (!lastDayLines.stool && stoolHit) lastDayLines.stool = stoolHit;
    if (!lastDayLines.urine && urineHit) lastDayLines.urine = urineHit;
  }
}

function renderCircleResultPanel() {
  // Photo judgments live only in #findings. The light-blue day box repeated those lines.
  const el = document.getElementById("circle-result");
  if (!el) return;
  el.textContent = "";
  el.classList.add("hidden");
  el.setAttribute("hidden", "");
  el.setAttribute("aria-hidden", "true");
}

function renderResult(result) {
  updateCircleLinesFromResult(result);
  renderCircleResultPanel();
  if (result.dominant_color) {
    document.getElementById("color-chip").style.background = result.dominant_color;
    // Hide #hex numeric teaching; swatch alone is enough.
    document.getElementById("color-hex").textContent = "";
  }
  const cct = result.color_temperature_k;
  const brightGain = result.brightness_gain;
  const lightBits = [];
  if (cct != null && cct !== "") lightBits.push(`色溫約 ${cct}K`);
  if (brightGain != null && brightGain !== "") {
    const g = Number(brightGain);
    if (Number.isFinite(g)) lightBits.push(`明暗校正 ×${g.toFixed(2)}`);
  }
  const lightNote = lightBits.length ? `（自動${lightBits.join("，")}）` : "";
  document.getElementById("color-label").textContent = " " + (result.color_label || "") + lightNote;
  syncTongueDetailFold(result.tongue_grid || lastTongueGrid);
  document.getElementById("disclaimer").textContent = result.disclaimer
    ? (typeof uiText === "function" ? uiText("dayCumulativeDisclaimer") : result.disclaimer)
    : "";
  const split = splitFindingsForDisplay(result);
  const findings = document.getElementById("findings");
  findings.innerHTML = "";
  const summaryLines = split.summary.slice();
  // Designer-only MST stays on the kept findings list (silent store for everyone else).
  if (isDesignerAccount()) {
    const mstN = mstFromFacePayload(result);
    if (mstN != null) summaryLines.push(`MST：${mstN}`);
  }
  summaryLines.forEach((line) => {
    const li = document.createElement("li");
    li.textContent = typeof localizeTcmText === "function" ? localizeTcmText(line) : line;
    findings.appendChild(li);
  });
  const detailFold = document.getElementById("findings-detail-fold");
  const detailList = document.getElementById("findings-detail");
  if (detailFold && detailList) {
    detailList.innerHTML = "";
    split.detail.forEach((line) => {
      const li = document.createElement("li");
      li.textContent = typeof localizeTcmText === "function" ? localizeTcmText(line) : line;
      detailList.appendChild(li);
    });
    if (!canShowDetailFold()) {
      detailFold.open = false;
      detailFold.classList.add("hidden");
      detailFold.setAttribute("hidden", "");
      detailFold.style.display = "none";
    } else {
      detailFold.removeAttribute("hidden");
      detailFold.style.display = "";
      if (split.detail.length) detailFold.classList.remove("hidden");
      else detailFold.classList.add("hidden");
    }
  }
  // Do not show diet_advice prose (食療整理：建議參考：…教學參考非診斷。).
  // Keep diet/acupoint search links and recipe chips below.
  const adviceEl = document.getElementById("advice");
  if (adviceEl) {
    adviceEl.textContent = "";
    adviceEl.classList.add("hidden");
    adviceEl.setAttribute("hidden", "");
  }
  const dietLinks = document.getElementById("diet-links") || document.getElementById("links");
  const acuLinks = document.getElementById("acupoint-links") || dietLinks;
  if (dietLinks) dietLinks.innerHTML = "";
  if (acuLinks && acuLinks !== dietLinks) acuLinks.innerHTML = "";
  const dietArticleQ = (result.diet_query || "").trim() || (() => {
    try {
      const u = new URL(result.diet_url || "", window.location.origin);
      return (u.searchParams.get("q") || "").trim();
    } catch (_err) {
      return "";
    }
  })();
  const dietVideoQ = (result.diet_video_query || "").trim() || (
    dietArticleQ ? `食譜 影片 ${dietArticleQ}` : ""
  );
  const dietArticle = result.diet_url || (dietArticleQ
    ? `https://www.google.com/search?q=${encodeURIComponent(dietArticleQ)}`
    : "");
  const dietVideo = result.diet_video_url || (dietVideoQ
    ? `https://www.google.com/search?tbm=vid&q=${encodeURIComponent(dietVideoQ)}`
    : "");
  if (dietLinks && dietArticle) {
    dietLinks.innerHTML += `<a href="${dietArticle}" target="_blank" rel="noreferrer">${uiText("dietLinkArticles")}</a>　`;
  }
  if (dietLinks && dietVideo) {
    dietLinks.innerHTML += `<a href="${dietVideo}" target="_blank" rel="noreferrer">${uiText("dietLinkVideos")}</a>　`;
  }
  renderDietSafeRecipes(Array.isArray(result.diet_recipes) ? result.diet_recipes : []);
  renderAffiliateCarousel();
  const acuImageQ = (result.acupoint_query || "").trim() || (() => {
    try {
      const u = new URL(result.acupoint_url || "", window.location.origin);
      return (u.searchParams.get("q") || "").trim();
    } catch (_err) {
      return "";
    }
  })();
  const acuVideoQ = (result.acupoint_video_query || "").trim() || (
    acuImageQ
      ? `穴道 影片 ${acuImageQ.replace(/^穴道\s+(?:照片|圖片)\s+/, "")}`
      : ""
  );
  const acuImages = result.acupoint_url || (acuImageQ
    ? `https://www.google.com/search?tbm=isch&q=${encodeURIComponent(acuImageQ)}`
    : "");
  const acuVideo = result.acupoint_video_url || (acuVideoQ
    ? `https://www.google.com/search?tbm=vid&q=${encodeURIComponent(acuVideoQ)}`
    : "");
  if (acuLinks && acuImages) {
    acuLinks.innerHTML += `<a href="${acuImages}" target="_blank" rel="noreferrer">${uiText("acupointLinkImages")}</a>　`;
  }
  if (acuLinks && acuVideo) {
    acuLinks.innerHTML += `<a href="${acuVideo}" target="_blank" rel="noreferrer">${uiText("acupointLinkVideos")}</a>`;
  }
  renderScoreCards(result);
  drawOrgans(result);
  if (result.face_preview) lastFacePreviewUrl = result.face_preview;
  if (result.tongue_preview) lastTonguePreviewUrl = result.tongue_preview;
  renderFaceGrid(result.face_grid, lastFacePreviewUrl);
  renderTongueGrid(result.tongue_grid, lastTonguePreviewUrl);
  refreshRecipeChoices({ keepSelection: selectedRecipeId != null }).catch(() => {});
}

let countryNames = [];
let recipeRows = [];
let selectedRecipeId = null;
let recipeByBody = false;

function recipeLocalizedName(row) {
  if (!row) return "";
  const lang = typeof getUiLang === "function" ? getUiLang() : "zh";
  const byLang = {
    zh: row.name_zh,
    en: row.name_en,
    ja: row.name_ja,
    ko: row.name_ko,
  };
  const preferred = String(byLang[lang] || "").trim();
  if (preferred) return preferred;
  // API list/full already localizes `name` for the request lang.
  return String(row.name || row.name_zh || row.name_en || row.name_ja || row.name_ko || "").trim();
}

function recipeLabel(row) {
  return recipeLocalizedName(row) + (row && row.benefit_match ? " ★" : "");
}

function syncRecipeGridCategoryLabels() {
  const catSel = document.getElementById("recipe-grid-category");
  if (!catSel) return;
  const keep = normalizeRecipePickerCategory(catSel.value || "餐點");
  Array.from(catSel.options).forEach((opt) => {
    const key = opt.getAttribute("data-i18n");
    if (key && typeof uiText === "function") opt.textContent = uiText(key);
  });
  catSel.value = keep;
}

function countryPrefixMatch(label, query) {
  const name = String(label || "");
  const q = String(query || "").trim();
  if (!q) return true;
  return name.toLowerCase().startsWith(q.toLowerCase());
}

function recipeTextMatch(label, query) {
  const name = String(label || "").toLowerCase();
  const q = String(query || "").trim().toLowerCase();
  if (!q) return true;
  return name.includes(q);
}

function judgmentField(result, bucket, key) {
  if (!result) return undefined;
  const nested = result[bucket];
  if (nested && typeof nested === "object" && Object.prototype.hasOwnProperty.call(nested, key)) {
    const value = nested[key];
    if (value !== undefined && value !== null && value !== "") return value;
  }
  if (Object.prototype.hasOwnProperty.call(result, key)) {
    const value = result[key];
    if (value !== undefined && value !== null && value !== "") return value;
  }
  return undefined;
}

function closeCombo(input, list) {
  if (!list) return;
  list.hidden = true;
  if (input) input.setAttribute("aria-expanded", "false");
}

function renderCombo(input, list, labels, onPick, mode, emptyText, options) {
  if (!input || !list) return;
  const query = mode === "all" ? "" : input.value.trim();
  const matched = labels.filter((label) => {
    if (mode === "prefix") return countryPrefixMatch(label, query);
    if (mode === "all") return true;
    return recipeTextMatch(label, query);
  });
  list.innerHTML = "";
  if (!matched.length) {
    const empty = document.createElement("li");
    empty.className = "combo-empty";
    empty.textContent = emptyText || uiText("searchEmpty");
    list.appendChild(empty);
    if (options && typeof options.onEmptyCreate === "function" && query) {
      const createItem = document.createElement("li");
      createItem.className = "combo-create";
      const createBtn = document.createElement("button");
      createBtn.type = "button";
      createBtn.className = "combo-create-btn";
      createBtn.textContent = uiText("recipeCreateAction");
      createBtn.addEventListener("mousedown", (event) => {
        event.preventDefault();
        closeCombo(input, list);
        options.onEmptyCreate(query);
      });
      createItem.appendChild(createBtn);
      list.appendChild(createItem);
    }
  } else {
    matched.forEach((label) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.addEventListener("mousedown", (event) => {
        event.preventDefault();
        input.value = label;
        closeCombo(input, list);
        onPick(label);
      });
      item.appendChild(button);
      list.appendChild(item);
    });
  }
  list.hidden = false;
  input.setAttribute("aria-expanded", "true");
  return matched;
}

let recipeGridWanted = false;
let recipeListLoading = false;
/** Ignore focus→openGrid for a beat after close (modal focus restore would re-open). */
let recipeGridSuppressFocusOpenUntil = 0;

function recipeGridDialogEl() {
  return document.getElementById("recipe-grid-dialog");
}

function recipeGridTitleText(country) {
  const name = String(country || "").trim();
  if (!name) return uiText("recipeGridTitleGeneric");
  return uiText("recipeGridTitle").replace("{country}", name);
}

function suppressRecipeGridFocusOpen(ms) {
  const hold = typeof ms === "number" ? ms : 400;
  recipeGridSuppressFocusOpenUntil = Date.now() + hold;
}

function shouldSuppressRecipeGridFocusOpen() {
  return Date.now() < recipeGridSuppressFocusOpenUntil;
}

function closeRecipeGridDialog() {
  recipeGridWanted = false;
  // Closing a modal restores focus to #recipe-name; without this, showAllRecipes
  // immediately re-opens the grid and the dialog feels uncloseable.
  suppressRecipeGridFocusOpen();
  const dialog = recipeGridDialogEl();
  if (dialog && typeof dialog.close === "function" && dialog.open) dialog.close();
}

function refreshRecipeGridDialog() {
  const dialog = recipeGridDialogEl();
  const grid = document.getElementById("recipe-grid");
  const empty = document.getElementById("recipe-grid-empty");
  const title = document.getElementById("recipe-grid-title");
  const filterInput = document.getElementById("recipe-grid-filter");
  const catSel = document.getElementById("recipe-grid-category");
  const createName = document.getElementById("recipe-grid-new-name");
  if (!dialog || !grid) return;
  const countryInput = document.getElementById("recipe-country");
  const country = countryInput ? countryInput.value.trim() : "";
  syncRecipeGridCategoryLabels();
  if (title) title.textContent = recipeGridTitleText(country);
  const closeBtn = document.getElementById("recipe-grid-close");
  if (closeBtn) closeBtn.textContent = uiText("recipeGridClose");
  if (filterInput) filterInput.placeholder = uiText("recipeGridFilter");
  const missingHint = dialog.querySelector(".recipe-grid-create .note");
  if (missingHint) missingHint.textContent = uiText("recipeGridMissingHint");
  if (createName) createName.placeholder = uiText("recipeGridCreateName");
  const createBtn = document.getElementById("recipe-grid-create-btn");
  if (createBtn) createBtn.textContent = uiText("recipeCreateAction");
  const catLabel = dialog.querySelector(".recipe-grid-cat-filter > span");
  if (catLabel) catLabel.textContent = uiText("recipeCatLabel");
  const query = filterInput ? filterInput.value.trim() : "";
  const selectedCat = normalizeRecipePickerCategory(catSel ? catSel.value : "餐點");
  const matched = recipeRows.filter((row) => {
    const cat = normalizeRecipePickerCategory(row.category);
    if (cat !== selectedCat) return false;
    return recipeTextMatch(recipeLabel(row), query);
  });
  grid.innerHTML = "";
  matched.forEach((row) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "recipe-grid-btn";
    btn.textContent = recipeLabel(row);
    if (selectedRecipeId != null && String(row.id) === String(selectedRecipeId)) {
      btn.setAttribute("aria-selected", "true");
    }
    btn.addEventListener("click", () => {
      const pick = document.getElementById("recipe-name");
      selectedRecipeId = row.id;
      applyRecipeCountry(row);
      if (pick) pick.value = recipeLabel(row);
      closeRecipeGridDialog();
      showSelectedRecipe();
    });
    grid.appendChild(btn);
  });
  if (empty) {
    if (recipeListLoading && !matched.length) {
      empty.hidden = false;
      empty.textContent = uiText("recipeListLoading");
    } else {
      empty.hidden = matched.length > 0;
      empty.textContent = uiText("recipeGridEmpty");
    }
  }
  if (createName && !createName.value.trim()) {
    const pick = document.getElementById("recipe-name");
    const typed = pick ? recipeNamePlain(pick.value) : "";
    if (typed && !findRecipeByTypedName(typed)) createName.value = typed;
  }
}

function openRecipeGridDialog(options) {
  const dialog = recipeGridDialogEl();
  if (!dialog || typeof dialog.showModal !== "function") return;
  const countryInput = document.getElementById("recipe-country");
  const country = countryInput ? countryInput.value.trim() : "";
  if (!country || !countryNames.includes(country)) return;
  recipeGridWanted = true;
  const filterInput = document.getElementById("recipe-grid-filter");
  const catSel = document.getElementById("recipe-grid-category");
  const createName = document.getElementById("recipe-grid-new-name");
  if (filterInput && !(options && options.keepFilter)) filterInput.value = "";
  if (catSel && !(options && options.keepCategory)) catSel.value = "餐點";
  if (createName && !(options && options.keepCreateName)) {
    const pick = document.getElementById("recipe-name");
    const typed = pick ? recipeNamePlain(pick.value) : "";
    createName.value = typed && !findRecipeByTypedName(typed) ? typed : "";
  }
  refreshRecipeGridDialog();
  if (dialog.open) return;
  try {
    dialog.showModal();
  } catch (_err) {
    // Another modal (e.g. daily-dialog) can block showModal in some browsers.
    try {
      if (typeof dialog.show === "function") dialog.show();
    } catch (_err2) {
      /* ignore */
    }
  }
}

function bindRecipeGridDialog() {
  const dialog = recipeGridDialogEl();
  if (!dialog || dialog.dataset.bound) return;
  dialog.dataset.bound = "1";
  const closeBtn = document.getElementById("recipe-grid-close");
  const filterInput = document.getElementById("recipe-grid-filter");
  const createBtn = document.getElementById("recipe-grid-create-btn");
  const createName = document.getElementById("recipe-grid-new-name");
  if (closeBtn) closeBtn.addEventListener("click", () => closeRecipeGridDialog());
  if (filterInput) {
    filterInput.addEventListener("input", () => refreshRecipeGridDialog());
  }
  const catSel = document.getElementById("recipe-grid-category");
  if (catSel) {
    catSel.addEventListener("change", () => refreshRecipeGridDialog());
  }
  const startCreateFromGrid = () => {
    const typed = recipeNamePlain((createName && createName.value) || "");
    const pick = document.getElementById("recipe-name");
    const countryInput = document.getElementById("recipe-country");
    const country = countryInput ? countryInput.value.trim() : "";
    if (!typed) {
      if (createName) createName.focus();
      return;
    }
    if (!country || !countryNames.includes(country)) {
      const detail = document.getElementById("recipe-detail");
      if (detail) detail.textContent = uiText("recipePickCountryToCreate");
      closeRecipeGridDialog();
      if (countryInput) countryInput.focus();
      return;
    }
    if (pick) pick.value = typed;
    const category = normalizeRecipePickerCategory(
      catSel ? String(catSel.value || "").trim() : "餐點",
    );
    closeRecipeGridDialog();
    ensureRecipeFromInput({ name: typed, forceCreate: true, category }).catch((err) => {
      const box = document.getElementById("recipe-detail");
      if (box) box.textContent = formatApiError(err) || uiText("recipeEnsureFailed");
    });
  };
  if (createBtn) createBtn.addEventListener("click", startCreateFromGrid);
  if (createName) {
    createName.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      startCreateFromGrid();
    });
  }
  dialog.addEventListener("cancel", (event) => {
    // Esc: close and suppress focus-restore reopen.
    event.preventDefault();
    closeRecipeGridDialog();
  });
  dialog.addEventListener("close", () => {
    recipeGridWanted = false;
    suppressRecipeGridFocusOpen();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closeRecipeGridDialog();
  });
}

function recipeLabelWithCountry(row) {
  const base = recipeLabel(row);
  const country = (row && row.country) || "";
  const countryInput = document.getElementById("recipe-country");
  const selectedCountry = countryInput ? countryInput.value.trim() : "";
  if (!country || (selectedCountry && selectedCountry === country)) return base;
  return `${recipeNamePlain(base)}（${country}）`;
}

function applyRecipeCountry(row) {
  if (!row || !row.country) return;
  const countryInput = document.getElementById("recipe-country");
  if (!countryInput) return;
  const country = String(row.country).trim();
  if (!country) return;
  // Programmatic fill does not fire `input`, so onRecipeCountryChosen does not run —
  // keep it that way: never open the recipe grid from recipe-match country fill.
  countryInput.value = country;
  if (!countryNames.includes(country)) countryNames = countryNames.concat([country]);
}

function rememberRecipeChoice(label) {
  const row = recipeRows.find((item) => recipeLabelWithCountry(item) === label)
    || recipeRows.find((item) => recipeLabel(item) === label)
    || findRecipeByTypedName(label);
  selectedRecipeId = row ? row.id : null;
  if (row) applyRecipeCountry(row);
  // Selecting a dish finishes the picker — bump seq so in-flight name-search
  // .then handlers do not reopen the combo or country grid.
  recipeListSeq += 1;
  suppressRecipeGridFocusOpen();
  return row || null;
}

function recipeNamePlain(label) {
  // Match server recipe_name_base: strip ★, trailing (tag), and ·/./． commentary.
  let text = String(label || "").replace(/\s*★\s*$/, "").trim();
  for (let i = 0; i < 8; i += 1) {
    const prev = text;
    const paren = text.replace(/[\(（][^\)）]*[\)）]\s*$/, "").trim();
    if (paren) text = paren;
    const seps = ["·", ".", "．"];
    for (let s = 0; s < seps.length; s += 1) {
      const sep = seps[s];
      const idx = text.indexOf(sep);
      if (idx <= 0) continue;
      const base = text.slice(0, idx).trim();
      const rest = text.slice(idx + sep.length).trim();
      if (!base || !rest) continue;
      if (
        sep === "."
        && /^[vV]?\d+$/.test(base)
        && /^\d/.test(rest)
      ) {
        continue;
      }
      text = base;
      break;
    }
    if (text === prev) break;
  }
  return text.replace(/海顯/g, "海鮮");
}

function findRecipeByTypedName(typed) {
  const label = String(typed || "").trim();
  const plain = recipeNamePlain(label).toLowerCase();
  if (!plain) return null;
  return (
    recipeRows.find((item) => recipeLabelWithCountry(item) === label)
    || recipeRows.find((item) => recipeLabel(item) === label)
    || recipeRows.find((item) => recipeNamePlain(recipeLabel(item)).toLowerCase() === plain)
    || recipeRows.find((item) => String(item.name || "").trim().toLowerCase() === plain)
    || null
  );
}

function formatRecipeNutrients(nutrients) {
  return typeof formatNutrientSummaryLine === "function"
    ? formatNutrientSummaryLine(nutrients)
    : "";
}

let recipeEnsureSeq = 0;
let recipeListSeq = 0;
let recipeEnsureBusy = false;
let recipeEnsureFollowUp = null;
/** Recipe ids already handed to schedule_recipe_column_backfill this session. */
const recipeBackfillQueuedIds = new Set();

function isRecipeStatusMessage(text) {
  const value = String(text || "").trim();
  if (!value) return false;
  return value === uiText("recipeSearching")
    || value === uiText("recipeEnsuring")
    || value === uiText("recipeCreateHint")
    || value === uiText("recipeListLoading")
    || value === uiText("recipeEnsureFailed")
    || value.startsWith(uiText("recipeEnsureFailed"));
}

function renderDietSafeRecipes(rows) {
  const box = document.getElementById("diet-safe-recipes");
  if (!box) return;
  const list = Array.isArray(rows) ? rows.filter((row) => row && (row.name || row.id != null)) : [];
  if (!list.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const buttons = list.slice(0, 8).map((row) => {
    const name = String(row.name || "").trim() || ("#" + row.id);
    const country = String(row.country || "").trim();
    const label = country ? `${name}（${country}）` : name;
    const safeName = name.replace(/"/g, "&quot;");
    const safeCountry = country.replace(/"/g, "&quot;");
    return `<button type="button" class="diet-safe-recipe-btn ghost" data-recipe-id="${row.id != null ? row.id : ""}" data-recipe-name="${safeName}" data-recipe-country="${safeCountry}">${label}</button>`;
  }).join(" ");
  box.innerHTML = `<div class="diet-safe-recipes-label">${uiText("dietSafeRecipes")}</div><div class="diet-safe-recipes-list">${buttons}</div>`;
  box.hidden = false;
  box.querySelectorAll(".diet-safe-recipe-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const country = btn.getAttribute("data-recipe-country") || "";
      const name = btn.getAttribute("data-recipe-name") || "";
      const id = btn.getAttribute("data-recipe-id");
      const countryInput = document.getElementById("recipe-country");
      const nameInput = document.getElementById("recipe-name");
      if (countryInput && country) {
        countryInput.value = country;
      }
      if (id) selectedRecipeId = id;
      if (nameInput && name) {
        nameInput.value = name;
        ensureRecipeFromInput({ forceCreate: false }).catch(() => {});
      }
      if (country) {
        // Diet-safe chip pick fills country+dish; do not open the country grid.
        loadRecipesForCountry({ keepSelection: true, preserveTyped: name, openGrid: false }).catch(() => {});
      }
    });
  });
}

function clearAffiliatePanels() {
  const recipeAff = document.getElementById("recipe-affiliate");
  const foodAff = document.getElementById("food-affiliate");
  if (recipeAff) {
    recipeAff.hidden = true;
    recipeAff.innerHTML = "";
  }
  if (foodAff) {
    foodAff.hidden = true;
    foodAff.innerHTML = "";
  }
}

const affiliateCarouselCacheByCategory = Object.create(null);
const affiliateCarouselPromiseByCategory = Object.create(null);

async function fetchAffiliateCarouselItems(category) {
  const key = category || "all";
  if (Array.isArray(affiliateCarouselCacheByCategory[key])) {
    return affiliateCarouselCacheByCategory[key];
  }
  if (affiliateCarouselPromiseByCategory[key]) {
    return affiliateCarouselPromiseByCategory[key];
  }
  const qs = category ? `?category=${encodeURIComponent(category)}` : "";
  affiliateCarouselPromiseByCategory[key] = fetch(`/api/affiliates${qs}`, {
    credentials: "same-origin",
  })
    .then((resp) => (resp.ok ? resp.json() : { affiliates: [] }))
    .then((data) => {
      const list = Array.isArray(data.affiliates) ? data.affiliates : [];
      affiliateCarouselCacheByCategory[key] = list.filter((item) => item && item.go_url);
      return affiliateCarouselCacheByCategory[key];
    })
    .catch(() => {
      affiliateCarouselCacheByCategory[key] = [];
      return affiliateCarouselCacheByCategory[key];
    })
    .finally(() => {
      affiliateCarouselPromiseByCategory[key] = null;
    });
  return affiliateCarouselPromiseByCategory[key];
}

function affiliateCarouselCardHtml(aff) {
  if (!aff || !aff.go_url) return "";
  const title = aff.title || aff.button_text || "健康推薦";
  const platform = aff.platform_name || "";
  const cta = aff.button_text || "前往查看優惠";
  return `<a class="affiliate-carousel-card" href="${aff.go_url}" target="_blank" rel="nofollow sponsored noopener" role="listitem">
    <span class="affiliate-carousel-title">${title}</span>
    ${platform ? `<span class="affiliate-carousel-platform">${platform}</span>` : ""}
    <span class="affiliate-carousel-cta">${cta}</span>
  </a>`;
}

async function renderAffiliateCarouselBox(boxId, trackId, labelKey, category) {
  const box = document.getElementById(boxId);
  const track = document.getElementById(trackId);
  if (!box || !track) return;
  const label = box.querySelector(".affiliate-carousel-label");
  if (label) label.textContent = uiText(labelKey);
  const items = await fetchAffiliateCarouselItems(category);
  if (!items.length) {
    track.innerHTML = "";
    box.hidden = true;
    return;
  }
  track.innerHTML = items.map(affiliateCarouselCardHtml).join("");
  box.hidden = false;
}

async function renderAffiliateCarousel() {
  await Promise.all([
    renderAffiliateCarouselBox(
      "affiliate-carousel",
      "affiliate-carousel-track",
      "affiliateCarouselLabel",
      "diet",
    ),
    renderAffiliateCarouselBox(
      "fitness-affiliate-carousel",
      "fitness-affiliate-carousel-track",
      "fitnessAffiliateCarouselLabel",
      "fitness",
    ),
  ]);
}

/** Cached browser Geolocation fix for nearby-restaurant CTAs (no map picker). */
let mealNearbyGeoCache = null;
let mealNearbyGeoPromise = null;

function requestDeviceGeolocation() {
  if (mealNearbyGeoCache) return Promise.resolve(mealNearbyGeoCache);
  if (mealNearbyGeoPromise) return mealNearbyGeoPromise;
  mealNearbyGeoPromise = new Promise((resolve) => {
    if (!navigator.geolocation || typeof navigator.geolocation.getCurrentPosition !== "function") {
      resolve(null);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords = pos && pos.coords;
        const lat = coords ? Number(coords.latitude) : NaN;
        const lng = coords ? Number(coords.longitude) : NaN;
        if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
          resolve(null);
          return;
        }
        mealNearbyGeoCache = { lat, lng };
        resolve(mealNearbyGeoCache);
      },
      () => resolve(null),
      { enableHighAccuracy: false, timeout: 12000, maximumAge: 120000 },
    );
  }).finally(() => {
    mealNearbyGeoPromise = null;
  });
  return mealNearbyGeoPromise;
}

async function fetchNearbyRestaurantAffiliates(geo) {
  const qs = geo && Number.isFinite(geo.lat) && Number.isFinite(geo.lng)
    ? `?lat=${encodeURIComponent(geo.lat)}&lng=${encodeURIComponent(geo.lng)}`
    : "";
  try {
    const resp = await fetch(`/api/affiliates/nearby${qs}`, { credentials: "same-origin" });
    if (!resp.ok) return [];
    const data = await resp.json();
    return Array.isArray(data.affiliates) ? data.affiliates.filter((item) => item && item.go_url) : [];
  } catch (_err) {
    return [];
  }
}

async function fetchMealRelatedAffiliates(recipeIds) {
  const ids = (recipeIds || []).filter((id) => id != null && String(id).trim() !== "");
  const qs = ids.length ? `?recipe_ids=${encodeURIComponent(ids.join(","))}` : "";
  try {
    const resp = await fetch(`/api/affiliates/meal-related${qs}`, { credentials: "same-origin" });
    if (!resp.ok) return [];
    const data = await resp.json();
    return Array.isArray(data.affiliates) ? data.affiliates.filter((item) => item && item.go_url) : [];
  } catch (_err) {
    return [];
  }
}

function fillMealAffiliateCarousel(boxId, trackId, labelKey, items) {
  const box = document.getElementById(boxId);
  const track = document.getElementById(trackId);
  if (!box || !track) return;
  const label = box.querySelector(".affiliate-carousel-label");
  if (label) label.textContent = uiText(labelKey);
  const list = Array.isArray(items) ? items.filter((item) => item && item.go_url) : [];
  if (!list.length) {
    track.innerHTML = "";
    box.hidden = true;
    return;
  }
  track.innerHTML = list.map(affiliateCarouselCardHtml).join("");
  box.hidden = false;
}

async function renderMealAffiliateCarousels(day) {
  const meals = (day && Array.isArray(day.meals) ? day.meals : []) || [];
  const recipeIds = [];
  const seen = Object.create(null);
  meals.forEach((meal) => {
    const rid = meal && meal.recipe_id != null ? meal.recipe_id : null;
    if (rid == null || seen[rid]) return;
    seen[rid] = true;
    recipeIds.push(rid);
  });
  // Nearby restaurants: system Geolocation API only (runtime prompt; no map picker UI).
  const geo = await requestDeviceGeolocation();
  const [nearby, related] = await Promise.all([
    fetchNearbyRestaurantAffiliates(geo),
    fetchMealRelatedAffiliates(recipeIds),
  ]);
  fillMealAffiliateCarousel(
    "meal-nearby-affiliate-carousel",
    "meal-nearby-affiliate-carousel-track",
    "mealNearbyAffiliateLabel",
    nearby,
  );
  fillMealAffiliateCarousel(
    "meal-recipe-dest-affiliate-carousel",
    "meal-recipe-dest-affiliate-carousel-track",
    "mealRecipeDestAffiliateLabel",
    related,
  );
}

function affiliateCtaHtml(aff, extraClass) {
  if (!aff || !aff.go_url) return "";
  const label = `${aff.button_text || "前往查看優惠"}${aff.platform_name ? `（${aff.platform_name}）` : ""}`;
  const cls = extraClass ? ` class="${extraClass}"` : "";
  return `<a${cls} href="${aff.go_url}" target="_blank" rel="nofollow sponsored noopener">${label}</a>`;
}

function renderRecipeAffiliate(aff) {
  const box = document.getElementById("recipe-affiliate");
  if (!box) return;
  if (!aff || !aff.go_url) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const href = aff.go_url;
  box.innerHTML = `
    <h4>懶人外食／體驗替代方案</h4>
    <a href="${href}" target="_blank" rel="nofollow sponsored noopener">沒時間自己煮？👉 預訂周邊健康蔬食餐廳（OpenTable / Klook 優惠餐券）</a>
    <a href="${href}" target="_blank" rel="nofollow sponsored noopener">想學更多道地料理？👉 報名健康烹飪體驗課（Viator / GetYourGuide）</a>
    <div class="food-affiliate-item" style="margin-top:8px">${affiliateCtaHtml(aff, "food-affiliate-cta")}</div>
  `;
  box.hidden = false;
}

function renderFoodAffiliates(items, recipeAffiliate) {
  const box = document.getElementById("food-affiliate");
  if (!box) return;
  const list = Array.isArray(items) ? items.filter((item) => item && (item.affiliate || item.affiliate_slug)) : [];
  // Prefer JOIN affiliate objects; fall back to slug-only ingredient rows.
  const blocks = [];
  for (const item of list) {
    const aff = item.affiliate || (item.affiliate_slug ? {
      slug: item.affiliate_slug,
      go_url: `/go/${encodeURIComponent(item.affiliate_slug)}`,
      button_text: "🛒 購買推薦食材（iHerb / Amazon）",
      platform_name: "",
      title: item.name || "",
    } : null);
    if (!aff || !aff.go_url) continue;
    const name = String(item.name || aff.title || "").trim();
    const bits = [];
    if (item.kcal != null && item.kcal !== "") bits.push(`${Math.round(Number(item.kcal))} kcal`);
    if (item.protein_g != null && item.protein_g !== "") {
      const p = Number(item.protein_g);
      bits.push(`蛋白 ${Number.isFinite(p) ? (Math.abs(p) >= 1 ? Math.round(p) : p.toFixed(2)) : item.protein_g} g`);
    }
    const meta = bits.length ? `<span class="food-affiliate-meta">${bits.join(" · ")}</span>` : "";
    const cta = affiliateCtaHtml(
      Object.assign({}, aff, {
        button_text: aff.button_text || "🛒 購買推薦食材（iHerb / Amazon）",
      }),
      "food-affiliate-cta"
    );
    blocks.push(`<div class="food-affiliate-item"><strong>${name}</strong>${meta}${cta}</div>`);
  }
  // If recipe has no ingredient affiliates but foods detail CTA needed via recipe.affiliate alone, skip here.
  void recipeAffiliate;
  if (!blocks.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.innerHTML = blocks.join("");
  box.hidden = false;
}

function showSelectedRecipe(extraNote) {
  const pick = document.getElementById("recipe-name");
  const detailTop = document.getElementById("recipe-detail-top");
  const detail = document.getElementById("recipe-detail");
  if (!pick || !detail) return;
  const label = pick.value.trim();
  const row = recipeRows.find((item) => String(item.id) === String(selectedRecipeId) && recipeLabel(item) === label)
    || recipeRows.find((item) => recipeLabel(item) === label)
    || findRecipeByTypedName(label);
  if (!row) {
    selectedRecipeId = null;
    // Never keep another dish's ingredients/method under a different typed name.
    if (!label) {
      detail.textContent = "";
      if (detailTop) detailTop.textContent = "";
    } else if (!recipeEnsureBusy && !isRecipeStatusMessage(detail.textContent)) {
      detail.textContent = "";
      if (detailTop) detailTop.textContent = "";
    }
    clearAffiliatePanels();
    return;
  }
  selectedRecipeId = row.id;
  // Grid / free-text pick of an incomplete row → hit ensure so backfill re-queues.
  if (
    recipeNeedsColumnBackfill(row)
    && row.id != null
    && !recipeBackfillQueuedIds.has(String(row.id))
    && !recipeEnsureBusy
  ) {
    ensureRecipeFromInput({ name: recipeLabel(row), forceCreate: false }).catch(() => {});
  }
  const beforeAffiliate = [
    ["fieldRecipe", row.recipe],
    ["fieldMethod", row.method],
  ].filter((item) => item[1]);
  const afterAffiliate = [
    ["fieldBenefit", row.benefit],
    ["fieldNutrient", row.nutrient],
    ["fieldBan", row.ban],
    ["fieldAllergens", row.allergens],
  ].filter((item) => item[1]);
  const topText = beforeAffiliate.map((item) => uiText(item[0]) + "\n" + item[1]).join("\n\n");
  if (detailTop) detailTop.textContent = topText;
  else detail.textContent = topText;
  // Recipe affiliate card sits visually below steps (method).
  renderRecipeAffiliate(row.affiliate);
  let rest = afterAffiliate.map((item) => uiText(item[0]) + "\n" + item[1]).join("\n\n");
  // Prefer client-side formatting so names/units follow UI lang (API nutrient_line is zh-only).
  const nutrientLine = formatRecipeNutrients(row.nutrients) || row.nutrient_line || "";
  if (nutrientLine) rest = (rest ? rest + "\n\n" : "") + nutrientLine;
  if (row.body_still_zh && getUiLang() !== "zh") {
    rest = (rest ? rest + "\n\n" : "") + uiText("bodyStillZh");
  }
  if (extraNote) rest = (rest ? rest + "\n\n" : "") + extraNote;
  // Keep status/search messages in #recipe-detail; body copy goes below the CTA.
  detail.textContent = detailTop ? rest : ((topText ? topText + "\n\n" : "") + rest);
  // Food CTAs sit below nutrition (kcal/protein).
  const foodItems = (row.ingredient_affiliates || []).map((item) => Object.assign({}, item, {
    affiliate: item.affiliate || (item.affiliate_slug ? {
      slug: item.affiliate_slug,
      title: item.name,
      platform_name: item.platform_name || "iHerb / Amazon",
      button_text: item.button_text || "🛒 購買推薦食材（iHerb / Amazon）",
      go_url: `/go/${encodeURIComponent(item.affiliate_slug)}`,
    } : null),
  }));
  // If recipe has affiliate but no ingredient hits, still show a buy CTA under nutrients.
  if (!foodItems.length && row.affiliate && row.affiliate.go_url) {
    foodItems.push({
      name: row.affiliate.title || "推薦食材",
      affiliate_slug: row.affiliate.slug,
      affiliate: Object.assign({}, row.affiliate, {
        button_text: row.affiliate.button_text || "🛒 購買推薦食材（iHerb / Amazon）",
      }),
    });
  }
  renderFoodAffiliates(foodItems, row.affiliate);
}

function recipeHasSubstringMatch(typed) {
  const q = recipeNamePlain(typed).toLowerCase();
  if (!q) return true;
  return recipeRows.some((item) => recipeTextMatch(recipeLabel(item), q));
}

function showRecipeSearchStatus(typed) {
  const detail = document.getElementById("recipe-detail");
  if (!detail) return;
  const plain = recipeNamePlain(typed);
  if (!plain) {
    selectedRecipeId = null;
    if (!recipeEnsureBusy) detail.textContent = "";
    clearAffiliatePanels();
    return;
  }
  if (findRecipeByTypedName(typed)) {
    showSelectedRecipe();
    return;
  }
  if (recipeEnsureBusy) {
    detail.textContent = uiText("recipeEnsuring");
    return;
  }
  if (!recipeHasSubstringMatch(typed)) {
    // Do not auto-create — user must tap「建立此食譜」.
    detail.textContent = uiText("recipeCreateHint");
    return;
  }
  // Substring hits exist but exact dish not selected — drop stale detail from another dish.
  if (!isRecipeStatusMessage(detail.textContent)) detail.textContent = "";
}

function recipeIngredientCount(text) {
  return String(text || "")
    .split("、")
    .map((part) => part.trim())
    .filter((part) => /^\S.+\s+\d+(?:\.\d+)?\s*克$/.test(part)).length;
}

/** True when any Recipe.xls fillable column is still blank (must hit ensure API). */
function recipeNeedsColumnBackfill(row) {
  if (!row) return true;
  const textKeys = ["recipe", "method", "benefit", "ban", "nutrient"];
  if (textKeys.some((key) => !String(row[key] || "").trim())) return true;
  if (!String(row.country || "").trim()) return true;
  const nutrientKeys = [
    "kcal", "fiber_g", "calcium_g", "iron_g", "zinc_g", "iodine_g", "selenium_g",
    "vitamin_b_g", "vitamin_c_g", "vitamin_d_g", "carb_g", "protein_g", "fat_g", "water_g",
  ];
  if (row.has_nutrients === false) return true;
  if (nutrientKeys.some((key) => row[key] == null || row[key] === "")) return true;
  if (recipeIngredientCount(row.recipe) < 3) return true;
  return false;
}

async function ensureRecipeFromInput(options) {
  const countryInput = document.getElementById("recipe-country");
  const pick = document.getElementById("recipe-name");
  const detail = document.getElementById("recipe-detail");
  const list = document.getElementById("recipe-name-list");
  if (!countryInput || !pick || !detail) return null;
  let country = countryInput.value.trim();
  if (country && !countryNames.includes(country)) country = "";
  const typed = (options && options.name) || pick.value.trim();
  const plain = recipeNamePlain(typed);
  if (!plain) return null;
  const existing = findRecipeByTypedName(typed);
  // Full-column check — text-only "complete" rows (null kcal etc.) must still
  // POST /api/recipes/create so schedule_recipe_column_backfill re-queues.
  const needsFill = Boolean(existing && recipeNeedsColumnBackfill(existing));
  const alreadyQueued = Boolean(
    existing && existing.id != null && recipeBackfillQueuedIds.has(String(existing.id))
  );
  if (existing && (!needsFill || alreadyQueued) && !(options && options.forceCreate)) {
    selectedRecipeId = existing.id;
    applyRecipeCountry(existing);
    pick.value = recipeLabel(existing);
    showSelectedRecipe();
    return existing;
  }
  if (!needsFill && recipeHasSubstringMatch(typed) && !(options && options.forceCreate)) {
    // Substring hits exist — wait for an exact pick; do not auto-create.
    showSelectedRecipe();
    return null;
  }
  const seq = ++recipeEnsureSeq;
  recipeEnsureBusy = true;
  closeCombo(pick, list);
  pick.value = plain;
  detail.textContent = uiText("recipeEnsuring");
  try {
    // Re-read country at request time so a late country fill is included.
    let ensureCountry = countryInput.value.trim();
    if (ensureCountry && !countryNames.includes(ensureCountry)) ensureCountry = "";
    const payload = { country: ensureCountry, name: plain, lang: getUiLang() };
    const category = options && options.category ? String(options.category).trim() : "";
    if (category) payload.category = category;
    const data = await api("/api/recipes/create", {
      method: "POST",
      body: formBody(payload),
    });
    if (seq !== recipeEnsureSeq) return null;
    if (data && data.rejected) {
      detail.textContent = data.note || uiText("recipeLangUnsupported");
      return null;
    }
    const created = data && data.recipe;
    if (created && created.id != null) selectedRecipeId = created.id;
    if (created && created.id != null && data.column_backfill_queued) {
      recipeBackfillQueuedIds.add(String(created.id));
    } else if (created && created.id != null && (data.created || data.updated || recipeNeedsColumnBackfill(created))) {
      // Server always schedules on create/update; mark even if flag missing.
      recipeBackfillQueuedIds.add(String(created.id));
    }
    if (created) applyRecipeCountry(created);
    const resolvedCountry = (created && created.country) || countryInput.value.trim();
    // Always reload that country's list when catalog corrected the country selector.
    if (resolvedCountry && (countryNames.includes(resolvedCountry) || data.country_corrected)) {
      if (resolvedCountry && !countryNames.includes(resolvedCountry)) {
        countryNames = countryNames.concat([resolvedCountry]);
      }
      // Catalog country fill/correction: reload quietly (no grid popup).
      await loadRecipesForCountry({ keepSelection: true, preserveTyped: plain, openGrid: false });
    } else if (created) {
      recipeRows = [created].concat(recipeRows.filter((item) => String(item.id) !== String(created.id)));
    }
    if (seq !== recipeEnsureSeq) return null;
    let row =
      (created && recipeRows.find((item) => String(item.id) === String(created.id)))
      || findRecipeByTypedName(plain)
      || null;
    if (!row && created && created.id != null) {
      row = created;
      if (!recipeRows.some((item) => String(item.id) === String(row.id))) {
        recipeRows = recipeRows.concat([row]);
      }
    }
    if (row && row.id != null) {
      selectedRecipeId = row.id;
      applyRecipeCountry(row);
      pick.value = row.name ? recipeLabel(row) : plain;
      const note = data.partial
        ? (data.note || uiText("recipeEnsurePartial"))
        : (data.note || "");
      showSelectedRecipe(note);
      return row;
    }
    detail.textContent = uiText("recipeEnsureFailed");
    return null;
  } catch (err) {
    if (seq !== recipeEnsureSeq) return null;
    detail.textContent = formatApiError(err) || uiText("recipeEnsureFailed");
    return null;
  } finally {
    if (seq === recipeEnsureSeq) {
      recipeEnsureBusy = false;
      const followUp = recipeEnsureFollowUp;
      recipeEnsureFollowUp = null;
      if (followUp && followUp.name) {
        ensureRecipeFromInput(followUp).catch((err) => {
          const box = document.getElementById("recipe-detail");
          if (box) box.textContent = formatApiError(err) || uiText("recipeEnsureFailed");
        });
      }
    }
  }
}

function recipeFilterParams() {
  const params = new URLSearchParams({
    lang: getUiLang(),
    female: currentBody === "girl" ? "1" : "0",
    by_body: recipeByBody ? "1" : "0",
  });
  if (!lastResult) return params;
  const scores = {};
  const patterns = {};
  organs.forEach((org) => {
    const score = judgmentField(lastResult, "scores", org.score);
    const pattern = judgmentField(lastResult, "patterns", org.pattern);
    if (score !== undefined) scores[org.score] = score;
    if (pattern) patterns[org.pattern] = pattern;
  });
  params.set("scores", JSON.stringify(scores));
  params.set("patterns", JSON.stringify(patterns));
  return params;
}

function recipeQueryParams(country, options) {
  const params = recipeFilterParams();
  params.set("country", country);
  const limit = options && options.limit != null ? options.limit : 80;
  const offset = options && options.offset != null ? options.offset : 0;
  params.set("limit", String(limit));
  params.set("offset", String(Math.max(0, offset)));
  if (options && options.fields) params.set("fields", String(options.fields));
  return params;
}

/** Fetch all country (or name-search) pages until has_more is false. */
async function fetchRecipePages(buildParams, pageLimit) {
  const limit = pageLimit || 80;
  let offset = 0;
  let recipes = [];
  let last = null;
  while (true) {
    const params = buildParams(limit, offset);
    const data = await api("/api/recipes?" + params.toString());
    last = data;
    const batch = data.recipes || [];
    recipes = recipes.concat(batch);
    if (!data.has_more) break;
    const next = (data.offset != null ? data.offset : offset) + batch.length;
    if (next <= offset || !batch.length) break;
    offset = next;
  }
  if (last) {
    last.recipes = recipes;
    last.count = recipes.length;
  }
  return last || { recipes: [], count: 0, has_more: false };
}

function clearRecipeSelection() {
  recipeRows = [];
  selectedRecipeId = null;
  const pick = document.getElementById("recipe-name");
  const detail = document.getElementById("recipe-detail");
  const list = document.getElementById("recipe-name-list");
  if (pick) pick.value = "";
  if (detail) detail.textContent = "";
  closeCombo(pick, list);
  clearAffiliatePanels();
}

async function loadRecipeCountries() {
  const input = document.getElementById("recipe-country");
  if (!input) return;
  const current = input.value.trim();
  const data = await api("/api/recipes/countries?" + recipeFilterParams().toString());
  countryNames = data.countries || [];
  if (current && !countryNames.includes(current)) {
    input.value = "";
    clearRecipeSelection();
  }
}

async function refreshRecipeChoices(options) {
  const keepSelection = Boolean(options && options.keepSelection);
  // Background refresh (camera/result/language/login) must never open the grid.
  // If the dialog is already open, loadRecipesForCountry will refresh cells only.
  await loadRecipeCountries();
  const countryInput = document.getElementById("recipe-country");
  if (countryInput && countryNames.includes(countryInput.value.trim())) {
    await loadRecipesForCountry({ keepSelection, openGrid: false });
    return;
  }
  const pick = document.getElementById("recipe-name");
  const typed = pick ? recipeNamePlain(pick.value) : "";
  if (typed) await loadRecipesByName(typed, { keepSelection });
}

async function loadRecipesByName(name, options) {
  const keepSelection = Boolean(options && options.keepSelection);
  const keepId = keepSelection ? selectedRecipeId : null;
  const pick = document.getElementById("recipe-name");
  const detail = document.getElementById("recipe-detail");
  const list = document.getElementById("recipe-name-list");
  if (!pick || !detail) return;
  const plain = recipeNamePlain(name || pick.value);
  const seq = ++recipeListSeq;
  closeCombo(pick, list);
  if (!plain) {
    recipeRows = [];
    return;
  }
  const data = await fetchRecipePages((limit, offset) => {
    const params = recipeFilterParams();
    params.set("name", plain);
    params.set("limit", String(limit));
    params.set("offset", String(offset));
    return params;
  }, 40);
  if (seq !== recipeListSeq) return;
  recipeRows = data.recipes || [];
  if (keepId != null) {
    const row = recipeRows.find((item) => String(item.id) === String(keepId));
    if (row) {
      selectedRecipeId = row.id;
      applyRecipeCountry(row);
      pick.value = recipeLabel(row);
      showSelectedRecipe();
      return;
    }
  }
}

async function loadRecipesForCountry(options) {
  const keepSelection = Boolean(options && options.keepSelection);
  const keepId = keepSelection ? selectedRecipeId : null;
  const preserveTypedRaw = options && options.preserveTyped;
  const countryInput = document.getElementById("recipe-country");
  const pick = document.getElementById("recipe-name");
  const detail = document.getElementById("recipe-detail");
  const list = document.getElementById("recipe-name-list");
  if (!countryInput || !pick || !detail) return;
  const country = countryInput.value.trim();
  const typedBefore = recipeNamePlain(
    preserveTypedRaw != null && preserveTypedRaw !== true && preserveTypedRaw !== false
      ? preserveTypedRaw
      : pick.value
  );
  const preserveTyped = Boolean(preserveTypedRaw) || Boolean(typedBefore && (keepSelection || recipeEnsureBusy));
  const seq = ++recipeListSeq;
  recipeListLoading = true;
  closeCombo(pick, list);
  if (!keepSelection && !preserveTyped) {
    selectedRecipeId = null;
    recipeRows = [];
    pick.value = "";
    detail.textContent = "";
  } else if (preserveTyped && typedBefore) {
    // Keep the pending dish name; do not flash another country's first recipe.
    pick.value = typedBefore;
  }
  if (!countryNames.includes(country)) {
    // Country optional: keep typed dish name and search across Recipe.xls.
    const typed = typedBefore || recipeNamePlain(pick.value);
    if (typed) {
      await loadRecipesByName(typed, { keepSelection: true });
      if (seq === recipeListSeq) recipeListLoading = false;
      return;
    }
    if (seq === recipeListSeq) {
      recipeRows = [];
      recipeListLoading = false;
    }
    return;
  }
  // openGrid is opt-in for explicit country user select only.
  // Never open solely because recipeGridWanted stuck true after a failed show /
  // background refresh (camera, language, record load, programmatic country fill).
  const wantOpenGrid = Boolean(options && options.openGrid);
  const syncCountryGrid = () => {
    closeCombo(pick, list);
    const dialog = recipeGridDialogEl();
    if (dialog && dialog.open) {
      refreshRecipeGridDialog();
      return;
    }
    if (wantOpenGrid && recipeGridWanted) {
      openRecipeGridDialog({ keepFilter: true, keepCreateName: true });
    }
  };
  try {
    // Slim list first (~20× smaller) so the grid paints while full detail hydrates.
    const first = await api(
      "/api/recipes?" + recipeQueryParams(country, { limit: 500, offset: 0, fields: "list" }).toString()
    );
    if (seq !== recipeListSeq) return;
    recipeRows = first.recipes || [];
    syncCountryGrid();
    if (first.has_more) {
      let offset = (first.offset != null ? first.offset : 0) + recipeRows.length;
      while (true) {
        const more = await api(
          "/api/recipes?" +
            recipeQueryParams(country, { limit: 500, offset, fields: "list" }).toString()
        );
        if (seq !== recipeListSeq) return;
        const batch = more.recipes || [];
        recipeRows = recipeRows.concat(batch);
        syncCountryGrid();
        if (!more.has_more) break;
        const next = (more.offset != null ? more.offset : offset) + batch.length;
        if (next <= offset || !batch.length) break;
        offset = next;
      }
    }
    // Hydrate full rows (method/nutrients) using the filter-pick cache on the server.
    const full = await api(
      "/api/recipes?" + recipeQueryParams(country, { limit: 500, offset: 0, fields: "full" }).toString()
    );
    if (seq !== recipeListSeq) return;
    const fullRows = full.recipes || [];
    if (fullRows.length) {
      const byId = new Map(fullRows.map((row) => [String(row.id), row]));
      recipeRows = recipeRows.map((row) => byId.get(String(row.id)) || row);
      if (full.has_more) {
        let offset = (full.offset != null ? full.offset : 0) + fullRows.length;
        while (true) {
          const more = await api(
            "/api/recipes?" +
              recipeQueryParams(country, { limit: 500, offset, fields: "full" }).toString()
          );
          if (seq !== recipeListSeq) return;
          const batch = more.recipes || [];
          for (const row of batch) byId.set(String(row.id), row);
          recipeRows = recipeRows.map((row) => byId.get(String(row.id)) || row);
          if (!more.has_more) break;
          const next = (more.offset != null ? more.offset : offset) + batch.length;
          if (next <= offset || !batch.length) break;
          offset = next;
        }
      }
      // Append any full-only rows (should be rare).
      const seen = new Set(recipeRows.map((row) => String(row.id)));
      for (const row of byId.values()) {
        if (!seen.has(String(row.id))) recipeRows.push(row);
      }
    }
  } finally {
    if (seq === recipeListSeq) {
      recipeListLoading = false;
      syncCountryGrid();
    }
  }
  if (seq !== recipeListSeq) return;
  if (keepId != null) {
    const row = recipeRows.find((item) => String(item.id) === String(keepId));
    if (row) {
      selectedRecipeId = row.id;
      pick.value = recipeLabel(row);
      showSelectedRecipe();
      return;
    }
  }
  if (preserveTyped && typedBefore) {
    const matched = findRecipeByTypedName(typedBefore);
    if (matched) {
      selectedRecipeId = matched.id;
      pick.value = recipeLabel(matched);
      showSelectedRecipe();
      return;
    }
    // Typed dish is not in this country list — keep name; user taps create explicitly.
    selectedRecipeId = null;
    pick.value = typedBefore;
    if (!recipeEnsureBusy && !isRecipeStatusMessage(detail.textContent)) {
      detail.textContent = uiText("recipeCreateHint");
    }
    return;
  }
  selectedRecipeId = null;
  pick.value = "";
  detail.textContent = recipeRows.length ? "" : uiText(recipeByBody ? "emptyRecipesBody" : "emptyRecipes");
}

/** Country just became valid: clear prior dish and reload that country's recipe grid. */
function onRecipeCountryChosen() {
  const detail = document.getElementById("recipe-detail");
  // Country change must drop the previous selection so the user picks again.
  clearRecipeSelection();
  if (detail && !recipeEnsureBusy) detail.textContent = uiText("recipeListLoading");
  // Open immediately so a slow /api/recipes (or a later refreshRecipeChoices seq
  // cancel) cannot leave the user with no popup at all.
  recipeListLoading = true;
  openRecipeGridDialog();
  loadRecipesForCountry({ keepSelection: false, openGrid: true })
    .then(() => {
      if (recipeGridWanted) openRecipeGridDialog({ keepFilter: true, keepCreateName: true });
      if (detail && !recipeEnsureBusy) {
        detail.textContent = recipeRows.length ? "" : uiText(recipeByBody ? "emptyRecipesBody" : "emptyRecipes");
      }
    })
    .catch((err) => {
      recipeListLoading = false;
      if (recipeGridWanted) refreshRecipeGridDialog();
      if (detail) detail.textContent = formatApiError(err);
    });
}

async function reloadRecipesForLanguage() {
  const countryInput = document.getElementById("recipe-country");
  if (countryInput && countryNames.includes(countryInput.value.trim())) {
    // Language switch reloads labels only — do not open the recipe grid.
    await loadRecipesForCountry({ keepSelection: true, openGrid: false });
    if (recipeGridDialogEl()?.open) refreshRecipeGridDialog();
    return;
  }
  const pick = document.getElementById("recipe-name");
  const typed = pick ? recipeNamePlain(pick.value) : "";
  if (typed) await loadRecipesByName(typed, { keepSelection: true });
  if (recipeGridDialogEl()?.open) refreshRecipeGridDialog();
}

function bindRecipePickers() {
  const country = document.getElementById("recipe-country");
  const countryList = document.getElementById("recipe-country-list");
  const pick = document.getElementById("recipe-name");
  const pickList = document.getElementById("recipe-name-list");
  if (!country || !pick || country.dataset.bound) return;
  country.dataset.bound = "1";
  bindRecipeGridDialog();
  country.placeholder = uiText("pickCountry");
  pick.placeholder = uiText("pickRecipe");
  const bodyBtn = document.getElementById("recipe-body-advice");
  if (bodyBtn) {
    bodyBtn.addEventListener("click", () => {
      recipeByBody = bodyBtn.getAttribute("aria-pressed") !== "true";
      bodyBtn.setAttribute("aria-pressed", recipeByBody ? "true" : "false");
      refreshRecipeChoices({ keepSelection: true }).catch((err) => {
        const detail = document.getElementById("recipe-detail");
        if (detail) detail.textContent = formatApiError(err);
      });
    });
  }
  const showCountries = () => renderCombo(country, countryList, countryNames, () => {
    // Clear prior dish and load this country's recipes for a fresh pick.
    onRecipeCountryChosen();
  }, "prefix");
  const hasCountry = () => countryNames.includes(country.value.trim());
  const usableRecipeLabels = () => {
    if (hasCountry()) return recipeRows.map(recipeLabel);
    // No country: show cross-country hits with country tags.
    return recipeRows.map(recipeLabelWithCountry);
  };
  const pickRecipeFromCombo = (label) => {
    const row = rememberRecipeChoice(label);
    const pickEl = document.getElementById("recipe-name");
    const listEl = document.getElementById("recipe-name-list");
    if (pickEl) pickEl.value = row ? recipeLabel(row) : recipeNamePlain(label);
    closeCombo(pickEl, listEl);
    closeRecipeGridDialog();
    showSelectedRecipe();
  };
  const showAllRecipes = () => {
    if (hasCountry()) {
      // Focus restore after closing the modal must not bounce the grid back open.
      if (shouldSuppressRecipeGridFocusOpen()) return;
      // Country selected: open the multi-column grid popup (not a one-row dropdown).
      closeCombo(pick, pickList);
      if (!recipeRows.length) {
        loadRecipesForCountry({ keepSelection: true, openGrid: true }).catch((err) => {
          const box = document.getElementById("recipe-detail");
          if (box) box.textContent = formatApiError(err);
        });
      } else {
        openRecipeGridDialog();
      }
      return;
    }
    const labels = usableRecipeLabels();
    if (!labels.length) {
      // Allow typing a dish with no country selected.
      closeCombo(pick, pickList);
      return;
    }
    renderCombo(pick, pickList, labels, pickRecipeFromCombo, "contains");
  };
  const startCreateRecipe = (typedName) => {
    const plain = recipeNamePlain(typedName);
    if (!plain) return;
    if (!hasCountry()) {
      const detail = document.getElementById("recipe-detail");
      if (detail) detail.textContent = uiText("recipePickCountryToCreate");
      country.focus();
      showCountries();
      return;
    }
    ensureRecipeFromInput({ name: plain, forceCreate: true }).catch((err) => {
      const box = document.getElementById("recipe-detail");
      if (box) box.textContent = formatApiError(err) || uiText("recipeEnsureFailed");
    });
  };
  let recipeNameSearchTimer = 0;
  const filterRecipes = () => {
    if (hasCountry()) {
      // Keep typing in the field while country is set — open/filter the grid.
      // (No-country name-search .then must not reach here after a dish pick:
      // rememberRecipeChoice bumps recipeListSeq and the callback bails on hasCountry.)
      const dialog = recipeGridDialogEl();
      const filterInput = document.getElementById("recipe-grid-filter");
      if (filterInput) filterInput.value = recipeNamePlain(pick.value);
      if (dialog && dialog.open) refreshRecipeGridDialog();
      else openRecipeGridDialog({ keepFilter: true, keepCreateName: true });
      return;
    }
    const labels = usableRecipeLabels();
    renderCombo(pick, pickList, labels, pickRecipeFromCombo, "contains", uiText("searchEmpty"), {
      onEmptyCreate: startCreateRecipe,
    });
  };
  const searchRecipesWithoutCountry = () => {
    if (hasCountry()) return;
    const typed = recipeNamePlain(pick.value);
    window.clearTimeout(recipeNameSearchTimer);
    if (!typed) {
      recipeRows = [];
      filterRecipes();
      return;
    }
    recipeNameSearchTimer = window.setTimeout(() => {
      // loadRecipesByName does ++recipeListSeq; rememberRecipeChoice also bumps it
      // on pick so a later .then must not reopen combo/grid.
      const expectedSeq = recipeListSeq + 1;
      loadRecipesByName(typed, { keepSelection: true })
        .then(() => {
          if (expectedSeq !== recipeListSeq) return;
          // Country filled by an exact pick while search was in flight — done.
          if (hasCountry()) return;
          filterRecipes();
          showRecipeSearchStatus(pick.value);
        })
        .catch((err) => {
          if (expectedSeq !== recipeListSeq) return;
          const box = document.getElementById("recipe-detail");
          if (box) box.textContent = formatApiError(err);
        });
    }, 220);
  };
  country.addEventListener("focus", showCountries);
  country.addEventListener("click", showCountries);
  country.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeCombo(country, countryList);
    if (event.key !== "Enter") return;
    event.preventDefault();
    const button = countryList.querySelector("button");
    if (!button) return;
    country.value = button.textContent;
    closeCombo(country, countryList);
    onRecipeCountryChosen();
  });
  country.addEventListener("input", () => {
    showCountries();
    const exact = countryNames.includes(country.value.trim());
    if (exact) {
      onRecipeCountryChosen();
    } else {
      // Country changed away from a valid pick — clear dish so it cannot stick from the old country.
      clearRecipeSelection();
      closeCombo(pick, pickList);
      closeRecipeGridDialog();
      const detail = document.getElementById("recipe-detail");
      if (detail && !recipeEnsureBusy) detail.textContent = "";
    }
  });
  country.addEventListener("blur", () => closeCombo(country, countryList));
  pick.addEventListener("focus", showAllRecipes);
  pick.addEventListener("click", showAllRecipes);
  pick.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeCombo(pick, pickList);
      closeRecipeGridDialog();
    }
    if (event.key !== "Enter") return;
    event.preventDefault();
    const typed = pick.value.trim();
    if (hasCountry()) {
      closeCombo(pick, pickList);
      if (findRecipeByTypedName(typed)) {
        rememberRecipeChoice(typed);
        showSelectedRecipe();
        return;
      }
      openRecipeGridDialog();
      const createName = document.getElementById("recipe-grid-new-name");
      if (createName && typed) createName.value = recipeNamePlain(typed);
      showRecipeSearchStatus(typed);
      return;
    }
    const optionButtons = [...pickList.querySelectorAll("button:not(.combo-create-btn)")];
    const exactBtn = optionButtons.find((btn) => btn.textContent === typed);
    const button = exactBtn || (optionButtons.length === 1 ? optionButtons[0] : null);
    if (button && findRecipeByTypedName(button.textContent)) {
      pickRecipeFromCombo(button.textContent);
      return;
    }
    closeCombo(pick, pickList);
    // Enter without an exact list pick: open filter + create button; never silent-create.
    filterRecipes();
    showRecipeSearchStatus(typed);
  });
  pick.addEventListener("input", () => {
    if (!hasCountry()) searchRecipesWithoutCountry();
    else {
      // With country, typing filters the grid popup rather than a single-row dropdown.
      const dialog = recipeGridDialogEl();
      const filterInput = document.getElementById("recipe-grid-filter");
      if (filterInput) filterInput.value = recipeNamePlain(pick.value);
      if (dialog && dialog.open) refreshRecipeGridDialog();
      showRecipeSearchStatus(pick.value);
    }
  });
  pick.addEventListener("blur", () => {
    closeCombo(pick, pickList);
    const typed = pick.value.trim();
    if (!typed || findRecipeByTypedName(typed)) return;
    // No silent create on blur — user taps「建立此食譜」explicitly.
    showRecipeSearchStatus(typed);
  });
  // Outside-click closes the small no-country combo list (and country combo).
  if (!document.documentElement.dataset.recipeComboOutsideBound) {
    document.documentElement.dataset.recipeComboOutsideBound = "1";
    document.addEventListener("mousedown", (event) => {
      const target = event.target;
      if (!(target instanceof Element)) return;
      const countryInput = document.getElementById("recipe-country");
      const countryListEl = document.getElementById("recipe-country-list");
      const pickInput = document.getElementById("recipe-name");
      const pickListEl = document.getElementById("recipe-name-list");
      if (
        countryListEl
        && !countryListEl.hidden
        && !countryListEl.contains(target)
        && target !== countryInput
      ) {
        closeCombo(countryInput, countryListEl);
      }
      if (
        pickListEl
        && !pickListEl.hidden
        && !pickListEl.contains(target)
        && target !== pickInput
      ) {
        closeCombo(pickInput, pickListEl);
      }
    });
  }
}

function isSameLocalDay(recordDate) {
  if (!recordDate) return false;
  const text = String(recordDate).replace("T", " ").slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return text === `${y}-${m}-${d}`;
}

/** Prefer API today_feeling; else scan same-day rows (skip blank later shots). */
function sameDayFeelingFromRecords(data) {
  const fromApi = data && data.today_feeling;
  if (fromApi && (fromApi.symptoms || fromApi.discomfort)) {
    return {
      symptoms: String(fromApi.symptoms || "").trim(),
      discomfort: String(fromApi.discomfort || "").trim(),
    };
  }
  let symptoms = "";
  let discomfort = "";
  const rows = (data && data.records) || [];
  for (const row of rows) {
    if (!isSameLocalDay(row.record_date)) break;
    if (!symptoms && String(row.symptoms || "").trim()) {
      symptoms = String(row.symptoms).trim();
    }
    if (!discomfort && String(row.discomfort || "").trim()) {
      discomfort = String(row.discomfort).trim();
    }
    if (symptoms && discomfort) break;
  }
  return { symptoms, discomfort };
}

/** Prefill empty feeling fields from same-day saved values; never wipe typed text. */
function prefillFeelingFields(data) {
  const feeling = sameDayFeelingFromRecords(data);
  const symEl = document.getElementById("symptoms");
  const disEl = document.getElementById("discomfort");
  if (symEl && feeling.symptoms && !String(symEl.value || "").trim()) {
    symEl.value = feeling.symptoms;
  }
  if (disEl && feeling.discomfort && !String(disEl.value || "").trim()) {
    disEl.value = feeling.discomfort;
  }
}

/** Newest-first fill of today's face/tongue/stool/urine so a later face-only row cannot wipe them. */
function mergeSameDayJudgmentRecord(records) {
  const rows = [];
  for (const row of records || []) {
    if (!isSameLocalDay(row.record_date)) break;
    rows.push(row);
  }
  if (!rows.length) return null;
  const latest = { ...rows[0] };
  const region = {
    face_color: latest.face_color || null,
    lip_color: latest.lip_color || null,
    tongue_body_color: latest.tongue_body_color || null,
    tongue_coat_color: latest.tongue_coat_color || null,
  };
  const oh = { ...(latest.organ_health || {}) };
  const dm = { ...(oh.day_modalities || {}) };
  const su = { ...(oh.stool_urine || {}) };
  for (let i = 1; i < rows.length; i += 1) {
    const row = rows[i];
    if (!latest.tongue_grid && row.tongue_grid) latest.tongue_grid = row.tongue_grid;
    if (!latest.face_grid && row.face_grid) latest.face_grid = row.face_grid;
    for (const key of ["face_color", "lip_color", "tongue_body_color", "tongue_coat_color"]) {
      if (!latest[key] && row[key]) latest[key] = row[key];
      if (!region[key] && row[key]) region[key] = row[key];
    }
    const rowDm = (row.organ_health && row.organ_health.day_modalities) || {};
    for (const key of ["face", "tongue", "stool", "urine", "pulse"]) {
      if (!dm[key] && rowDm[key]) dm[key] = rowDm[key];
      else if (
        key === "face" &&
        dm.face &&
        rowDm.face &&
        typeof dm.face === "object" &&
        typeof rowDm.face === "object"
      ) {
        if (dm.face.mst == null && rowDm.face.mst != null) dm.face.mst = rowDm.face.mst;
        if (!dm.face.lab && rowDm.face.lab) dm.face.lab = rowDm.face.lab;
      }
    }
    const rowSu = (row.organ_health && row.organ_health.stool_urine) || {};
    for (const key of ["stool", "urine"]) {
      // Treat null as missing (face-only rows may write stool:null and block fill).
      if (!(su[key] && typeof su[key] === "object") && rowSu[key] && typeof rowSu[key] === "object") {
        su[key] = rowSu[key];
      }
      if (!(latest[key] && typeof latest[key] === "object") && row[key] && typeof row[key] === "object") {
        latest[key] = row[key];
      }
    }
    if (!su.findings && Array.isArray(rowSu.findings)) su.findings = rowSu.findings;
  }
  for (const kind of ["stool", "urine"]) {
    if (!(su[kind] && typeof su[kind] === "object") && dm[kind] && dm[kind].note) {
      su[kind] = dm[kind].note;
    }
    if (!(latest[kind] && typeof latest[kind] === "object") && su[kind]) {
      latest[kind] = su[kind];
    }
  }
  oh.day_modalities = dm;
  oh.stool_urine = su;
  latest.organ_health = oh;
  latest.region_colors = region;
  // Keep same-day face MST across face→stool/urine reloads (designer tip UI).
  if (!(Number(latest.mst) >= 1 && Number(latest.mst) <= 10)) {
    for (const row of rows) {
      const mstN = mstFromFacePayload(row);
      if (mstN != null) {
        latest.mst = mstN;
        break;
      }
    }
  }
  return latest;
}

async function loadRecords(opts = {}) {
  const data = await api("/api/records");
  const box = document.getElementById("records");
  renderTrend(data.trend);
  prefillFeelingFields(data);
  if (!data.records.length) {
    box.textContent = "尚無紀錄";
    renderComplexionHistory([]);
    return;
  }
  const latest =
    data.today_judgment ||
    mergeSameDayJudgmentRecord(data.records) ||
    data.records[0];
  const feeling = sameDayFeelingFromRecords(data);
  const oh = latest.organ_health || {};
  const su = oh.stool_urine || {};
  const dmFindings = findingsFromDayModalities(oh);
  const circleFindings = Array.isArray(su.findings) ? su.findings.slice() : [];
  const textBits = [
    feeling.symptoms || latest.symptoms,
    feeling.discomfort || latest.discomfort,
  ].filter(Boolean);
  // Keep today's modality findings; do not replace them with only symptoms.
  const mergedFindings = (dmFindings.length ? dmFindings : circleFindings).concat(textBits);
  const findings = opts.preserveFindings ? undefined : mergedFindings;
  if (!opts.skipResult) {
    const region = latest.region_colors || {};
    const payload = {
      scores: latest,
      patterns: latest,
      overlays: latest.overlays || {},
      pattern_scores: latest.pattern_scores,
      organ_health: latest.organ_health,
      stool: latest.stool || su.stool || null,
      urine: latest.urine || su.urine || null,
      findings: findings || textBits,
      diet_advice: latest.diet_advice,
      diet_url: latest.diet_url,
      diet_video_url: latest.diet_video_url,
      diet_query: latest.diet_query,
      diet_video_query: latest.diet_video_query,
      acupoint_url: latest.acupoint_url,
      acupoint_video_url: latest.acupoint_video_url,
      acupoint_query: latest.acupoint_query,
      acupoint_video_query: latest.acupoint_video_query,
      color_label: latest.color_label
        || [latest.face_color, latest.lip_color, latest.tongue_body_color, latest.tongue_coat_color].filter(Boolean).join("／"),
      region_colors: {
        face_color: region.face_color || latest.face_color || null,
        lip_color: region.lip_color || latest.lip_color || null,
        tongue_body_color: region.tongue_body_color || latest.tongue_body_color || null,
        tongue_coat_color: region.tongue_coat_color || latest.tongue_coat_color || null,
      },
      face_grid: latest.face_grid,
      tongue_grid: latest.tongue_grid,
      mst: latest.mst || mstFromFacePayload(latest) || undefined,
      complexion: (latest.face_grid && latest.face_grid.complexion) || {
        bias: latest.complexion_label,
        hex: latest.complexion_hex,
      },
      disclaimer: (typeof uiText === "function"
        ? uiText("dayCumulativeDisclaimer")
        : "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。"),
    };
    renderResult(payload);
  } else {
    // Live shot just rendered — refresh persistent day panel from DB merge.
    // Keep mst so a later stool/urine skipResult cannot wipe designer MST：N.
    updateCircleLinesFromResult({
      organ_health: latest.organ_health,
      stool: su.stool || null,
      urine: su.urine || null,
      findings: mergedFindings,
      face_grid: latest.face_grid,
      mst: latest.mst || mstFromFacePayload(latest) || undefined,
    });
    renderCircleResultPanel();
  }
  renderComplexionHistory(data.records);
  const shownOrgans = visibleOrgans();
  const head = ["日期", "狀況", ...shownOrgans.map((o) => o.name), "食療"].map((h) => `<th>${h}</th>`).join("");
  const rows = data.records
    .map((r) => {
      const date = (r.record_date || "").toString().replace("T", " ").slice(0, 19);
      const cells = shownOrgans.map((o) => {
        const score = r[o.score];
        if (!isRealOrganScore(score)) {
          const prompt = organShootPrompt({ organ_health: r.organ_health, scores: r, ...r }, o);
          return `<td class="score-missing">${prompt}</td>`;
        }
        const pattern = patternLabel(score, r[o.pattern]);
        return `<td>${shownScore(score)} ${pattern}</td>`;
      }).join("");
      // Prefer empty cell over diet_advice prose (建議參考：…教學參考非診斷。).
      return `<tr><td>${date}</td><td>${(r.symptoms || "").slice(0, 12)}</td>${cells}<td></td></tr>`;
    })
    .join("");
  box.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table>`;
}

async function initMealCalendar() {
  const dateInput = document.getElementById("meal-date");
  if (!dateInput) return;
  if (!mealSelectedDate) mealSelectedDate = todayIsoDate();
  dateInput.value = mealSelectedDate;
  const parts = mealSelectedDate.split("-").map(Number);
  mealViewYear = parts[0];
  mealViewMonth = parts[1];
  bindMealCalendarControls();
  await refreshMealViews();
}

function bindMealCalendarControls() {
  const dateInput = document.getElementById("meal-date");
  const prev = document.getElementById("meal-month-prev");
  const next = document.getElementById("meal-month-next");
  const addBtn = document.getElementById("meal-add-btn");
  if (dateInput && !dateInput.dataset.bound) {
    dateInput.dataset.bound = "1";
    dateInput.addEventListener("change", async () => {
      if (!dateInput.value) return;
      mealSelectedDate = dateInput.value;
      const parts = mealSelectedDate.split("-").map(Number);
      mealViewYear = parts[0];
      mealViewMonth = parts[1];
      await refreshMealViews();
    });
  }
  if (prev && !prev.dataset.bound) {
    prev.dataset.bound = "1";
    prev.addEventListener("click", async () => {
      mealViewMonth -= 1;
      if (mealViewMonth < 1) {
        mealViewMonth = 12;
        mealViewYear -= 1;
      }
      await loadMealMonth();
      renderMealCalendarGrid();
      // Trend uses rolling history, not the calendar month.
      if (mealTrendData) renderMealNutrientTrend(mealTrendData);
    });
  }
  if (next && !next.dataset.bound) {
    next.dataset.bound = "1";
    next.addEventListener("click", async () => {
      mealViewMonth += 1;
      if (mealViewMonth > 12) {
        mealViewMonth = 1;
        mealViewYear += 1;
      }
      await loadMealMonth();
      renderMealCalendarGrid();
      if (mealTrendData) renderMealNutrientTrend(mealTrendData);
    });
  }
  if (addBtn && !addBtn.dataset.bound) {
    addBtn.dataset.bound = "1";
    addBtn.addEventListener("click", () => addSelectedRecipeMeal());
  }
  const cancelEdit = document.getElementById("meal-cancel-edit-btn");
  if (cancelEdit && !cancelEdit.dataset.bound) {
    cancelEdit.dataset.bound = "1";
    cancelEdit.addEventListener("click", () => {
      clearMealEditMode();
      const mealMsg = document.getElementById("meal-msg");
      if (mealMsg) {
        mealMsg.textContent = "";
        mealMsg.className = "status";
      }
    });
  }
  syncMealEditChrome();
  const stepsSave = document.getElementById("meal-steps-save-btn");
  if (stepsSave && !stepsSave.dataset.bound) {
    stepsSave.dataset.bound = "1";
    stepsSave.addEventListener("click", () => saveMealActualSteps());
  }
}

async function saveMealActualSteps() {
  const msg = document.getElementById("meal-steps-msg");
  const input = document.getElementById("meal-steps-input");
  if (!input) return;
  if (typeof getToken === "function" && !getToken()) {
    if (msg) {
      msg.textContent = uiText("mealStepsNeedLogin");
      msg.className = "status err";
    }
    return;
  }
  const raw = String(input.value || "").trim();
  if (raw === "" || Number.isNaN(Number(raw))) {
    if (msg) {
      msg.textContent = uiText("mealStepsManualLabel");
      msg.className = "status err";
    }
    return;
  }
  try {
    const data = await api("/api/activity/today", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        date: mealSelectedDate,
        steps: Math.round(Number(raw)),
        source: "web_manual",
      }),
    });
    if (data.day) mealDayData = data.day;
    if (msg) {
      msg.textContent = uiText("mealStepsSaved");
      msg.className = "status ok";
    }
    renderMealDay();
  } catch (err) {
    if (msg) {
      msg.textContent = formatApiError(err);
      msg.className = "status err";
    }
  }
}

async function refreshMealViews() {
  await Promise.all([loadMealMonth(), loadMealTrend(), loadMealDay()]);
  renderMealCalendarGrid();
  renderMealDay();
}

async function loadMealMonth() {
  if (!mealViewYear || !mealViewMonth) return;
  mealMonthData = await api(`/api/meals/month?year=${mealViewYear}&month=${mealViewMonth}`);
  const label = document.getElementById("meal-month-label");
  if (label) label.textContent = `${mealViewYear}-${pad2(mealViewMonth)}`;
}

async function loadMealTrend() {
  mealTrendData = await api(`/api/meals/trend?days=${MEAL_TREND_DAYS}`);
}

async function loadMealDay() {
  if (!mealSelectedDate) return;
  const lang = encodeURIComponent(getUiLang());
  mealDayData = await api(
    `/api/meals/day?date=${encodeURIComponent(mealSelectedDate)}&lang=${lang}`,
  );
}

function renderMealCalendarGrid() {
  const grid = document.getElementById("meal-calendar-grid");
  if (!grid || !mealMonthData) return;
  const dows = ["一", "二", "三", "四", "五", "六", "日"];
  const days = mealMonthData.days || [];
  const first = new Date(mealViewYear, mealViewMonth - 1, 1);
  let startPad = (first.getDay() + 6) % 7; // Monday-first
  const byDate = {};
  days.forEach((d) => { byDate[d.date] = d; });
  const today = todayIsoDate();
  const frag = document.createDocumentFragment();
  dows.forEach((name) => {
    const el = document.createElement("div");
    el.className = "meal-cal-dow";
    el.textContent = name;
    frag.appendChild(el);
  });
  for (let i = 0; i < startPad; i += 1) {
    const pad = document.createElement("div");
    pad.className = "meal-cal-pad";
    frag.appendChild(pad);
  }
  const lastDay = days.length || new Date(mealViewYear, mealViewMonth, 0).getDate();
  for (let day = 1; day <= lastDay; day += 1) {
    const iso = `${mealViewYear}-${pad2(mealViewMonth)}-${pad2(day)}`;
    const info = byDate[iso] || { meal_count: 0, kcal_pct: null, has_meals: false };
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "meal-cal-cell";
    if (iso === mealSelectedDate) btn.classList.add("is-selected");
    if (iso === today) btn.classList.add("is-today");
    if (info.has_meals) btn.classList.add("has-meals");
    const num = document.createElement("span");
    num.className = "meal-cal-daynum";
    num.textContent = String(day);
    btn.appendChild(num);
    if (info.has_meals) {
      const meta = document.createElement("span");
      meta.className = "meal-cal-meta";
      const pct = info.kcal_pct == null ? "" : uiText("mealKcalPct").replace("{n}", String(info.kcal_pct));
      meta.textContent = [uiText("mealCountLabel").replace("{n}", String(info.meal_count)), pct].filter(Boolean).join(" · ");
      btn.appendChild(meta);
    }
    btn.addEventListener("click", async () => {
      mealSelectedDate = iso;
      const dateInput = document.getElementById("meal-date");
      if (dateInput) dateInput.value = iso;
      await loadMealDay();
      renderMealCalendarGrid();
      renderMealDay();
    });
    frag.appendChild(btn);
  }
  grid.replaceChildren(frag);
}

function renderMealDay() {
  const list = document.getElementById("meal-list");
  const meta = document.getElementById("meal-day-meta");
  const empty = document.getElementById("meal-chart-empty");
  if (!list || !mealDayData) return;
  const meals = mealDayData.meals || [];
  if (meta) {
    meta.textContent = uiText("mealTargetMeta")
      .replace("{band}", mealDayData.age_band || "")
      .replace("{gender}", mealDayData.gender || "");
  }
  if (!meals.length) {
    list.textContent = uiText("mealEmptyDay");
  } else {
    const frag = document.createDocumentFragment();
    meals.forEach((meal) => {
      const row = document.createElement("div");
      row.className = "meal-item";
      const main = document.createElement("div");
      main.className = "meal-item-main";
      const kcal = meal.nutrients && meal.nutrients["每日熱量(大卡)"];
      const title = document.createElement("div");
      title.className = "meal-item-title";
      const slotLabel = typeof localizeMealSlot === "function"
        ? localizeMealSlot(meal.meal_slot)
        : (meal.meal_slot || "");
      title.textContent = `${slotLabel} · ${meal.recipe_name || ""} × ${meal.servings}`
        + (kcal != null ? ` · ${Math.round(kcal)} kcal` : "");
      main.appendChild(title);
      const methodUrl = (meal.method_url || "").trim();
      const methodQuery = (meal.method_query || "").trim();
      if (methodUrl && (meal.recipe_name || "").trim()) {
        const method = document.createElement("a");
        method.className = "meal-item-method";
        method.href = methodUrl;
        method.target = "_blank";
        method.rel = "noreferrer";
        method.textContent = uiText("mealMethodLink");
        if (methodQuery) method.title = methodQuery;
        main.appendChild(method);
      }
      row.appendChild(main);
      const actions = document.createElement("div");
      actions.className = "meal-item-actions";
      // Edit control removed (HIRE-93): row edit button was a no-op in practice.
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "ghost";
      remove.textContent = uiText("mealRemove");
      remove.addEventListener("click", async () => {
        try {
          const data = await api(`/api/meals/${meal.meal_id}?date=${encodeURIComponent(mealSelectedDate)}`, {
            method: "DELETE",
          });
          if (mealEditId != null && Number(mealEditId) === Number(meal.meal_id)) {
            clearMealEditMode();
          }
          mealDayData = data.day;
          const mealMsg = document.getElementById("meal-msg");
          if (mealMsg) {
            mealMsg.textContent = uiText("mealDeleted");
            mealMsg.className = "status ok";
          }
          await loadMealMonth();
          renderMealCalendarGrid();
          renderMealDay();
        } catch (err) {
          const mealMsg = document.getElementById("meal-msg");
          if (mealMsg) {
            mealMsg.textContent = formatApiError(err);
            mealMsg.className = "status err";
          }
        }
      });
      actions.appendChild(remove);
      row.appendChild(actions);
      frag.appendChild(row);
    });
    list.replaceChildren(frag);
  }
  if (empty) {
    const hasTargets = mealDayData && mealDayData.targets && Object.keys(mealDayData.targets).length;
    empty.classList.toggle("hidden", Boolean(hasTargets) || meals.length > 0);
    empty.textContent = typeof Chart === "undefined"
      ? uiText("mealChartMissingLib")
      : uiText("mealChartEmpty");
  }
  renderMealSteps(mealDayData);
  renderMealCharts(mealDayData);
  renderMealNutrientTrend(mealTrendData || mealMonthData);
  renderMealAffiliateCarousels(mealDayData);
}

function formatStepsSource(source) {
  const key = String(source || "").toLowerCase();
  if (key === "android_health_connect") return uiText("mealStepsSourceHc");
  if (key === "android_sensor") return uiText("mealStepsSourceSensor");
  if (key === "web_manual" || key === "manual") return uiText("mealStepsSourceManual");
  return source || uiText("mealStepsSourceManual");
}

function renderMealSteps(day) {
  const kcalEl = document.getElementById("meal-steps-kcal");
  const summaryEl = document.getElementById("meal-steps-summary");
  const remainingEl = document.getElementById("meal-steps-remaining");
  const burnedEl = document.getElementById("meal-steps-burned");
  const formulaEl = document.getElementById("meal-steps-formula");
  const intakeBar = document.getElementById("meal-kcal-intake-bar");
  const burnBar = document.getElementById("meal-kcal-burn-bar");
  const intakeLabelEl = document.getElementById("meal-kcal-intake-label");
  const burnLabelEl = document.getElementById("meal-kcal-burn-label");
  const burnLabelAboveEl = document.getElementById("meal-kcal-burn-label-above");
  const needMark = document.getElementById("meal-kcal-need-mark");
  const needLabel = document.getElementById("meal-kcal-ruler-need");
  const netEl = document.getElementById("meal-kcal-net");
  const input = document.getElementById("meal-steps-input");
  if (!summaryEl) return;

  const intake = Number(
    day && day.calories_intake != null
      ? day.calories_intake
      : (day && day.totals && day.totals["每日熱量(大卡)"]) || 0
  );
  const recommended = Number(day && day.recommended_steps != null ? day.recommended_steps : 0);
  const k = Number(day && day.kcal_per_step != null ? day.kcal_per_step : 0.04);
  const minS = Number(day && day.steps_min != null ? day.steps_min : 3000);
  const maxS = Number(day && day.steps_max != null ? day.steps_max : 15000);
  const actual = day && day.actual_steps != null ? Number(day.actual_steps) : null;
  const burned = day && day.burned_kcal != null ? Number(day.burned_kcal) : null;
  const burnedSafe = burned != null && !Number.isNaN(burned) ? Math.max(0, burned) : 0;
  const gap = actual == null
    ? null
    : (day.steps_gap != null ? Number(day.steps_gap) : actual - recommended);
  const targetRaw = day && day.calories_target != null
    ? Number(day.calories_target)
    : (day && day.targets && day.targets["每日熱量(大卡)"] != null
      ? Number(day.targets["每日熱量(大卡)"])
      : null);
  const targetNum = targetRaw != null && !Number.isNaN(targetRaw) && targetRaw > 0
    ? targetRaw
    : null;
  const target = targetNum != null ? Math.round(targetNum) : "—";
  const surplusRaw = day && day.calories_surplus != null
    ? Number(day.calories_surplus)
    : (targetNum != null ? Math.round(intake - targetNum) : null);
  const surplus = surplusRaw == null || Number.isNaN(surplusRaw)
    ? "—"
    : (surplusRaw > 0 ? `+${Math.round(surplusRaw)}` : String(Math.round(surplusRaw)));
  const net = Math.round((intake - burnedSafe) * 10) / 10;

  if (kcalEl) {
    if (intake > 0) {
      kcalEl.textContent = uiText("mealStepsKcal")
        .replace("{intake}", String(Math.round(intake)))
        .replace("{target}", String(target))
        .replace("{surplus}", surplus)
        .replace("{recommended}", String(recommended));
    } else {
      kcalEl.textContent = uiText("mealStepsKcalEmpty");
    }
  }

  // Daily need spans ~half the track; remaining half absorbs intake overflow.
  // Yellow = intake L→R. Green burn from yellow tip R→L as overlay. Never >100%.
  const halfScale = targetNum != null ? targetNum * 2 : null;
  const scale = Math.max(halfScale || 0, intake, burnedSafe, 1);
  const intakePct = Math.min(100, Math.max(0, (100 * intake) / scale));
  const burnPctRaw = Math.max(0, (100 * burnedSafe) / scale);
  const burnWidthPct = Math.min(burnPctRaw, intakePct);
  const burnLeftPct = Math.max(0, intakePct - burnWidthPct);
  const needPct = targetNum != null
    ? Math.min(100, Math.max(0, (100 * targetNum) / scale))
    : 50;
  if (intakeBar) intakeBar.style.width = `${intakePct}%`;
  if (burnBar) {
    burnBar.style.left = `${burnLeftPct}%`;
    burnBar.style.width = `${burnWidthPct}%`;
  }
  if (intakeLabelEl) {
    intakeLabelEl.textContent = intake > 0
      ? uiText("mealKcalBarIntake").replace("{n}", String(Math.round(intake)))
      : "";
    intakeLabelEl.style.display = intake > 0 ? "" : "none";
  }
  const burnText = burnedSafe > 0
    ? uiText("mealKcalBarBurn").replace("{n}", String(Math.round(burnedSafe)))
    : "";
  if (burnLabelEl) {
    burnLabelEl.textContent = burnText;
    // Measure after layout: if green bar is too narrow for the label, lift it above.
    burnLabelEl.style.display = burnedSafe > 0 ? "" : "none";
  }
  if (burnLabelAboveEl) {
    burnLabelAboveEl.textContent = burnText;
    burnLabelAboveEl.hidden = true;
  }
  const placeBurnLabel = () => {
    if (!burnedSafe || burnWidthPct <= 0) {
      if (burnLabelEl) burnLabelEl.style.display = "none";
      if (burnLabelAboveEl) burnLabelAboveEl.hidden = true;
      return;
    }
    const pad = 8;
    const barW = burnBar ? burnBar.clientWidth : 0;
    const textW = burnLabelEl ? burnLabelEl.scrollWidth : 0;
    const fitsInside = barW >= textW + pad && textW > 0;
    if (burnLabelEl) burnLabelEl.style.display = fitsInside ? "" : "none";
    if (burnLabelAboveEl) {
      if (fitsInside) {
        burnLabelAboveEl.hidden = true;
      } else {
        burnLabelAboveEl.hidden = false;
        burnLabelAboveEl.style.left = `${burnLeftPct + burnWidthPct / 2}%`;
      }
    }
  };
  requestAnimationFrame(placeBurnLabel);
  if (needMark) {
    needMark.style.left = `${needPct}%`;
    needMark.style.display = targetNum != null ? "" : "none";
  }
  if (needLabel) {
    needLabel.textContent = targetNum != null
      ? uiText("mealKcalRulerNeed").replace("{target}", String(target))
      : "— kcal";
    needLabel.style.left = `${needPct}%`;
  }

  if (netEl) {
    netEl.classList.remove("is-over", "is-under", "is-equal");
    if (!(intake > 0 || burnedSafe > 0)) {
      netEl.textContent = uiText("mealKcalNetEmpty");
    } else if (targetNum == null) {
      netEl.textContent = uiText("mealKcalNetNoTarget").replace("{net}", String(net));
    } else {
      const diff = Math.round((net - targetNum) * 10) / 10;
      if (diff > 0) {
        netEl.classList.add("is-over");
        netEl.textContent = uiText("mealKcalNetOver")
          .replace("{net}", String(net))
          .replace("{target}", String(target))
          .replace("{over}", String(diff));
      } else if (diff < 0) {
        netEl.classList.add("is-under");
        netEl.textContent = uiText("mealKcalNetUnder")
          .replace("{net}", String(net))
          .replace("{target}", String(target))
          .replace("{under}", String(Math.abs(diff)));
      } else {
        netEl.classList.add("is-equal");
        netEl.textContent = uiText("mealKcalNetEqual")
          .replace("{net}", String(net))
          .replace("{target}", String(target));
      }
    }
  }

  if (actual == null) {
    summaryEl.textContent = uiText("mealStepsNoActual")
      .replace("{recommended}", String(recommended));
  } else {
    const gapText = gap > 0 ? `+${gap}` : String(gap);
    summaryEl.textContent = uiText("mealStepsSummary")
      .replace("{actual}", String(actual))
      .replace("{recommended}", String(recommended))
      .replace("{gap}", gapText);
  }

  if (remainingEl) {
    if (actual == null) {
      remainingEl.textContent = uiText("mealStepsRemainingUnknown")
        .replace("{recommended}", String(recommended));
    } else {
      const remain = recommended - actual;
      if (remain > 0) {
        remainingEl.textContent = uiText("mealStepsRemainingNeed").replace("{n}", String(remain));
      } else if (remain < 0) {
        remainingEl.textContent = uiText("mealStepsRemainingDone").replace("{n}", String(-remain));
      } else {
        remainingEl.textContent = uiText("mealStepsRemainingExact");
      }
    }
  }

  if (burnedEl) {
    if (burned == null) {
      burnedEl.textContent = uiText("mealStepsBurnedNone");
    } else {
      const delta = Math.round((burned - intake) * 10) / 10;
      const deltaText = delta > 0 ? `+${delta}` : String(delta);
      burnedEl.textContent = uiText("mealStepsBurned")
        .replace("{burned}", String(burned))
        .replace("{source}", formatStepsSource(day && day.steps_source))
        .replace("{delta}", deltaText);
    }
  }

  if (formulaEl) {
    formulaEl.textContent = uiText("mealStepsFormula")
      .replace("{k}", String(k))
      .replace("{min}", String(minS))
      .replace("{max}", String(maxS));
  }

  if (input && document.activeElement !== input) {
    input.value = actual != null ? String(actual) : "";
  }
}

function destroyMealChart(kind) {
  if (kind === "intake" && mealIntakeChart) {
    mealIntakeChart.destroy();
    mealIntakeChart = null;
  } else if (kind === "surplus" && mealSurplusChart) {
    mealSurplusChart.destroy();
    mealSurplusChart = null;
  } else if (kind === "trend" && mealNutrientTrendChart) {
    mealNutrientTrendChart.destroy();
    mealNutrientTrendChart = null;
  }
}

function renderMealCharts(day) {
  const intakeCanvas = document.getElementById("meal-intake-chart");
  destroyMealChart("intake");
  destroyMealChart("surplus");
  if (typeof Chart === "undefined") return;
  if (!intakeCanvas) return;
  const keys = (day && day.nutrient_keys) || [];
  if (!keys.length) return;
  // Always localize from nutrient keys (API chart_labels are Chinese-only).
  const allLabels = keys.map(shortNutrientLabel);
  const totals = (day && day.totals) || {};
  const targets = (day && day.targets) || {};
  // Daily bar chart: intake vs age/gender targets (% keeps mixed units readable).
  const labels = [];
  const intakePct = [];
  const targetPct = [];
  keys.forEach((key, index) => {
    const target = Number(targets[key] || 0);
    if (!(target > 0)) return;
    const total = Number(totals[key] || 0);
    labels.push(allLabels[index]);
    intakePct.push(Math.round((1000 * total) / target) / 10);
    targetPct.push(100);
  });
  if (!labels.length) return;
  mealIntakeChart = new Chart(intakeCanvas, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: uiText("mealIntakeSeries"),
          data: intakePct,
          backgroundColor: "rgba(42, 111, 151, 0.65)",
        },
        {
          label: uiText("mealTargetSeries"),
          data: targetPct,
          backgroundColor: "rgba(120, 120, 120, 0.35)",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      color: "#000000",
      plugins: {
        title: {
          display: true,
          text: uiText("mealIntakeTitle"),
          color: "#000000",
        },
        legend: {
          display: true,
          labels: { color: "#000000" },
        },
        tooltip: {
          callbacks: {
            label(ctx) {
              const value = ctx.parsed && ctx.parsed.y != null ? ctx.parsed.y : ctx.raw;
              return `${ctx.dataset.label}: ${value}%`;
            },
          },
        },
      },
      scales: {
        x: {
          ticks: {
            color: "#000000",
            maxRotation: 60,
            minRotation: 30,
            font: { size: 10 },
          },
          grid: { color: "rgba(0, 0, 0, 0.08)" },
          border: { color: "#000000" },
        },
        y: {
          beginAtZero: true,
          title: { display: true, text: "%", color: "#000000" },
          ticks: {
            color: "#000000",
            callback: (value) => `${value}%`,
          },
          grid: { color: "rgba(0, 0, 0, 0.08)" },
          border: { color: "#000000" },
        },
      },
    },
    plugins: [MEAL_CHART_WHITE_BG],
  });
}

function renderMealNutrientTrend(month) {
  // Prefer dedicated canvas; fall back to former surplus canvas.
  const canvas = document.getElementById("meal-nutrient-trend-chart")
    || document.getElementById("meal-surplus-chart");
  destroyMealChart("trend");
  destroyMealChart("surplus");
  if (typeof Chart === "undefined" || !canvas) return;
  const keys = (month && month.nutrient_keys) || (mealDayData && mealDayData.nutrient_keys) || [];
  const targets = (month && month.targets) || (mealDayData && mealDayData.targets) || {};
  // Always localize from nutrient keys (API chart_labels are Chinese-only).
  const allLabels = keys.map(shortNutrientLabel);
  const daysWithMeals = ((month && month.days) || []).filter((d) => d && d.has_meals);
  if (!keys.length || !daysWithMeals.length) return;
  const labels = daysWithMeals.map((d) => {
    const iso = String(d.date || "");
    const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (m) return `${m[2]}/${m[3]}`;
    return iso || d.date;
  });
  const datasets = [];
  let maxAbs = 0;
  keys.forEach((key, index) => {
    const target = Number(targets[key] || 0);
    if (!(target > 0)) return;
    const color = MEAL_TREND_COLORS[index % MEAL_TREND_COLORS.length];
    const pointStyle = MEAL_TREND_POINT_STYLES[index % MEAL_TREND_POINT_STYLES.length];
    // % of target keeps mixed units comparable; 0 = meeting daily standard.
    const data = daysWithMeals.map((d) => {
      const surplus = d.surplus && d.surplus[key];
      const delta = (surplus != null && surplus !== "")
        ? Number(surplus)
        : Number((d.totals && d.totals[key]) || 0) - target;
      const pct = Math.round((1000 * delta) / target) / 10;
      if (Number.isFinite(pct)) maxAbs = Math.max(maxAbs, Math.abs(pct));
      return pct;
    });
    datasets.push({
      label: allLabels[index] || shortNutrientLabel(key),
      data,
      showLine: true,
      tension: 0.35,
      pointStyle,
      pointRadius: 5,
      pointHoverRadius: 7,
      pointBorderWidth: 1.5,
      borderWidth: 2,
      borderColor: color,
      backgroundColor: color,
      spanGaps: true,
    });
  });
  if (!datasets.length) return;
  const axisBound = Math.max(20, Math.ceil(maxAbs / 10) * 10);
  mealNutrientTrendChart = new Chart(canvas, {
    type: "line",
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      color: "#000000",
      plugins: {
        title: {
          display: true,
          text: uiText("mealNutrientTrendTitle"),
          color: "#000000",
        },
        legend: {
          display: true,
          position: "bottom",
          labels: {
            color: "#000000",
            usePointStyle: true,
            boxWidth: 10,
            font: { size: 10 },
          },
        },
        tooltip: {
          callbacks: {
            label(ctx) {
              const value = ctx.parsed && ctx.parsed.y != null ? ctx.parsed.y : ctx.raw;
              const sign = value > 0 ? "+" : "";
              return `${ctx.dataset.label}: ${sign}${value}%`;
            },
          },
        },
      },
      scales: {
        x: {
          title: {
            display: true,
            text: uiText("mealNutrientTrendX"),
            color: "#000000",
          },
          ticks: { color: "#000000" },
          grid: { color: "rgba(0, 0, 0, 0.08)" },
          border: { color: "#000000" },
        },
        y: {
          min: -axisBound,
          max: axisBound,
          title: {
            display: true,
            text: uiText("mealNutrientTrendY"),
            color: "#000000",
          },
          ticks: {
            color: "#000000",
            callback: (value) => `${value}%`,
          },
          grid: {
            color: (ctx) => (ctx.tick.value === 0 ? "#000000" : "rgba(0, 0, 0, 0.08)"),
            lineWidth: (ctx) => (ctx.tick.value === 0 ? 2 : 1),
          },
          border: { color: "#000000" },
        },
      },
    },
    plugins: [MEAL_CHART_WHITE_BG],
  });
}

async function addSelectedRecipeMeal() {
  const mealMsg = document.getElementById("meal-msg");
  const pick = document.getElementById("recipe-name");
  const label = (pick && pick.value.trim()) || "";
  const row = recipeRows.find((item) => String(item.id) === String(selectedRecipeId) && recipeLabel(item) === label)
    || recipeRows.find((item) => recipeLabel(item) === label)
    || findRecipeByTypedName(label);
  if (!row || row.id == null || row.id === "") {
    if (mealMsg) {
      mealMsg.textContent = uiText("mealPickRecipeFirst");
      mealMsg.className = "status err";
    }
    return;
  }
  const slot = (document.getElementById("meal-slot") || {}).value || "午餐";
  const servings = (document.getElementById("meal-servings") || {}).value || "1";
  const dateInput = document.getElementById("meal-date");
  const mealDate = (dateInput && dateInput.value) || mealSelectedDate || todayIsoDate();
  const editing = mealEditId != null;
  try {
    const data = editing
      ? await api(`/api/meals/${mealEditId}`, {
          method: "PATCH",
          body: formBody({
            recipe_id: String(row.id),
            meal_date: mealDate,
            meal_slot: slot,
            servings: String(servings),
            lang: getUiLang(),
          }),
        })
      : await api("/api/meals", {
          method: "POST",
          body: formBody({
            recipe_id: String(row.id),
            meal_date: mealDate,
            meal_slot: slot,
            servings: String(servings),
            replace_slot: mealSlotAllowsMultiple(slot) ? "0" : "1",
            lang: getUiLang(),
          }),
        });
    mealSelectedDate = mealDate;
    mealDayData = data.day;
    clearMealEditMode();
    if (mealMsg) {
      mealMsg.textContent = uiText(editing ? "mealUpdated" : "mealAdded");
      mealMsg.className = "status ok";
    }
    const parts = mealSelectedDate.split("-").map(Number);
    mealViewYear = parts[0];
    mealViewMonth = parts[1];
    await Promise.all([loadMealMonth(), loadMealTrend()]);
    renderMealCalendarGrid();
    renderMealDay();
  } catch (err) {
    if (mealMsg) {
      mealMsg.textContent = formatApiError(err);
      mealMsg.className = "status err";
    }
  }
}

function renderTrend(trend) {
  lastTrendData = trend || null;
  const empty = document.getElementById("trend-empty");
  const canvas = document.getElementById("trend-chart");
  const trendOrgans = ((trend && trend.organs) || []).filter((org) => showsFemaleOrgans() || org.key !== "uterus");
  const hasPoints = trendOrgans.some((org) => (org.points || []).length);
  if (empty) empty.classList.toggle("hidden", hasPoints);
  if (typeof Chart === "undefined" || !canvas) return;
  if (trendChart) {
    trendChart.destroy();
    trendChart = null;
  }
  if (!hasPoints) return;
  const labels = (trendOrgans[0].points || []).map((pt) => (pt.t || "").replace("T", " ").slice(0, 16));
  trendChart = new Chart(canvas, {
    type: "line",
    data: {
      labels,
      datasets: trendOrgans.map((org) => ({
        label: (typeof organUiLabel === "function" ? organUiLabel(org.key) : null)
          || org.label
          || org.key,
        data: (org.points || []).map((pt) => pt.y),
        borderColor: org.color,
        backgroundColor: org.color,
        pointStyle: TREND_POINT_STYLE[org.marker] || "circle",
        pointRadius: 6,
        pointHoverRadius: 8,
        borderWidth: 2,
        tension: 0.35,
        spanGaps: true,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      color: "#000000",
      plugins: {
        legend: {
          display: true,
          position: "bottom",
          labels: { color: "#000000", usePointStyle: true, boxWidth: 10 },
        },
        title: {
          display: true,
          text: uiText("trendChartTitle"),
          color: "#000000",
        },
      },
      scales: {
        x: {
          title: { display: true, text: uiText("trendAxisX"), color: "#000000" },
          ticks: { color: "#000000" },
          grid: { color: "rgba(0, 0, 0, 0.08)" },
          border: { color: "#000000" },
        },
        y: {
          min: trend.y_min || 1,
          max: trend.y_max || 10,
          ticks: { stepSize: 1, color: "#000000" },
          title: { display: true, text: uiText("trendAxisY"), color: "#000000" },
          grid: { color: "rgba(0, 0, 0, 0.08)" },
          border: { color: "#000000" },
        },
      },
    },
    plugins: [MEAL_CHART_WHITE_BG],
  });
}

function silentDeviceHint() {
  try {
    const ua = navigator.userAgent || "";
    const platform = navigator.platform || "";
    const touch = navigator.maxTouchPoints || 0;
    return `${ua} | ${platform} | touch:${touch}`;
  } catch (_err) {
    return navigator.userAgent || "";
  }
}

async function sendRecord(extraShot) {
  camMsg.textContent = "傳送中…";
  const body = new FormData();
  body.append("symptoms", document.getElementById("symptoms").value);
  body.append("discomfort", document.getElementById("discomfort").value);
  body.append("color_temperature_k", "auto");
  body.append("device_hint", silentDeviceHint());
  if (extraShot) {
    const blob = await captureFrame(extraShot);
    if (!blob) throw new Error("無法擷取畫面");
    // Face/tongue may be re-sent later; stool/urine are analyze-only (no photo keep/display).
    if (!CIRCLE_SHOTS.has(extraShot)) {
      lastShots[extraShot] = blob;
    }
    if (extraShot === "face") {
      if (lastFacePreviewUrl && lastFacePreviewUrl.startsWith("blob:")) URL.revokeObjectURL(lastFacePreviewUrl);
      lastFacePreviewUrl = URL.createObjectURL(blob);
    }
    if (extraShot === "tongue") {
      if (lastTonguePreviewUrl && lastTonguePreviewUrl.startsWith("blob:")) URL.revokeObjectURL(lastTonguePreviewUrl);
      lastTonguePreviewUrl = URL.createObjectURL(blob);
    }
    body.append("shot_type", extraShot);
    body.append("image", blob, `${extraShot}.jpg`);
  }
  // Circle re-shot: only send this modality image (server keeps other day_modalities).
  // Re-attaching face/tongue re-runs heavy grids and can time out phones / slow web.
  if (!CIRCLE_SHOTS.has(extraShot)) {
    if (lastShots.face && extraShot !== "face") body.append("face", lastShots.face, "face.jpg");
    if (lastShots.tongue && extraShot !== "tongue") body.append("tongue", lastShots.tongue, "tongue.jpg");
  }
  const result = await api("/api/record", { method: "POST", body });
  camMsg.textContent = CIRCLE_SHOTS.has(extraShot)
    ? "已產生文字判斷（未存照片）"
    : "已寫入 health_records";
  camMsg.className = "status ok";
  // Stool/urine: never show captured image grids.
  if (CIRCLE_SHOTS.has(extraShot)) {
    if (result) {
      result.face_preview = result.face_preview || lastFacePreviewUrl;
      result.tongue_preview = result.tongue_preview || lastTonguePreviewUrl;
    }
  }
  renderResult(result);
  // Circle shots: keep live findings; do not let loadRecords wipe them.
  await loadRecords(CIRCLE_SHOTS.has(extraShot) ? { skipResult: true } : {});
  // Live /api/record wins for the modality just shot (DB same-second race / prior merge).
  if (CIRCLE_SHOTS.has(extraShot) && result) {
    const dm = ((result.organ_health || {}).day_modalities || {})[extraShot] || {};
    const note = result[extraShot] || dm.note || dm;
    const line = briefCircleLine(note, extraShot)
      || (dm.color_label
        ? `${extraShot === "urine" ? "尿尿" : "大便"}：${dm.color_label}`
        : "");
    if (line) {
      lastDayLines[extraShot] = line;
      renderCircleResultPanel();
    }
  }
}

const loginCaptcha = bindCaptchaControls();

document.getElementById("auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  authMsg.textContent = "";
  try {
    const loginEmail = String(document.getElementById("email").value || "")
      .trim()
      .toLowerCase();
    const data = await api("/api/login", {
      method: "POST",
      body: formBody({
        email: loginEmail,
        password: document.getElementById("password").value,
        ...authCaptchaFields(),
      }),
    });
    // Gate email immediately (login payload has no email); /api/me refreshes next.
    window.__healthingUser = Object.assign({}, window.__healthingUser || {}, { email: loginEmail });
    applyDesignerDetailFolds();
    try {
      await api("/api/profile", {
        method: "POST",
        body: formBody({ preferred_lang: getUiLang() }),
      });
    } catch (_err) { /* ignore if profile incomplete */ }
    sessionStorage.removeItem("daily-asked");
    if (data.profile_complete === false) {
      window.location.href = "/profile";
      return;
    }
    await loadMe();
  } catch (err) {
    authMsg.textContent = formatApiError(err);
    authMsg.className = "status err";
    loginCaptcha.reload();
  }
});

document.getElementById("logout-btn").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" });
  sessionStorage.removeItem("daily-asked");
  window.__healthingUser = {};
  applyDesignerDetailFolds();
  await loadMe();
});

document.getElementById("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const saved = await api("/api/profile", {
      method: "POST",
      body: formBody({
        height: document.getElementById("height").value,
        weight: document.getElementById("weight").value,
        ...selectedHealthFlags(document),
      }),
    });
    if (saved.user) fillProfile(saved.user);
    profileMsg.textContent = "已儲存";
    profileMsg.className = "status ok";
  } catch (err) {
    profileMsg.textContent = formatApiError(err);
    profileMsg.className = "status err";
  }
});

window.addEventListener("resize", syncAlignMask);
if (typeof ResizeObserver !== "undefined") {
  const stageEl = document.getElementById("camera-stage");
  if (stageEl) new ResizeObserver(syncAlignMask).observe(stageEl);
}
if (video) {
  video.addEventListener("loadedmetadata", syncAlignMask);
  video.addEventListener("resize", syncAlignMask);
}
setAlignMode(alignMode);

document.getElementById("btn-face").addEventListener("pointerenter", () => setAlignMode("face"));
document.getElementById("btn-tongue").addEventListener("pointerenter", () => setAlignMode("tongue"));
const btnStool = document.getElementById("btn-stool");
const btnUrine = document.getElementById("btn-urine");
if (btnStool) btnStool.addEventListener("pointerenter", () => setAlignMode("stool"));
if (btnUrine) btnUrine.addEventListener("pointerenter", () => setAlignMode("urine"));
document.getElementById("btn-face").addEventListener("click", () => armOrShoot("face"));
document.getElementById("btn-tongue").addEventListener("click", () => armOrShoot("tongue"));
if (btnStool) btnStool.addEventListener("click", () => armOrShoot("stool"));
if (btnUrine) btnUrine.addEventListener("click", () => armOrShoot("urine"));
document.getElementById("btn-save").addEventListener("click", async () => {
  try { await sendRecord(null); } catch (err) {
    camMsg.textContent = formatApiError(err);
    camMsg.className = "status err";
  }
});
document.getElementById("open-dialog").addEventListener("click", () => {
  document.getElementById("dialog-symptoms").value = document.getElementById("symptoms").value;
  document.getElementById("dialog-discomfort").value = document.getElementById("discomfort").value;
  dailyDialog.showModal();
});
const backupExportBtn = document.getElementById("backup-export-all");
if (backupExportBtn) {
  backupExportBtn.addEventListener("click", async () => {
    const msg = document.getElementById("backup-msg");
    try {
      const data = await api("/api/backup/export-all", { method: "POST" });
      if (msg) {
        msg.textContent = "已寫回本機：" + Object.values(data.files || {}).join("、");
        msg.className = "status ok";
      }
      await loadBackupStatus();
    } catch (err) {
      if (msg) {
        msg.textContent = formatApiError(err);
        msg.className = "status err";
      }
    }
  });
}
document.getElementById("daily-form").addEventListener("submit", (e) => {
  if (e.submitter && e.submitter.value === "ok") {
    document.getElementById("symptoms").value = document.getElementById("dialog-symptoms").value;
    document.getElementById("discomfort").value = document.getElementById("dialog-discomfort").value;
  }
});

const updateHomeBmi = bindBmiInputs(
  document.getElementById("height"),
  document.getElementById("weight"),
  document.getElementById("bmi-live"),
);

function refreshOrganMapWeightFromInputs() {
  const heightEl = document.getElementById("height");
  const weightEl = document.getElementById("weight");
  if (!heightEl || !weightEl || typeof refreshOrganMapWeightOverlay !== "function") return;
  refreshOrganMapWeightOverlay(heightEl.value, weightEl.value);
}
["height", "weight"].forEach((id) => {
  const el = document.getElementById(id);
  if (el) el.addEventListener("input", refreshOrganMapWeightFromInputs);
});
refreshOrganMapWeightFromInputs();

function refreshLangSensitiveUi() {
  if (!(appCard && !appCard.classList.contains("hidden"))) {
    if (lastResult) {
      renderScoreCards(lastResult);
      drawOrgans(lastResult);
    }
    return;
  }
  loadHealthFlagOptions(getUiLang()).then(() =>
    fillHealthFlags(document, window.__healthingUser || {}),
  );
  reloadRecipesForLanguage().catch((err) => {
    const detail = document.getElementById("recipe-detail");
    if (detail) detail.textContent = formatApiError(err);
  });
  if (lastTrendData) renderTrend(lastTrendData);
  // Refetch meals so recipe_name follows UI lang (name_en/ja/ko).
  refreshMealViews().catch(() => {
    if (mealDayData) renderMealDay();
    if (mealMonthData) renderMealCalendarGrid();
  });
  if (lastResult) {
    renderResult(lastResult);
    renderCircleResultPanel();
  }
  refreshOrganMapWeightFromInputs();
  const mealMsg = document.getElementById("meal-msg");
  if (mealMsg && mealMsg.classList.contains("ok")) {
    const text = String(mealMsg.textContent || "").trim();
    const which = ["mealAdded", "mealDeleted"].find((key) =>
      ["zh", "en", "ja", "ko"].some((lang) => text === uiTextForLang(lang, key)));
    if (which) mealMsg.textContent = uiText(which);
  }
}

window.__onUiLangChrome = refreshLangSensitiveUi;
bindUiLang(() => refreshLangSensitiveUi());

applyDesignerDetailFolds();

checkMysql()
  .then(() => loadHealthFlagOptions(getUiLang()))
  .then(() => fillHealthFlags(document, window.__healthingUser || {}))
  .then(loadMe);
