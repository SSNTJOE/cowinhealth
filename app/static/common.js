function formatDetailItem(item) {
  if (item == null) return "";
  if (typeof item === "string") return item;
  if (typeof item !== "object") return String(item);
  const msg = typeof item.msg === "string" ? item.msg : "";
  const loc = Array.isArray(item.loc)
    ? item.loc.filter((part) => part !== "body" && part !== "query" && part !== "path").join(".")
    : "";
  if (msg && loc) return loc + "：" + msg;
  if (msg) return msg;
  if (loc) return loc;
  if (typeof item.detail === "string") return item.detail;
  return "";
}

function formatApiDetail(detail) {
  if (detail == null || detail === "") return "";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map(formatDetailItem).filter(Boolean).join("；");
  }
  if (typeof detail === "object") {
    if (typeof detail.msg === "string" && detail.msg) return detail.msg;
    if (typeof detail.detail === "string") return detail.detail;
    if (Array.isArray(detail.detail) || (detail.detail && typeof detail.detail === "object")) {
      return formatApiDetail(detail.detail);
    }
    return formatDetailItem(detail);
  }
  return String(detail);
}

function formatApiError(err) {
  const failed = (typeof uiText === "function") ? uiText("requestFailed") : "請求失敗";
  if (!err) return failed;
  if (typeof err === "string") return formatApiDetail(err) || err;
  if (err.detail) return formatApiDetail(err.detail) || failed;
  const message = formatApiDetail(err.message);
  return message || err.message || failed;
}

async function api(url, options = {}) {
  const headers = new Headers((options && options.headers) || {});
  if (typeof getUiLang === "function") {
    const lang = getUiLang();
    if (lang && !headers.has("X-App-Lang")) headers.set("X-App-Lang", lang);
    if (lang && !headers.has("Accept-Language")) headers.set("Accept-Language", lang);
  }
  const res = await fetch(url, { credentials: "include", ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(formatApiDetail(data.detail) || "請求失敗");
  }
  return data;
}

function formBody(obj) {
  const body = new FormData();
  Object.entries(obj).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") body.append(key, value);
  });
  return body;
}

async function loadCaptcha(imgEl, tokenEl, answerEl) {
  const data = await api("/api/captcha");
  if (tokenEl) tokenEl.value = data.captcha_token || "";
  if (answerEl) answerEl.value = "";
  if (imgEl) {
    const mime = data.mime || "image/png";
    imgEl.src = `data:${mime};base64,${data.image_base64 || ""}`;
  }
  return data;
}

function bindCaptchaControls(prefix = "") {
  const img = document.getElementById(prefix ? `${prefix}-captcha-img` : "captcha-img");
  const token = document.getElementById(prefix ? `${prefix}-captcha_token` : "captcha_token");
  const answer = document.getElementById(prefix ? `${prefix}-captcha_answer` : "captcha_answer");
  const refresh = document.getElementById(prefix ? `${prefix}-captcha-refresh` : "captcha-refresh");
  const reload = () => loadCaptcha(img, token, answer).catch(() => {});
  if (refresh) refresh.addEventListener("click", (e) => { e.preventDefault(); reload(); });
  reload();
  return { reload, img, token, answer };
}

function authCaptchaFields() {
  return {
    captcha_token: (document.getElementById("captcha_token") || {}).value || "",
    captcha_answer: (document.getElementById("captcha_answer") || {}).value || "",
    website_url: (document.getElementById("website_url") || {}).value || "",
  };
}

let CONDITION_OPTIONS = [
  "糖尿病",
  "中風",
  "痛風",
  "腎臟病",
  "肝病",
  "高血壓",
  "心臟病",
  "肺病",
  "胃病",
  "服用抗凝血劑",
];

/** Builtin display labels (zh value → en/ja/ko) when /api/flags is empty or stuck on zh. */
const CONDITION_I18N = {
  糖尿病: { en: "Diabetes", ja: "糖尿病", ko: "당뇨병" },
  中風: { en: "Stroke", ja: "脳卒中", ko: "뇌졸중" },
  痛風: { en: "Gout", ja: "痛風", ko: "통풍" },
  腎臟病: { en: "Kidney disease", ja: "腎臓病", ko: "신장병" },
  肝病: { en: "Liver disease", ja: "肝疾患", ko: "간질환" },
  高血壓: { en: "Hypertension", ja: "高血圧", ko: "고혈압" },
  心臟病: { en: "Heart disease", ja: "心臓病", ko: "심장병" },
  肺病: { en: "Lung disease", ja: "肺疾患", ko: "폐질환" },
  胃病: { en: "Stomach disease", ja: "胃疾患", ko: "위질환" },
  服用抗凝血劑: {
    en: "Taking anticoagulants",
    ja: "抗凝固薬を服用中",
    ko: "항응고제 복용",
  },
};

function localizeConditionLabel(zh, lang) {
  const code = normalizeUiLang(lang || getUiLang());
  const value = String(zh || "").trim();
  if (!value || code === "zh") return value;
  return (CONDITION_I18N[value] && CONDITION_I18N[value][code]) || value;
}

/** Builtin allergen labels (zh value → en/ja/ko) when /api/flags is empty or stuck on zh. */
const ALLERGEN_I18N = {
  蝦蟹: { en: "Shellfish (shrimp/crab)", ja: "エビ・カニ", ko: "새우·게" },
  魚: { en: "Fish", ja: "魚", ko: "생선" },
  芒果: { en: "Mango", ja: "マンゴー", ko: "망고" },
  花生: { en: "Peanut", ja: "落花生", ko: "땅콩" },
  堅果: { en: "Tree nuts", ja: "ナッツ類", ko: "견과류" },
  雞蛋: { en: "Egg", ja: "鶏卵", ko: "달걀" },
  牛奶: { en: "Milk", ja: "牛乳", ko: "우유" },
  乳糖: { en: "Lactose", ja: "乳糖", ko: "유당" },
  優格: { en: "Yogurt", ja: "ヨーグルト", ko: "요거트" },
  南瓜: { en: "Pumpkin", ja: "かぼちゃ", ko: "호박" },
  南瓜子: { en: "Pumpkin seeds", ja: "かぼちゃの種", ko: "호박씨" },
  味噌: { en: "Miso", ja: "味噌", ko: "미소" },
  夏威夷豆: { en: "Macadamia", ja: "マカダミア", ko: "마카다미아" },
  大麥: { en: "Barley", ja: "オオムギ", ko: "보리" },
  奶油: { en: "Butter", ja: "バター", ko: "버터" },
  小麥: { en: "Wheat", ja: "コムギ", ko: "밀" },
  麩質: { en: "Gluten", ja: "グルテン", ko: "글루텐" },
  山葵: { en: "Wasabi", ja: "ワサビ", ko: "와사비" },
  杏仁果: { en: "Almond", ja: "アーモンド", ko: "아몬드" },
  松子: { en: "Pine nut", ja: "松の実", ko: "잣" },
  栗子: { en: "Chestnut", ja: "栗", ko: "밤" },
  核桃: { en: "Walnut", ja: "クルミ", ko: "호두" },
  淡菜: { en: "Mussel", ja: "ムール貝", ko: "홍합" },
  燕麥: { en: "Oat", ja: "オート麦", ko: "귀리" },
  牡蠣: { en: "Oyster", ja: "カキ", ko: "굴" },
  白芝麻: { en: "White sesame", ja: "白ごま", ko: "흰깨" },
  皮蛋: { en: "Century egg", ja: "ピータン", ko: "피단" },
  芥末: { en: "Mustard", ja: "カラシ", ko: "겨자" },
  花生油: { en: "Peanut oil", ja: "ピーナッツ油", ko: "땅콩기름" },
  芹菜: { en: "Celery", ja: "セロリ", ko: "셀러리" },
  葡萄酒: { en: "Wine", ja: "ワイン", ko: "와인" },
  蕎麥: { en: "Buckwheat", ja: "ソバ", ko: "메밀" },
  蛋: { en: "Egg", ja: "卵", ko: "달걀" },
  蛋白: { en: "Egg white", ja: "卵白", ko: "달걀흰자" },
  蛋黃: { en: "Egg yolk", ja: "卵黄", ko: "달걀노른자" },
  蛤蜊: { en: "Clam", ja: "アサリ", ko: "바지락" },
  豆干: { en: "Dried tofu", ja: "豆腐干", ko: "포두부" },
  豆漿: { en: "Soy milk", ja: "豆乳", ko: "두유" },
  豆腐: { en: "Tofu", ja: "豆腐", ko: "두부" },
  起司: { en: "Cheese", ja: "チーズ", ko: "치즈" },
  醋: { en: "Vinegar", ja: "酢", ko: "식초" },
  醬油: { en: "Soy sauce", ja: "醤油", ko: "간장" },
  麻油: { en: "Sesame oil", ja: "ごま油", ko: "참기름" },
  黃豆: { en: "Soybean", ja: "大豆", ko: "대두" },
  黃豆芽: { en: "Soybean sprouts", ja: "大豆もやし", ko: "콩나물" },
  黃酒: { en: "Yellow rice wine", ja: "黄酒", ko: "황주" },
  黑豆: { en: "Black soybean", ja: "黒豆", ko: "검은콩" },
};

function localizeAllergyLabel(zh, lang) {
  const code = normalizeUiLang(lang || getUiLang());
  const value = String(zh || "").trim();
  if (!value || code === "zh") return value;
  return (ALLERGEN_I18N[value] && ALLERGEN_I18N[value][code]) || value;
}

/** Chart nutrient tick / legend labels (canonical zh key → en/ja/ko). Full + short forms. */
const NUTRIENT_I18N = {
  "每日熱量(大卡)": { en: "Calories", ja: "カロリー", ko: "열량" },
  "每日熱量": { en: "Calories", ja: "カロリー", ko: "열량" },
  "熱量(大卡)": { en: "Calories", ja: "カロリー", ko: "열량" },
  "熱量": { en: "Calories", ja: "カロリー", ko: "열량" },
  "膳食纖維(克)": { en: "Fiber", ja: "食物繊維", ko: "식이섬유" },
  "膳食纖維": { en: "Fiber", ja: "食物繊維", ko: "식이섬유" },
  "鈣(克)": { en: "Calcium", ja: "カルシウム", ko: "칼슘" },
  "鈣": { en: "Calcium", ja: "カルシウム", ko: "칼슘" },
  "鐵(克)": { en: "Iron", ja: "鉄", ko: "철" },
  "鐵": { en: "Iron", ja: "鉄", ko: "철" },
  "鋅(克)": { en: "Zinc", ja: "亜鉛", ko: "아연" },
  "鋅": { en: "Zinc", ja: "亜鉛", ko: "아연" },
  "碘(克)": { en: "Iodine", ja: "ヨウ素", ko: "요오드" },
  "碘": { en: "Iodine", ja: "ヨウ素", ko: "요오드" },
  "硒(克)": { en: "Selenium", ja: "セレン", ko: "셀레늄" },
  "硒": { en: "Selenium", ja: "セレン", ko: "셀레늄" },
  "維生素B(克)": { en: "Vitamin B", ja: "ビタミンB", ko: "비타민 B" },
  "維生素B": { en: "Vitamin B", ja: "ビタミンB", ko: "비타민 B" },
  "維生素C(克)": { en: "Vitamin C", ja: "ビタミンC", ko: "비타민 C" },
  "維生素C": { en: "Vitamin C", ja: "ビタミンC", ko: "비타민 C" },
  "維生素D(克)": { en: "Vitamin D", ja: "ビタミンD", ko: "비타민 D" },
  "維生素D": { en: "Vitamin D", ja: "ビタミンD", ko: "비타민 D" },
  "碳水化合物(克)": { en: "Carbs", ja: "炭水化物", ko: "탄수화물" },
  "碳水化合物": { en: "Carbs", ja: "炭水化物", ko: "탄수화물" },
  "蛋白質(克)": { en: "Protein", ja: "たんぱく質", ko: "단백질" },
  "蛋白質": { en: "Protein", ja: "たんぱく質", ko: "단백질" },
  "脂質(克)": { en: "Fat", ja: "脂質", ko: "지방" },
  "脂質": { en: "Fat", ja: "脂質", ko: "지방" },
  "水分(克)": { en: "Water", ja: "水分", ko: "수분" },
  "水分": { en: "Water", ja: "水分", ko: "수분" },
};

const MEAL_SLOT_I18N_KEYS = {
  "早餐": "mealBreakfast",
  "午餐": "mealLunch",
  "晚餐": "mealDinner",
  "點心": "mealSnack",
  "餐點": "mealCustom",
};

function shortNutrientKey(key) {
  return String(key || "").replace(/[（(][^）)]*[）)]/g, "").trim() || String(key || "");
}

function localizeNutrientLabel(key, lang) {
  const code = normalizeUiLang(lang || getUiLang());
  const raw = String(key || "").trim();
  if (!raw) return raw;
  if (code === "zh") return shortNutrientKey(raw);
  const hit = (NUTRIENT_I18N[raw] && NUTRIENT_I18N[raw][code])
    || (NUTRIENT_I18N[shortNutrientKey(raw)] && NUTRIENT_I18N[shortNutrientKey(raw)][code]);
  return hit || shortNutrientKey(raw);
}

/** Unit fragment from a nutrient key (大卡/克 → kcal/g) for the UI lang. */
function localizeNutrientUnit(key, lang) {
  const code = normalizeUiLang(lang || getUiLang());
  const raw = String(key || "");
  const unitMatch = raw.match(/[（(]([^）)]+)[）)]/);
  const unitRaw = unitMatch ? unitMatch[1].trim() : "";
  const short = shortNutrientKey(raw);
  if (unitRaw === "大卡" || /kcal/i.test(unitRaw) || short === "每日熱量" || short === "熱量") {
    return code === "zh" ? "大卡" : "kcal";
  }
  if (unitRaw === "克" || /^g$/i.test(unitRaw)) {
    return code === "zh" ? "克" : "g";
  }
  return "";
}

function formatNutrientAmount(raw) {
  const value = Number(raw);
  if (!Number.isFinite(value)) return "";
  if (Math.abs(value) >= 1) {
    return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(2)));
  }
  return String(Number(value.toFixed(6)));
}

/** One summary token: 「熱量(大卡) 842.3」 / "Calories (kcal) 842.3". */
function formatNutrientSummaryEntry(key, raw, lang) {
  const shown = formatNutrientAmount(raw);
  if (!shown || Number(raw) === 0) return "";
  const name = localizeNutrientLabel(key, lang);
  const unit = localizeNutrientUnit(key, lang);
  const code = normalizeUiLang(lang || getUiLang());
  if (!unit) return `${name} ${shown}`;
  if (code === "zh") return `${name}(${unit}) ${shown}`;
  return `${name} (${unit}) ${shown}`;
}

const NUTRIENT_SUMMARY_ORDER = [
  "每日熱量(大卡)", "熱量(大卡)",
  "膳食纖維(克)", "鈣(克)", "鐵(克)", "鋅(克)", "碘(克)", "硒(克)",
  "維生素B(克)", "維生素C(克)", "維生素D(克)",
  "碳水化合物(克)", "蛋白質(克)", "脂質(克)", "水分(克)",
];

/** Full nutrient summary line joined with 、 */
function formatNutrientSummaryLine(nutrients, lang) {
  if (!nutrients || typeof nutrients !== "object") return "";
  const parts = [];
  const seen = new Set();
  for (const key of NUTRIENT_SUMMARY_ORDER) {
    if (!Object.prototype.hasOwnProperty.call(nutrients, key)) continue;
    seen.add(key);
    const part = formatNutrientSummaryEntry(key, nutrients[key], lang);
    if (part) parts.push(part);
  }
  for (const [key, raw] of Object.entries(nutrients)) {
    if (seen.has(key)) continue;
    const part = formatNutrientSummaryEntry(key, raw, lang);
    if (part) parts.push(part);
  }
  return parts.join("、");
}

function localizeMealSlot(slot, lang) {
  const raw = String(slot || "").trim();
  const key = MEAL_SLOT_I18N_KEYS[raw];
  if (!key) return raw;
  return uiTextForLang(normalizeUiLang(lang || getUiLang()), key);
}

/** Chinese organ display → organ_* key when API/cards only have the glyph. */
const ORGAN_ZH_TO_KEY = {
  "心": "organ_heart",
  "肝": "organ_liver",
  "脾": "organ_spleen",
  "胃": "organ_stomach",
  "肺": "organ_lung",
  "腎": "organ_kidney",
  "胆": "organ_gallbladder",
  "膽": "organ_gallbladder",
  "大腸": "organ_large_intestine",
  "小腸": "organ_small_intestine",
  "膀胱": "organ_bladder",
  "子宮": "organ_uterus",
  "命門": "organ_mingmen",
  "腎（命門）": "organ_mingmen",
};

function organUiLabel(organKey, lang) {
  let key = String(organKey || "").trim();
  if (!key) return key;
  if (ORGAN_ZH_TO_KEY[key]) key = ORGAN_ZH_TO_KEY[key];
  const i18nKey = (key === "mingmen" || key === "kidney_mingmen")
    ? "organ_mingmen"
    : (key.indexOf("organ_") === 0 ? key : `organ_${key}`);
  return uiTextForLang(normalizeUiLang(lang || getUiLang()), i18nKey);
}

// Offline fallback values (zh). Live labels come from GET /api/flags?lang=.
let ALLERGY_OPTIONS = [
  "蝦蟹", "魚", "芒果", "花生", "堅果", "雞蛋", "牛奶", "乳糖",
  "優格", "南瓜", "味噌", "夏威夷豆", "大麥", "奶油", "小麥", "麩質",
  "山葵", "杏仁果", "松子", "栗子", "核桃", "淡菜", "燕麥", "牡蠣",
  "白芝麻", "皮蛋", "芥末", "花生油", "芹菜", "葡萄酒", "蕎麥",
  "蛋", "蛋白", "蛋黃", "蛤蜊", "豆干", "豆漿", "豆腐", "起司",
  "醋", "醬油", "麻油", "黃豆", "黃豆芽", "黃酒", "黑豆",
];

const CRUSTACEAN_ALLERGY_TOKENS = new Set([
  "蝦蟹",
  "蝦",
  "蝦米",
  "蝦仁",
  "龍蝦",
  "螃蟹",
  "蟹",
]);
const FISH_ALLERGY_TOKENS = new Set([
  "魚",
  "鯉魚",
  "鯽魚",
  "鱸魚",
  "草魚",
  "鰱魚",
  "青魚",
  "帶魚",
  "黃魚",
  "鯖魚",
  "鮪魚",
  "鮭魚",
  "鱈魚",
  "鯛魚",
  "秋刀魚",
  "沙丁魚",
  "鰻魚",
  "鱔魚",
  "虱目魚",
  "石斑魚",
  "比目魚",
  "鯊魚",
  "烏魚",
  "鰹魚",
  "吳郭魚",
  "鮑魚",
  "魷魚",
  "章魚",
]);

function canonicalizeAllergyLabel(label) {
  const text = String(label || "").trim();
  if (!text) return null;
  if (CRUSTACEAN_ALLERGY_TOKENS.has(text)) return "蝦蟹";
  if (FISH_ALLERGY_TOKENS.has(text) || text.includes("魚")) return "魚";
  return text;
}

function canonicalizeAllergySelection(selected) {
  const picked = [];
  const seen = new Set();
  for (const item of Array.isArray(selected) ? selected : []) {
    const canon = canonicalizeAllergyLabel(item);
    if (canon && !seen.has(canon)) {
      seen.add(canon);
      picked.push(canon);
    }
  }
  return picked;
}

function consolidateAllergyOptions(options) {
  return canonicalizeAllergySelection(options);
}

/** Normalize /api/flags options to {value, label} (value = canonical zh). */
function normalizeFlagOptions(raw) {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((item) => {
      if (item && typeof item === "object") {
        const value = String(item.value || item.name_zh || "").trim();
        const label = String(item.label || item.name || value).trim();
        if (!value) return null;
        return { value, label: label || value };
      }
      const text = String(item || "").trim();
      if (!text) return null;
      return { value: text, label: text };
    })
    .filter(Boolean);
}

let CONDITION_FLAG_OPTIONS = CONDITION_OPTIONS.map((v) => ({ value: v, label: v }));
let ALLERGY_FLAG_OPTIONS = ALLERGY_OPTIONS.map((v) => ({ value: v, label: v }));

async function loadHealthFlagOptions(lang) {
  const code = normalizeUiLang(lang || getUiLang());
  try {
    const data = await api("/api/flags?lang=" + encodeURIComponent(code));
    const conditions = normalizeFlagOptions(data.conditions);
    if (conditions.length) {
      CONDITION_FLAG_OPTIONS = conditions.map((item) => ({
        value: item.value,
        // If API still returns zh for a non-zh UI, fall back to builtins.
        label:
          code !== "zh" && item.label === item.value
            ? localizeConditionLabel(item.value, code)
            : item.label,
      }));
      CONDITION_OPTIONS = conditions.map((item) => item.value);
    } else if (code !== "zh") {
      CONDITION_FLAG_OPTIONS = CONDITION_OPTIONS.map((value) => ({
        value,
        label: localizeConditionLabel(value, code),
      }));
    }
    const allergies = normalizeFlagOptions(data.allergies || data.allergy_options);
    if (allergies.length) {
      const consolidatedValues = consolidateAllergyOptions(allergies.map((item) => item.value));
      const byValue = new Map(allergies.map((item) => [item.value, item.label]));
      ALLERGY_FLAG_OPTIONS = consolidatedValues.map((value) => {
        const raw = byValue.get(value) || value;
        return {
          value,
          // If API still returns zh for a non-zh UI, fall back to builtins.
          label:
            code !== "zh" && raw === value
              ? localizeAllergyLabel(value, code)
              : raw,
        };
      });
      ALLERGY_OPTIONS = consolidatedValues;
    } else if (code !== "zh") {
      ALLERGY_FLAG_OPTIONS = ALLERGY_OPTIONS.map((value) => ({
        value,
        label: localizeAllergyLabel(value, code),
      }));
    }
  } catch (_err) {
    if (code !== "zh") {
      CONDITION_FLAG_OPTIONS = CONDITION_OPTIONS.map((value) => ({
        value,
        label: localizeConditionLabel(value, code),
      }));
      ALLERGY_FLAG_OPTIONS = ALLERGY_OPTIONS.map((value) => ({
        value,
        label: localizeAllergyLabel(value, code),
      }));
    }
  }
  return { conditions: CONDITION_FLAG_OPTIONS, allergies: ALLERGY_FLAG_OPTIONS };
}

function renderCheckboxes(container, options, selected) {
  if (!container) return;
  const picked = new Set(Array.isArray(selected) ? selected : []);
  const items = normalizeFlagOptions(options);
  container.innerHTML = items
    .map((item) => {
      const checked = picked.has(item.value) ? " checked" : "";
      return (
        '<label class="check"><input type="checkbox" value="' +
        item.value +
        '"' +
        checked +
        "> " +
        item.label +
        "</label>"
      );
    })
    .join("");
}

function fillHealthFlags(root, user) {
  const scope = root || document;
  renderCheckboxes(
    scope.querySelector("#conditions-group"),
    CONDITION_FLAG_OPTIONS,
    user && user.conditions,
  );
  // Always render from localized ALLERGY_FLAG_OPTIONS (/api/flags?lang=).
  // user.allergy_options is a zh-value catalog from /api/me — not display labels.
  let allergyOpts = ALLERGY_FLAG_OPTIONS;
  if ((!allergyOpts || !allergyOpts.length) && user && Array.isArray(user.allergy_options)) {
    allergyOpts = consolidateAllergyOptions(user.allergy_options).map((value) => ({
      value,
      label: localizeAllergyLabel(value),
    }));
  }
  renderCheckboxes(
    scope.querySelector("#allergies-group"),
    allergyOpts,
    canonicalizeAllergySelection(user && user.allergies),
  );
}

function selectedHealthFlags(root) {
  const scope = root || document;
  const read = (selector) =>
    [...scope.querySelectorAll(selector + ' input[type="checkbox"]:checked')].map((el) => el.value);
  return {
    conditions_json: JSON.stringify(read("#conditions-group")),
    allergies_json: JSON.stringify(read("#allergies-group")),
  };
}

const HEALTHY_BMI_MIN = 18.5;
const HEALTHY_BMI_MAX = 24;
const HEALTHY_BMI_MAX_DISPLAY = 23.9;

function parsePositiveNumber(value) {
  const n = typeof value === "number" ? value : parseFloat(String(value).trim());
  return Number.isFinite(n) && n > 0 ? n : null;
}

function computeBmi(heightCm, weightKg) {
  const height = parsePositiveNumber(heightCm);
  const weight = parsePositiveNumber(weightKg);
  if (height == null || weight == null) return null;
  const meters = height / 100;
  if (meters <= 0) return null;
  return weight / (meters * meters);
}

const BMI_CATEGORY_I18N = {
  zh: {
    under: "過輕",
    healthy: "健康體重",
    over: "過重",
    mild: "輕度肥胖",
    moderate: "中度肥胖",
    severe: "重度肥胖",
  },
  en: {
    under: "Underweight",
    healthy: "Healthy weight",
    over: "Overweight",
    mild: "Mild obesity",
    moderate: "Moderate obesity",
    severe: "Severe obesity",
  },
  ja: {
    under: "低体重",
    healthy: "健康体重",
    over: "過体重",
    mild: "軽度肥満",
    moderate: "中等度肥満",
    severe: "高度肥満",
  },
  ko: {
    under: "저체중",
    healthy: "건강 체중",
    over: "과체중",
    mild: "경도 비만",
    moderate: "중등도 비만",
    severe: "고도 비만",
  },
};

const BMI_REF_I18N = {
  zh: { ref: "參考：", suggested: "建議體重", join: "，", open: "（", close: "）" },
  en: { ref: "Ref: ", suggested: "suggested weight", join: ", ", open: " (", close: ")" },
  ja: { ref: "参考：", suggested: "推奨体重", join: "、", open: "（", close: "）" },
  ko: { ref: "참고: ", suggested: "권장 체중", join: ", ", open: "（", close: "）" },
};

function bmiCategoryKey(bmi) {
  if (bmi == null || !Number.isFinite(bmi)) return "";
  if (bmi < 18.5) return "under";
  if (bmi < 24) return "healthy";
  if (bmi < 27) return "over";
  if (bmi < 30) return "mild";
  if (bmi < 35) return "moderate";
  return "severe";
}

function bmiCategoryTw(bmi) {
  const key = bmiCategoryKey(bmi);
  return key ? BMI_CATEGORY_I18N.zh[key] : "";
}

function bmiCategoryLabel(bmi, lang) {
  const key = bmiCategoryKey(bmi);
  if (!key) return "";
  const code =
    typeof normalizeUiLang === "function" ? normalizeUiLang(lang) : String(lang || "zh");
  const pack = BMI_CATEGORY_I18N[code] || BMI_CATEGORY_I18N.zh;
  return pack[key] || BMI_CATEGORY_I18N.zh[key] || "";
}

function healthyWeightRangeKg(heightCm) {
  const height = parsePositiveNumber(heightCm);
  if (height == null) return null;
  const h2 = (height * height) / 10000;
  const minKg = Math.round(HEALTHY_BMI_MIN * h2 * 10) / 10;
  const exclusiveKg = HEALTHY_BMI_MAX * h2;
  const maxKg = Math.round((Math.floor(exclusiveKg * 10 + 1e-8) / 10 - 0.1) * 10) / 10;
  if (!(minKg > 0) || !(maxKg >= minKg)) return null;
  return { min: minKg, max: maxKg };
}

function formatHealthyBmiReference(heightCm, lang) {
  const range = healthyWeightRangeKg(heightCm);
  if (!range) return "";
  const code =
    typeof normalizeUiLang === "function"
      ? normalizeUiLang(lang || (typeof getUiLang === "function" ? getUiLang() : "zh"))
      : String(lang || "zh");
  const labels = BMI_REF_I18N[code] || BMI_REF_I18N.zh;
  return (
    labels.ref +
    "BMI " +
    HEALTHY_BMI_MIN.toFixed(1) +
    "–" +
    HEALTHY_BMI_MAX_DISPLAY.toFixed(1) +
    labels.join +
    labels.suggested +
    " " +
    range.min.toFixed(1) +
    "–" +
    range.max.toFixed(1) +
    " kg"
  );
}

function formatBmiDisplay(heightCm, weightKg, lang) {
  const height = parsePositiveNumber(heightCm);
  if (height == null) return "";
  const code =
    typeof normalizeUiLang === "function"
      ? normalizeUiLang(lang || (typeof getUiLang === "function" ? getUiLang() : "zh"))
      : String(lang || "zh");
  const labels = BMI_REF_I18N[code] || BMI_REF_I18N.zh;
  const ref = formatHealthyBmiReference(height, code);
  const bmi = computeBmi(height, weightKg);
  if (bmi == null) return "";
  const category = bmiCategoryLabel(bmi, code);
  const line = "BMI " + bmi.toFixed(1) + labels.open + category + labels.close;
  return ref ? line + "　" + ref : line;
}

/** Top-left organ-map lines: current weight + healthy-range target weight. */
function formatOrganMapWeightOverlay(heightCm, weightKg, lang) {
  const code =
    typeof normalizeUiLang === "function"
      ? normalizeUiLang(lang || (typeof getUiLang === "function" ? getUiLang() : "zh"))
      : String(lang || "zh");
  const weightLabel =
    typeof uiTextForLang === "function"
      ? uiTextForLang(code, "organMapWeight")
      : "體重";
  const targetLabel =
    typeof uiTextForLang === "function"
      ? uiTextForLang(code, "organMapTargetWeight")
      : "目標體重";
  const weight = parsePositiveNumber(weightKg);
  const weightText = weight != null ? weight.toFixed(1) + " kg" : "—";
  const range = healthyWeightRangeKg(heightCm);
  const targetText = range
    ? range.min.toFixed(1) + "–" + range.max.toFixed(1) + " kg"
    : "—";
  return weightLabel + " " + weightText + "\n" + targetLabel + " " + targetText;
}

function refreshOrganMapWeightOverlay(heightCm, weightKg, lang) {
  const el = document.getElementById("body-weight-overlay");
  if (!el) return;
  el.textContent = formatOrganMapWeightOverlay(heightCm, weightKg, lang);
}

function bodyKindFromGender(gender) {
  const value = String(gender || "").trim().toLowerCase();
  if (
    value === "female" ||
    value === "f" ||
    value === "girl" ||
    value === "woman" ||
    value === "女" ||
    value === "女生"
  ) {
    return "girl";
  }
  return "boy";
}

function bodyImageSrcFromGender(gender) {
  return bodyKindFromGender(gender) === "girl" ? "/media/girl-body.png" : "/media/boy-body.png";
}

const UI_LANG_KEY = "healthing_lang";
const UI_LANG_SUGGEST_ACK_KEY = "healthing_lang_suggest_ack";
const UI_LANG_LABELS = { zh: "中文", en: "English", ja: "日本語", ko: "한국어" };
const UI_I18N = {
  zh: {
    langLabel: "語言",
    homeSub: "用 E-mail 和密碼登入後，畫面只顯示匿名 ID。可寫今日身體狀況、拍照看面色／唇色／舌象，並顯示臟腑虛實寒熱圖。",
    dietLink: "網路食療搜尋連結",
    dietLinkArticles: "食譜文章搜尋",
    dietLinkVideos: "食譜影片搜尋",
    dietSafeRecipes: "已依特殊疾病與過敏原篩選的食譜建議",
    dietSafeRecipesEmpty: "沒有通過特殊疾病與過敏原硬性篩選的本地食譜。",
    affiliateCarouselLabel: "健康導購推薦",
    fitnessAffiliateCarouselLabel: "健身／運動用品推薦",
    mealNearbyAffiliateLabel: "附近健康餐廳推薦",
    mealRecipeDestAffiliateLabel: "相關料理體驗／景點推薦",
    affiliateDisclosure: "聯盟行銷揭露聲明：本站部分文章與頁面包含聯盟行銷（Affiliate）導購連結。當您透過這些連結前往合作電商或品牌完成購買時，本站可能會獲得少許推薦佣金，但完全不會增加您的購買價格。我們僅推薦經過評估、符合健康與飲食理念的優質商品與服務，感謝您支持本站持續營運。",
    acupointLink: "穴道按摩搜尋連結",
    acupointLinkImages: "穴道按摩圖片搜尋",
    acupointLinkVideos: "穴道按摩影片搜尋",
    recipeHeading: "今日食譜（教學示範）",
    recipeNote: "",
    recipeBodyAdvice: "依身體狀況建議",
    country: "國家",
    recipe: "食譜",
    pickCountry: "可選：輸入國家開頭",
    pickCountryFirst: "可不選國家，直接輸入食譜",
    pickRecipe: "選國家後開方格選單；未選國家可直接輸入名稱",
    searchEmpty: "沒有符合的項目",
    searchMore: "還有 {n} 筆，請再輸入以縮小範圍",
    emptyRecipes: "沒有符合過敏條件的食譜。",
    emptyRecipesBody: "沒有符合今日檢測與過敏條件的食譜。",
    recipeSearching: "搜尋中",
    recipeEnsuring: "搜尋建檔中（以中文進行）",
    recipeCreateHint: "清單中沒有此食譜，請點「建立此食譜」",
    recipeCreateAction: "建立此食譜",
    recipeListLoading: "讀取食譜資料庫",
    recipeGridTitle: "{country}的食譜",
    recipeGridTitleGeneric: "該國食譜",
    recipeCatLabel: "分類",
    recipeCatAuto: "自動（預設食品）",
    recipeCatStaple: "食品",
    recipeCatDessert: "點心",
    recipeCatDrink: "飲料",
    recipeGridFilter: "篩選食譜",
    recipeGridClose: "關閉",
    recipeGridEmpty: "沒有符合的食譜",
    recipeGridMissingHint: "沒有想要的食譜？在下方輸入名稱後建立。",
    recipeGridCreateName: "新食譜名稱",
    recipePickCountryToCreate: "請先選國家，再建立此食譜",
    recipeEnsurePartial: "部分欄位未能從網路可靠取得，已留白，請人工核對。教學示範，非醫療建議。",
    recipeEnsureFailed: "無法建立此食譜，請稍後再試。",
    recipeLangUnsupported: "目前僅支援中文／英文／日文／韓文食譜名稱；請改用這四種語文再搜尋或建檔。",
    recipeCountryCorrected: "已依食譜庫找到此菜，並改回正確國家。",
    fieldRecipe: "食譜",
    fieldMethod: "煮法",
    fieldBenefit: "對五臟六腑的幫助",
    fieldBan: "較不適合的情況",
    fieldNutrient: "元素",
    fieldAllergens: "過敏原",
    mealSlot: "餐次",
    mealServings: "份量",
    mealAdd: "加入今日飲食",
    mealSaveEdit: "儲存變更",
    mealCancelEdit: "取消編輯",
    mealEdit: "編輯",
    mealUpdated: "已更新飲食紀錄。",
    mealCalendarHeading: "飲食日曆與營養對照",
    mealCalendarNote: "依基本資料年齡／性別對照衛福部建議量（daily_nutrient.xlsx）。選定上方食譜後可加入當日飲食；長條圖以達成率（%）比較當日累計攝取與建議量；趨勢圖為各日各營養素的攝取−建議量（正＝超量、負＝不足）。教學示範，非營養處方。",
    mealDate: "日期",
    mealPickRecipeFirst: "請先選定上方食譜再加入。",
    mealAdded: "已加入飲食紀錄。",
    mealDeleted: "已刪除。",
    mealEmptyDay: "這天尚未記錄飲食。",
    mealChartEmpty: "尚無當日飲食紀錄可畫圖。",
    mealChartMissingLib: "圖表函式庫未載入，請重新整理頁面。",
    mealIntakeTitle: "當日攝取 vs 建議量（達成率 %）",
    mealSurplusTitle: "當日差額（攝取−建議量）",
    mealSurplusAxis: "攝取−建議量",
    mealSurplusSeries: "差額",
    mealNutrientTrendTitle: "營養差額趨勢（中線＝建議量）",
    mealNutrientTrendX: "日期",
    mealNutrientTrendY: "相對建議量（%，0＝達標）",
    mealRemove: "刪除",
    mealMethodLink: "做法搜尋",
    mealMethodLinkFail: "無法開啟做法搜尋",
    mealKcalPct: "熱量達成 {n}%",
    mealCountLabel: "{n} 餐",
    mealTargetMeta: "對照：{band}｜{gender}",
    mealIntakeSeries: "攝取 %",
    mealTargetSeries: "建議量 100%",
    mealStepsHeading: "今日步數建議（教學示範）",
    mealStepsKcal: "當日飲食累計熱量：{intake} kcal（建議量 {target} kcal，差額 {surplus}）→ 建議步行約 {recommended} 步以大致抵銷攝取熱量。",
    mealStepsKcalEmpty: "尚無當日飲食熱量；加入餐次後會依公式計算建議步數。",
    mealStepsSummary: "實際 {actual} ／ 建議 {recommended} 步（差距 {gap}）",
    mealStepsNoActual: "建議 {recommended} 步（尚未同步手機步數；請用 Android App 同步，或下方手動輸入）",
    mealStepsBurned: "步行／運動消耗約 {burned} kcal（來源：{source}）；與攝取差 {delta} kcal。",
    mealStepsBurnedNone: "尚無手機活動資料；Android App 可讀取步數並同步到網站。",
    mealStepsFormula: "公式：recommended_steps = clamp(round(meal_kcal ÷ {k} kcal/步), {min}, {max})。約 0.04 kcal/步（≈25 步/kcal）。教學示範，非醫療／健身處方。",
    mealStepsManualLabel: "實際步數（可手動）",
    mealStepsSave: "儲存步數",
    mealStepsSaved: "已儲存實際步數（網站與 App 同步）。",
    mealStepsNeedLogin: "請先登入後再儲存步數。",
    mealStepsSourceHc: "Health Connect",
    mealStepsSourceSensor: "手機感測器",
    mealStepsSourceManual: "手動",
    mealKcalRulerNeed: "每日建議 {target} kcal",
    mealKcalBarIntake: "攝取 {n} kcal",
    mealKcalBarBurn: "消耗 {n} kcal",
    mealKcalNetOver: "淨攝取 {net} kcal，已超過每日建議 {target} kcal（超出 {over}）。",
    mealKcalNetUnder: "淨攝取 {net} kcal，低於每日建議 {target} kcal（尚餘 {under}）。",
    mealKcalNetEqual: "淨攝取 {net} kcal，約等於每日建議 {target} kcal。",
    mealKcalNetNoTarget: "淨攝取 {net} kcal（尚無年齡／性別建議熱量）。",
    mealKcalNetEmpty: "尚無當日飲食與運動熱量可對照。",
    mealStepsRemainingNeed: "還需約 {n} 步才達建議。",
    mealStepsRemainingDone: "已達建議步數（多出 {n} 步）。",
    mealStepsRemainingExact: "已剛好達建議步數。",
    mealStepsRemainingUnknown: "建議 {recommended} 步（尚未同步實際步數）。",
  },
  en: {
    langLabel: "Language",
    homeSub: "After email login the page shows only an anonymous ID. Record today’s symptoms, photograph face/lips/tongue, and view organ pattern maps.",
    dietLink: "Diet search link",
    dietLinkArticles: "Recipe article search",
    dietLinkVideos: "Recipe video search",
    dietSafeRecipes: "Recipes hard-filtered for your conditions and allergies",
    dietSafeRecipesEmpty: "No local recipes passed the disease and allergen hard filter.",
    affiliateCarouselLabel: "Healthy picks",
    fitnessAffiliateCarouselLabel: "Fitness & gym gear",
    mealNearbyAffiliateLabel: "Nearby healthy restaurants",
    mealRecipeDestAffiliateLabel: "Related cooking trips & destinations",
    affiliateDisclosure: "Affiliate Disclosure: This website contains affiliate links. If you click through and make a purchase, we may earn a small commission at no additional cost to you. We only recommend products and services that align with our health and nutrition standards. Thank you for supporting our site!",
    acupointLink: "Acupoint massage search",
    acupointLinkImages: "Acupoint massage image search",
    acupointLinkVideos: "Acupoint massage video search",
    recipeHeading: "Today’s recipes (teaching demo)",
    recipeNote: "",
    recipeBodyAdvice: "依身體狀況建議",
    country: "Country",
    recipe: "Recipe",
    pickCountry: "Optional: type a country prefix",
    pickCountryFirst: "Country optional — type a recipe name",
    pickRecipe: "Pick a country for the recipe grid, or type a dish name",
    searchEmpty: "No matches",
    searchMore: "{n} more. Keep typing to narrow the list.",
    emptyRecipes: "No recipes pass the allergy filter.",
    emptyRecipesBody: "No recipes pass today’s reading and allergy filters.",
    recipeSearching: "Searching",
    recipeEnsuring: "Searching in Chinese and creating data",
    recipeCreateHint: "Not in this country’s list — tap “Create this recipe”",
    recipeCreateAction: "Create this recipe",
    recipeListLoading: "Reading recipe database…",
    recipeGridTitle: "Recipes for {country}",
    recipeGridTitleGeneric: "Country recipes",
    recipeCatLabel: "Category",
    recipeCatAuto: "Auto (default food)",
    recipeCatStaple: "Food",
    recipeCatDessert: "Snacks",
    recipeCatDrink: "Drinks",
    recipeGridFilter: "Filter recipes",
    recipeGridClose: "Close",
    recipeGridEmpty: "No matching recipes",
    recipeGridMissingHint: "Missing a dish? Type a name below and create it.",
    recipeGridCreateName: "New recipe name",
    recipePickCountryToCreate: "Pick a country first, then create this recipe",
    recipeEnsurePartial: "Some fields could not be filled reliably from the web and were left blank. Teaching demo, not medical advice.",
    recipeEnsureFailed: "Could not create this recipe. Try again later.",
    recipeLangUnsupported: "Only Chinese, English, Japanese, and Korean recipe names are supported for now.",
    recipeCountryCorrected: "Found this dish in the catalog and corrected the country.",
    fieldRecipe: "Recipe",
    fieldMethod: "Method",
    fieldBenefit: "Helpful for organs",
    fieldBan: "Better to go easy when",
    fieldNutrient: "Nutrients",
    fieldAllergens: "Allergens",
    mealSlot: "Meal",
    mealServings: "Servings",
    mealAdd: "Add to today’s meals",
    mealSaveEdit: "Save changes",
    mealCancelEdit: "Cancel edit",
    mealEdit: "Edit",
    mealUpdated: "Meal updated.",
    mealCalendarHeading: "Meal calendar & nutrients",
    mealCalendarNote: "Compares daily intake with age/gender targets from daily_nutrient.xlsx. Add breakfast/lunch/dinner/snack/extra meals to accumulate on the bar chart; the trend chart plots intake − target per nutrient per day. Teaching demo only.",
    mealDate: "Date",
    mealPickRecipeFirst: "Select a recipe above first.",
    mealAdded: "Meal added.",
    mealDeleted: "Removed.",
    mealEmptyDay: "No meals logged for this day.",
    mealChartEmpty: "No meals yet to chart for this day.",
    mealChartMissingLib: "Chart library failed to load. Refresh the page.",
    mealIntakeTitle: "Daily intake vs target (% of target)",
    mealSurplusTitle: "Daily surplus (intake − target)",
    mealSurplusAxis: "intake − target",
    mealSurplusSeries: "Surplus",
    mealNutrientTrendTitle: "Nutrient surplus trend (center = daily target)",
    mealNutrientTrendX: "Day",
    mealNutrientTrendY: "% vs target (0 = on target)",
    mealRemove: "Remove",
    mealMethodLink: "How-to search",
    mealMethodLinkFail: "Could not open how-to search",
    mealKcalPct: "Calories {n}% of target",
    mealCountLabel: "{n} meals",
    mealTargetMeta: "Targets: {band} · {gender}",
    mealIntakeSeries: "Intake %",
    mealTargetSeries: "Target 100%",
    mealStepsHeading: "Today’s step suggestion (teaching demo)",
    mealStepsKcal: "Today’s meal calories: {intake} kcal (target {target} kcal, Δ {surplus}) → about {recommended} walking steps to roughly offset that intake.",
    mealStepsKcalEmpty: "No meal calories yet; add meals to compute a step suggestion.",
    mealStepsSummary: "Actual {actual} / recommended {recommended} steps (gap {gap})",
    mealStepsNoActual: "Recommended {recommended} steps (no phone steps yet — sync via the Android app, or enter below)",
    mealStepsBurned: "Walking/exercise burn ≈ {burned} kcal (source: {source}); vs intake Δ {delta} kcal.",
    mealStepsBurnedNone: "No phone activity yet; the Android app can read steps and sync them here.",
    mealStepsFormula: "Formula: recommended_steps = clamp(round(meal_kcal ÷ {k} kcal/step), {min}, {max}). ≈ 0.04 kcal/step (~25 steps/kcal). Teaching demo, not medical/fitness advice.",
    mealStepsManualLabel: "Actual steps (manual OK)",
    mealStepsSave: "Save steps",
    mealStepsSaved: "Actual steps saved (synced with website & App).",
    mealStepsNeedLogin: "Sign in to save steps.",
    mealStepsSourceHc: "Health Connect",
    mealStepsSourceSensor: "Phone sensor",
    mealStepsSourceManual: "Manual",
    mealKcalRulerNeed: "Daily need {target} kcal",
    mealKcalBarIntake: "Intake {n} kcal",
    mealKcalBarBurn: "Burn {n} kcal",
    mealKcalNetOver: "Net intake {net} kcal exceeds daily need {target} kcal (over by {over}).",
    mealKcalNetUnder: "Net intake {net} kcal is under daily need {target} kcal ({under} left).",
    mealKcalNetEqual: "Net intake {net} kcal matches daily need {target} kcal.",
    mealKcalNetNoTarget: "Net intake {net} kcal (no age/gender calorie target yet).",
    mealKcalNetEmpty: "No meal or exercise calories to compare yet.",
    mealStepsRemainingNeed: "About {n} more steps to reach the suggestion.",
    mealStepsRemainingDone: "Step suggestion met ({n} extra).",
    mealStepsRemainingExact: "Step suggestion met exactly.",
    mealStepsRemainingUnknown: "Suggested {recommended} steps (actual steps not synced yet).",
  },
  ja: {
    langLabel: "言語",
    homeSub: "メールでログイン後、画面には匿名 ID のみ表示されます。今日の体調・顔／唇／舌の写真から臓腑の虚実寒熱を示します。",
    dietLink: "食事療法の検索リンク",
    dietLinkArticles: "レシピ記事検索",
    dietLinkVideos: "レシピ動画検索",
    dietSafeRecipes: "疾患・アレルゲンで厳密除外したレシピ候補",
    dietSafeRecipesEmpty: "疾患・アレルゲンの厳密除外を通るローカルレシピがありません。",
    affiliateCarouselLabel: "ヘルシー導購",
    fitnessAffiliateCarouselLabel: "フィットネス／ジム用品",
    mealNearbyAffiliateLabel: "近くのヘルシーレストラン",
    mealRecipeDestAffiliateLabel: "関連の料理体験・スポット",
    affiliateDisclosure: "アフィリエイト開示事項：当サイトの一部の記事やページには、アフィリエイトリンク（広告）が含まれています。リンクを経由して商品やサービスをご購入いただいた場合、当サイトに紹介料が支払われることがありますが、お客様の購入価格が上がることは一切ありません。",
    acupointLink: "経穴マッサージ検索",
    acupointLinkImages: "経穴マッサージ画像検索",
    acupointLinkVideos: "経穴マッサージ動画検索",
    recipeHeading: "本日のレシピ（教材デモ）",
    recipeNote: "",
    recipeBodyAdvice: "依身體狀況建議",
    country: "国",
    recipe: "レシピ",
    pickCountry: "国名の先頭を入力",
    pickCountryFirst: "レシピが残っている国を先に選んでください",
    pickRecipe: "国を選ぶと格子一覧。未選択なら料理名を入力",
    searchEmpty: "一致する項目がありません",
    searchMore: "ほか {n} 件。続けて入力すると絞り込めます。",
    emptyRecipes: "アレルギー条件に合うレシピがありません。",
    emptyRecipesBody: "今日の検出とアレルギー条件に合うレシピがありません。",
    recipeSearching: "検索中",
    recipeEnsuring: "中国語で検索してデータを作成中",
    recipeCreateHint: "一覧にない料理です。「このレシピを作成」を押してください",
    recipeCreateAction: "このレシピを作成",
    recipeListLoading: "レシピデータベース読み取り中",
    recipeGridTitle: "{country}のレシピ",
    recipeGridTitleGeneric: "この国のレシピ",
    recipeCatLabel: "分類",
    recipeCatAuto: "自動（既定：食事）",
    recipeCatStaple: "食事",
    recipeCatDessert: "おやつ",
    recipeCatDrink: "飲み物",
    recipeGridFilter: "レシピを絞り込み",
    recipeGridClose: "閉じる",
    recipeGridEmpty: "一致するレシピがありません",
    recipeGridMissingHint: "ない料理は下に名前を入れて作成できます。",
    recipeGridCreateName: "新しいレシピ名",
    recipePickCountryToCreate: "先に国を選んでからレシピを作成してください",
    recipeEnsurePartial: "一部の欄はネットから確実に取れず空欄のままです。教材デモであり医療助言ではありません。",
    recipeEnsureFailed: "このレシピを作成できませんでした。後でもう一度お試しください。",
    recipeLangUnsupported: "現在は中・英・日・韓のレシピ名のみ対応しています。",
    recipeCountryCorrected: "カタログで見つけたため、国を正しいものに直しました。",
    fieldRecipe: "レシピ",
    fieldMethod: "作り方",
    fieldBenefit: "五臓六腑への助け",
    fieldBan: "控えめがよい場合",
    fieldNutrient: "栄養素",
    fieldAllergens: "アレルゲン",
    mealSlot: "食事",
    mealServings: "分量",
    mealAdd: "今日の食事に追加",
    mealSaveEdit: "変更を保存",
    mealCancelEdit: "編集を取消",
    mealEdit: "編集",
    mealUpdated: "食事を更新しました。",
    mealCalendarHeading: "食事カレンダーと栄養",
    mealCalendarNote: "年齢・性別の目安（daily_nutrient.xlsx）と比較します。上のレシピを選んで当日に追加。棒グラフは達成率（%）、差額グラフは目安に対する不足（負）／超過（正）。教材デモです。",
    mealDate: "日付",
    mealPickRecipeFirst: "先に上のレシピを選んでください。",
    mealAdded: "食事を追加しました。",
    mealDeleted: "削除しました。",
    mealEmptyDay: "この日の食事記録はありません。",
    mealChartEmpty: "この日のグラフ用データがありません。",
    mealIntakeTitle: "摂取 vs 目安（達成率 %）",
    mealSurplusTitle: "差額 %（正＝超過、負＝不足）",
    mealRemove: "削除",
    mealMethodLink: "作り方検索",
    mealMethodLinkFail: "作り方検索を開けません",
    mealKcalPct: "熱量達成 {n}%",
    mealCountLabel: "{n} 食",
    mealTargetMeta: "対照：{band}｜{gender}",
    mealIntakeSeries: "摂取 %",
    mealTargetSeries: "目安 100%",
    mealSurplusSeries: "差額",
    mealChartMissingLib: "チャートライブラリを読み込めません。再読み込みしてください。",
    mealSurplusAxis: "摂取−目安",
    mealNutrientTrendTitle: "栄養差額トレンド（中央線＝目安）",
    mealNutrientTrendX: "日",
    mealNutrientTrendY: "目安比（%、0＝達成）",
    mealStepsHeading: "本日の歩数目安（教材デモ）",
    mealStepsKcal: "当日の食事カロリー合計：{intake} kcal（目安 {target} kcal、差 {surplus}）→ およそ {recommended} 歩で摂取熱量を歩行で相殺する目安。",
    mealStepsKcalEmpty: "当日の食事カロリーがありません。食事を追加すると歩数目安が出ます。",
    mealStepsSummary: "実際 {actual} ／ 目安 {recommended} 歩（差 {gap}）",
    mealStepsNoActual: "目安 {recommended} 歩（スマホ歩数未同期。Android App で同期、または下で手入力）",
    mealStepsBurned: "歩行／運動の消費 ≈ {burned} kcal（出典：{source}）；摂取との差 {delta} kcal。",
    mealStepsBurnedNone: "スマホ活動データなし。Android App で歩数を読み取り同期できます。",
    mealStepsFormula: "式：recommended_steps = clamp(round(meal_kcal ÷ {k} kcal/歩), {min}, {max})。約 0.04 kcal/歩（≈25 歩/kcal）。教材デモであり医療／運動処方ではありません。",
    mealStepsManualLabel: "実際の歩数（手入力可）",
    mealStepsSave: "歩数を保存",
    mealStepsSaved: "実際の歩数を保存しました（サイトと App で同期）。",
    mealStepsNeedLogin: "歩数を保存するにはログインしてください。",
    mealStepsSourceHc: "Health Connect",
    mealStepsSourceSensor: "端末センサー",
    mealStepsSourceManual: "手入力",
    mealKcalRulerNeed: "1日の目安 {target} kcal",
    mealKcalBarIntake: "摂取 {n} kcal",
    mealKcalBarBurn: "消費 {n} kcal",
    mealKcalNetOver: "純摂取 {net} kcal が1日の目安 {target} kcal を超えています（超過 {over}）。",
    mealKcalNetUnder: "純摂取 {net} kcal は1日の目安 {target} kcal 未満です（残り {under}）。",
    mealKcalNetEqual: "純摂取 {net} kcal は1日の目安 {target} kcal とほぼ同じです。",
    mealKcalNetNoTarget: "純摂取 {net} kcal（年齢・性別の目安熱量なし）。",
    mealKcalNetEmpty: "当日の食事・運動カロリーがまだありません。",
    mealStepsRemainingNeed: "目安まであと約 {n} 歩。",
    mealStepsRemainingDone: "目安歩数に到達（+{n} 歩）。",
    mealStepsRemainingExact: "目安歩数にちょうど到達。",
    mealStepsRemainingUnknown: "目安 {recommended} 歩（実際の歩数は未同期）。",
  },
  ko: {
    langLabel: "언어",
    homeSub: "이메일 로그인 후 화면에는 익명 ID만 표시됩니다. 오늘 증상과 얼굴/입술/혀 사진으로 장부의 허실한열을 보여 줍니다.",
    dietLink: "식이요법 검색 링크",
    dietLinkArticles: "레시피 글 검색",
    dietLinkVideos: "레시피 영상 검색",
    dietSafeRecipes: "질환·알레르겐으로 엄격 제외한 레시피 후보",
    dietSafeRecipesEmpty: "질환·알레르겐 엄격 제외를 통과한 로컬 레시피가 없습니다.",
    affiliateCarouselLabel: "건강 추천 쇼핑",
    fitnessAffiliateCarouselLabel: "피트니스／운동 용품",
    mealNearbyAffiliateLabel: "근처 건강 레스토랑",
    mealRecipeDestAffiliateLabel: "관련 요리 체험／여행지",
    affiliateDisclosure: "제휴 마케팅 고지 사항 (Affiliate Disclosure)：본 웹사이트의 일부 게시글 및 페이지에는 제휴 마케팅 링크가 포함되어 있습니다. 해당 링크를 통해 제휴 쇼핑몰이나 브랜드에서 상품을 구매하실 경우, 사이트 운영자에게 소정의 수수료가 지급될 수 있으나 구매자에게 추가 비용은 전혀 발생하지 않습니다. 당사는 건강 및 식단 기준에 부합하는 엄선된 제품과 서비스만을 추천합니다.",
    acupointLink: "혈자리 마사지 검색",
    acupointLinkImages: "혈자리 마사지 이미지 검색",
    acupointLinkVideos: "혈자리 마사지 영상 검색",
    recipeHeading: "오늘의 레시피（교육 시연）",
    recipeNote: "",
    recipeBodyAdvice: "依身體狀況建議",
    country: "국가",
    recipe: "레시피",
    pickCountry: "국가 앞글자 입력",
    pickCountryFirst: "레시피가 남은 국가를 먼저 고르세요",
    pickRecipe: "국가 선택 후 격자 목록, 미선택 시 요리명 입력",
    searchEmpty: "일치하는 항목 없음",
    searchMore: "{n}개 더 있습니다. 계속 입력하면 좁혀집니다.",
    emptyRecipes: "알레르기 조건에 맞는 레시피가 없습니다.",
    emptyRecipesBody: "오늘 검사와 알레르기 조건에 맞는 레시피가 없습니다.",
    recipeSearching: "검색 중",
    recipeEnsuring: "중국어로 검색하며 데이터 작성 중",
    recipeCreateHint: "목록에 없습니다. 「이 레시피 만들기」를 누르세요",
    recipeCreateAction: "이 레시피 만들기",
    recipeListLoading: "레시피 데이터베이스 읽는 중",
    recipeGridTitle: "{country} 레시피",
    recipeGridTitleGeneric: "이 국가 레시피",
    recipeCatLabel: "분류",
    recipeCatAuto: "자동(기본 식품)",
    recipeCatStaple: "식품",
    recipeCatDessert: "간식",
    recipeCatDrink: "음료",
    recipeGridFilter: "레시피 필터",
    recipeGridClose: "닫기",
    recipeGridEmpty: "일치하는 레시피 없음",
    recipeGridMissingHint: "원하는 요리가 없으면 아래에 이름을 넣고 만드세요.",
    recipeGridCreateName: "새 레시피 이름",
    recipePickCountryToCreate: "먼저 국가를 선택한 뒤 레시피를 만드세요",
    recipeEnsurePartial: "일부 항목은 웹에서 확실히 채우지 못해 비워 두었습니다. 교육용 시연이며 의료 조언이 아닙니다.",
    recipeEnsureFailed: "이 레시피를 만들 수 없습니다. 나중에 다시 시도하세요.",
    recipeLangUnsupported: "지금은 중·영·일·한 레시피 이름만 지원합니다.",
    recipeCountryCorrected: "목록에서 이 요리를 찾아 국가를 올바른 값으로 고쳤습니다.",
    fieldRecipe: "레시피",
    fieldMethod: "조리법",
    fieldBenefit: "오장육부에 도움이 되는 점",
    fieldBan: "조심하는 편이 좋은 경우",
    fieldNutrient: "영양소",
    fieldAllergens: "알레르기 유발 물질",
    mealSlot: "끼니",
    mealServings: "분량",
    mealAdd: "오늘 식단에 추가",
    mealSaveEdit: "변경 저장",
    mealCancelEdit: "편집 취소",
    mealEdit: "편집",
    mealUpdated: "식단을 수정했습니다.",
    mealCalendarHeading: "식단 달력과 영양 대조",
    mealCalendarNote: "나이/성별 권장량(daily_nutrient.xlsx)과 비교합니다. 위 레시피를 고른 뒤 당일에 추가하세요. 막대는 달성률(%), 차액 그래프는 권장 대비 부족(음)/초과(양). 교육용 시연입니다.",
    mealDate: "날짜",
    mealPickRecipeFirst: "먼저 위 레시피를 선택하세요.",
    mealAdded: "식단에 추가했습니다.",
    mealDeleted: "삭제했습니다.",
    mealEmptyDay: "이 날의 식단 기록이 없습니다.",
    mealChartEmpty: "이 날의 차트 데이터가 없습니다.",
    mealIntakeTitle: "섭취 vs 권장(달성률 %)",
    mealSurplusTitle: "차액 %(양=초과, 음=부족)",
    mealRemove: "삭제",
    mealMethodLink: "만드는법 검색",
    mealMethodLinkFail: "만드는법 검색을 열 수 없습니다",
    mealKcalPct: "열량 달성 {n}%",
    mealCountLabel: "{n}끼",
    mealTargetMeta: "대조: {band}｜{gender}",
    mealIntakeSeries: "섭취 %",
    mealTargetSeries: "권장 100%",
    mealSurplusSeries: "차액",
    mealChartMissingLib: "차트 라이브러리를 불러오지 못했습니다. 새로고침하세요.",
    mealSurplusAxis: "섭취−권장",
    mealNutrientTrendTitle: "영양 차액 추세(중앙선=권장)",
    mealNutrientTrendX: "일",
    mealNutrientTrendY: "권장 대비 %(0=달성)",
    mealStepsHeading: "오늘 걸음 수 권장(교육 시연)",
    mealStepsKcal: "당일 식사 누적 열량: {intake} kcal (권장 {target} kcal, 차 {surplus}) → 대략 {recommended}걸음으로 섭취 열량을 걷기로 상쇄하는 참고치.",
    mealStepsKcalEmpty: "당일 식사 열량이 없습니다. 끼니를 추가하면 권장 걸음이 계산됩니다.",
    mealStepsSummary: "실제 {actual} / 권장 {recommended} 걸음 (차이 {gap})",
    mealStepsNoActual: "권장 {recommended} 걸음 (폰 걸음 미동기화 — Android 앱으로 동기화하거나 아래 수동 입력)",
    mealStepsBurned: "걷기/운동 소모 ≈ {burned} kcal (출처: {source}); 섭취 대비 Δ {delta} kcal.",
    mealStepsBurnedNone: "폰 활동 데이터 없음. Android 앱이 걸음을 읽어 웹에 동기화할 수 있습니다.",
    mealStepsFormula: "공식: recommended_steps = clamp(round(meal_kcal ÷ {k} kcal/걸음), {min}, {max}). 약 0.04 kcal/걸음(≈25걸음/kcal). 교육 시연이며 의료/운동 처방이 아닙니다.",
    mealStepsManualLabel: "실제 걸음(수동 가능)",
    mealStepsSave: "걸음 저장",
    mealStepsSaved: "실제 걸음을 저장했습니다(웹·앱 동기화).",
    mealStepsNeedLogin: "걸음을 저장하려면 먼저 로그인하세요.",
    mealStepsSourceHc: "Health Connect",
    mealStepsSourceSensor: "폰 센서",
    mealStepsSourceManual: "수동",
    mealKcalRulerNeed: "하루 권장 {target} kcal",
    mealKcalBarIntake: "섭취 {n} kcal",
    mealKcalBarBurn: "소모 {n} kcal",
    mealKcalNetOver: "순섭취 {net} kcal이 하루 권장 {target} kcal을 초과했습니다(초과 {over}).",
    mealKcalNetUnder: "순섭취 {net} kcal이 하루 권장 {target} kcal보다 적습니다(남은 {under}).",
    mealKcalNetEqual: "순섭취 {net} kcal이 하루 권장 {target} kcal과 거의 같습니다.",
    mealKcalNetNoTarget: "순섭취 {net} kcal(나이/성별 권장 열량 없음).",
    mealKcalNetEmpty: "당일 식사·운동 열량이 아직 없습니다.",
    mealStepsRemainingNeed: "권장까지 약 {n}걸음 더 필요합니다.",
    mealStepsRemainingDone: "권장 걸음에 도달(+{n}걸음).",
    mealStepsRemainingExact: "권장 걸음에 정확히 도달했습니다.",
    mealStepsRemainingUnknown: "권장 {recommended}걸음(실제 걸음 미동기화).",
  },
};

const UI_I18N_EXTRA = {
  "zh": {
    "loginTitle": "E-mail 登入",
    "email": "E-mail",
    "password": "密碼",
    "captcha": "圖片驗證碼（非郵件）",
    "captchaRefresh": "換一張圖",
    "captchaPlaceholder": "請輸入上方圖片字元（不會寄到信箱）",
    "captchaAlt": "圖片驗證碼",
    "loginBtn": "登入",
    "goRegister": "前往註冊",
    "mysqlChecking": "正在檢查 MySQL…",
    "mysqlOk": "MySQL 連線成功",
    "mysqlBad": "MySQL 回應異常",
    "mysqlOffline": "MySQL 尚未連上：",
    "requestFailed": "請求失敗",
    "registerPageTitle": "建立帳號",
    "registerSub": "先用 E-mail 和密碼註冊並產生匿名 ID。密碼只會加密儲存；暱稱、出生年與性別下一頁再填。",
    "registerFormTitle": "註冊資訊",
    "emailAccount": "E-mail 帳號",
    "passwordMinHint": "至少 6 個字元",
    "registerSubmit": "註冊並產生匿名 ID",
    "haveAccount": "已有帳號？登入",
    "registerNeedFields": "請填寫 E-mail 和至少 6 字密碼",
    "registerOkPrefix": "已建立匿名 ID：",
    "profilePageTitle": "基本資料",
    "profileSub": "補齊暱稱、出生年與性別後即可進入相機與今日狀況。E-mail 只在這一頁顯示。",
    "accountHeading": "帳號",
    "anonIdLabel": "匿名 ID：",
    "nickname": "暱稱",
    "birthYear": "出生年",
    "gender": "性別",
    "genderPick": "請選擇",
    "genderFemale": "女",
    "genderMale": "男",
    "genderOther": "其他",
    "height": "身高 (cm)",
    "weight": "體重 (kg)",
    "conditionsHeading": "特殊疾病（可複選）",
    "conditionsNote": "教學示範用，用來篩選食療與穴道搜尋方向，不是診斷或用藥建議。",
    "allergiesHeading": "過敏（可複選）",
    "allergiesNote": "選項來自 Recipe.xls 過敏原欄，另保留常見分類。勾選後不會推薦含這些食材的食譜。",
    "saveProfileEnter": "儲存並進入主畫面",
    "backBtn": "返回",
    "saved": "已儲存",
    "changePasswordHeading": "變更密碼",
    "changePasswordNote": "需輸入目前密碼，並兩次輸入新密碼；確認後寫入 MySQL，之後請用新密碼登入。",
    "currentPassword": "目前密碼",
    "newPassword": "新密碼",
    "newPasswordConfirm": "再輸入一次新密碼",
    "changePasswordBtn": "確認變更密碼",
    "changePasswordConfirm": "確定要變更密碼並寫入 MySQL？之後請用新密碼登入。",
    "changePasswordOk": "密碼已更新，之後請用新密碼登入。",
    "changePasswordMismatch": "兩次輸入的新密碼不一致",
    "changePasswordNeedCurrent": "請輸入目前密碼",
    "changePasswordSame": "新密碼不可與目前密碼相同",
    "currentAccount": "目前帳號",
    "anonNote": "網站與 App 畫面只顯示這個 ID，不會顯示 E-mail。",
    "editProfile": "編輯基本資料",
    "logout": "登出",
    "heightWeight": "身高體重",
    "saveBody": "儲存身體資料",
    "todayStatus": "今日身體狀況",
    "howFeel": "今天感覺如何？",
    "howFeelPh": "例如：容易疲倦、口乾、怕冷…",
    "discomfort": "不舒服的地方",
    "discomfortPh": "例如：腰酸、胃脹、喉嚨痛…",
    "openDialog": "再開今日狀況對話框",
    "cameraHeading": "相機擷取",
    "alignHintFace": "對準臉：髮際以下～下巴，兩耳以內",
    "alignHintTongue": "對準舌：上緣對齊上排牙齒，舌體填滿黃框",
    "alignHintStool": "對準大便：置於黃圓內（教學示範，非診斷）",
    "alignHintUrine": "對準尿尿：置於黃圓內（教學示範，非診斷）",
    "cameraOpenReady": "相機已開啟。請對準黃框後再拍照",
    "alignReadyFace": "臉部黃框已就緒，對準黃線後再按一次",
    "alignReadyTongue": "舌頭預覽已就緒，對準黃框後再按一次",
    "alignReadyStool": "已開啟相機拍大便，對準後再按一次",
    "alignReadyUrine": "已開啟相機拍尿尿，對準後再按一次",
    "alignReadyGeneric": "相機已開啟，對準後再按一次",
    "btnFace": "拍臉 / 眼 / 唇",
    "btnTongue": "拍舌頭",
    "btnStool": "大便",
    "btnUrine": "尿尿",
    "cameraPrivacyNote": "註: 拍照只用於色澤判定, 照片不會存於資料庫, 只針對色澤的數值和判定結果做使用者個人的紀錄, 不會有任何影像紀錄.",
    "btnSaveToday": "儲存今日紀錄（含狀況文字）",
    "faceGridHeading": "臉部分區（4×3，教學示範）",
    "detailSummary": "詳細資料",
    "complexionHistory": "臉色歷史",
    "tongueGridHeading": "舌部分區（上中下左右＋舌苔，教學示範）",
    "tongueDetailSummary": "細部說明",
    "organMapHeading": "臟腑圖（虛／實／熱／寒）",
    "organMapNote": "依基本資料的性別顯示男生或女生身體圖。只有判定出證型的臟腑才會放上貼圖；沒有症狀則不擺。",
    "organMapWeight": "體重",
    "organMapTargetWeight": "目標體重",
    "legendStrongHot": "實證熱證",
    "legendStrongCold": "實證寒證",
    "legendWeakHot": "虛證熱證",
    "legendWeakCold": "虛證寒證",
    "legendMoisture": "濕氣較重",
    "organScoreDetail": "細項說明",
    "organTrendHeading": "臟腑分數趨勢",
    "organTrendNote": "橫軸為檢測時間、縱軸為 1–10 分（近正常 10；8–10 健康）。每條線一種臟腑顏色，節點形狀也不同。教學參考，非診斷。",
    "trendEmpty": "尚無足夠紀錄可畫趨勢。",
    "trendChartTitle": "分數趨勢",
    "trendAxisX": "時間",
    "trendAxisY": "分數",
    "organ_heart": "心",
    "organ_liver": "肝",
    "organ_spleen": "脾",
    "organ_stomach": "胃",
    "organ_lung": "肺",
    "organ_kidney": "腎",
    "organ_gallbladder": "膽",
    "organ_large_intestine": "大腸",
    "organ_small_intestine": "小腸",
    "organ_bladder": "膀胱",
    "organ_uterus": "子宮",
    "organ_mingmen": "腎（命門）",
    "backupSummary": "共用資料庫備存（Excel）",
    "backupNote": "食譜、食材、每日營養建議與檢測差異以 MySQL 即時同步給網站與 App。需要備存時可下載目前內容，或寫回本機 Excel。",
    "backupLoading": "登入後載入筆數…",
    "backupExport": "寫回本機 Excel 備存",
    "recordsSummary": "歷史紀錄",
    "dialogTitle": "今日身體狀況",
    "dialogNote": "登入後可先寫下今天的感覺；不確定也可以留空，稍後再補。",
    "dialogOk": "記下來",
    "dialogSkip": "稍後再說",
    "mealBreakfast": "早餐",
    "mealLunch": "午餐",
    "mealDinner": "晚餐",
    "mealSnack": "點心",
    "mealCustom": "餐點",
    "teachingDemo": "教學示範，非診斷。",
    "dayCumulativeDisclaimer": "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。",
    "fallbackZhNote": "（部分內容僅有中文，教學示範）",
    "localeSuggest": "偵測到瀏覽器／裝置語言為 {lang}，要切換嗎？（不會強制）",
    "localeSuggestSwitch": "切換為 {lang}",
    "localeSuggestKeep": "維持目前語言",
    "bodyStillZh": "此食譜內文仍為中文；標題已依介面語言顯示。"
  },
  "en": {
    "loginTitle": "Email login",
    "email": "Email",
    "password": "Password",
    "captcha": "Image captcha (not email)",
    "captchaRefresh": "New image",
    "captchaPlaceholder": "Type characters from the image (not emailed)",
    "captchaAlt": "Image captcha",
    "loginBtn": "Log in",
    "goRegister": "Create account",
    "mysqlChecking": "Checking MySQL…",
    "mysqlOk": "MySQL connected",
    "mysqlBad": "MySQL response unexpected",
    "mysqlOffline": "MySQL not connected: ",
    "requestFailed": "Request failed",
    "registerPageTitle": "Create account",
    "registerSub": "Register with email and password to get an anonymous ID. Password is stored hashed; nickname, birth year and gender are on the next page.",
    "registerFormTitle": "Registration",
    "emailAccount": "Email",
    "passwordMinHint": "At least 6 characters",
    "registerSubmit": "Register and create anonymous ID",
    "haveAccount": "Already have an account? Log in",
    "registerNeedFields": "Enter email and a password of at least 6 characters",
    "registerOkPrefix": "Anonymous ID created: ",
    "profilePageTitle": "Profile",
    "profileSub": "Add nickname, birth year and gender to use the camera and daily check-in. Email is shown only on this page.",
    "accountHeading": "Account",
    "anonIdLabel": "Anonymous ID: ",
    "nickname": "Nickname",
    "birthYear": "Birth year",
    "gender": "Gender",
    "genderPick": "Please select",
    "genderFemale": "Female",
    "genderMale": "Male",
    "genderOther": "Other",
    "height": "Height (cm)",
    "weight": "Weight (kg)",
    "conditionsHeading": "Conditions (multi-select)",
    "conditionsNote": "Teaching demo only — steers diet and acupoint search, not diagnosis or medication advice.",
    "allergiesHeading": "Allergies (multi-select)",
    "allergiesNote": "Options from Recipe.xls allergens plus common groups. Checked items are excluded from recipe suggestions.",
    "saveProfileEnter": "Save and open home",
    "backBtn": "Back",
    "saved": "Saved",
    "changePasswordHeading": "Change password",
    "changePasswordNote": "Enter your current password and the new password twice. After confirm it is saved to MySQL; sign in with the new password afterward.",
    "currentPassword": "Current password",
    "newPassword": "New password",
    "newPasswordConfirm": "Confirm new password",
    "changePasswordBtn": "Confirm password change",
    "changePasswordConfirm": "Change password and save to MySQL? Sign in with the new password afterward.",
    "changePasswordOk": "Password updated. Sign in with the new password next time.",
    "changePasswordMismatch": "New password entries do not match",
    "changePasswordNeedCurrent": "Enter your current password",
    "changePasswordSame": "New password must differ from the current password",
    "currentAccount": "Current account",
    "anonNote": "Website and app show only this ID, never the email.",
    "editProfile": "Edit profile",
    "logout": "Log out",
    "heightWeight": "Height & weight",
    "saveBody": "Save body data",
    "todayStatus": "Today’s status",
    "howFeel": "How do you feel today?",
    "howFeelPh": "e.g. tired, dry mouth, feeling cold…",
    "discomfort": "Where it hurts",
    "discomfortPh": "e.g. lower back, bloating, sore throat…",
    "openDialog": "Open today’s status dialog again",
    "cameraHeading": "Camera capture",
    "alignHintFace": "Align face: hairline to chin, within both ears",
    "alignHintTongue": "Align tongue: top edge with upper teeth; fill the yellow frame",
    "alignHintStool": "Align stool: keep inside the yellow circle (teaching demo, not diagnosis)",
    "alignHintUrine": "Align urine: keep inside the yellow circle (teaching demo, not diagnosis)",
    "cameraOpenReady": "Camera on. Align to the yellow frame, then take the photo",
    "alignReadyFace": "Face frame ready — align to the yellow lines, then press again",
    "alignReadyTongue": "Tongue preview ready — align to the yellow frame, then press again",
    "alignReadyStool": "Camera on for stool — align, then press again",
    "alignReadyUrine": "Camera on for urine — align, then press again",
    "alignReadyGeneric": "Camera on — align, then press again",
    "btnFace": "Face / eyes / lips",
    "btnTongue": "Tongue",
    "btnStool": "Stool",
    "btnUrine": "Urine",
    "cameraPrivacyNote": "Note: Photos are used only for color judgment. Photos are not stored in the database. Only color values and judgment results are saved as your personal record. No images are recorded.",
    "btnSaveToday": "Save today’s record (with status text)",
    "faceGridHeading": "Face grid (4×3, teaching demo)",
    "detailSummary": "Details",
    "complexionHistory": "Complexion history",
    "tongueGridHeading": "Tongue zones (teaching demo)",
    "tongueDetailSummary": "Detailed notes",
    "organMapHeading": "Organ map (xu/shi/heat/cold)",
    "organMapNote": "Body map follows profile gender. Stickers only for organs with a pattern.",
    "organMapWeight": "Weight",
    "organMapTargetWeight": "Target weight",
    "legendStrongHot": "Excess heat",
    "legendStrongCold": "Excess cold",
    "legendWeakHot": "Deficiency heat",
    "legendWeakCold": "Deficiency cold",
    "legendMoisture": "Dampness",
    "organScoreDetail": "Score details",
    "organTrendHeading": "Organ score trend",
    "organTrendNote": "X = check time, Y = 1–10 (near baseline 10; 8–10 healthy). Teaching reference, not a diagnosis.",
    "trendEmpty": "Not enough records for a trend yet.",
    "trendChartTitle": "Score trend",
    "trendAxisX": "Time",
    "trendAxisY": "Score",
    "organ_heart": "Heart",
    "organ_liver": "Liver",
    "organ_spleen": "Spleen",
    "organ_stomach": "Stomach",
    "organ_lung": "Lung",
    "organ_kidney": "Kidney",
    "organ_gallbladder": "Gallbladder",
    "organ_large_intestine": "Large intestine",
    "organ_small_intestine": "Small intestine",
    "organ_bladder": "Bladder",
    "organ_uterus": "Uterus",
    "organ_mingmen": "Kidney (Mingmen)",
    "backupSummary": "Shared DB backup (Excel)",
    "backupNote": "Recipes, foods, daily nutrient targets and deviation tables sync via MySQL. Download or write back local Excel when needed.",
    "backupLoading": "Loading counts after login…",
    "backupExport": "Write back local Excel backup",
    "recordsSummary": "History",
    "dialogTitle": "Today’s status",
    "dialogNote": "After login you can note how you feel; leave blank and fill later if unsure.",
    "dialogOk": "Save note",
    "dialogSkip": "Later",
    "mealBreakfast": "Breakfast",
    "mealLunch": "Lunch",
    "mealDinner": "Dinner",
    "mealSnack": "Snack",
    "mealCustom": "Meal",
    "teachingDemo": "Teaching demo, not a diagnosis.",
    "dayCumulativeDisclaimer": "Below is today’s cumulative session (retakes on the same day update only that item). Teaching demo, not a diagnosis.",
    "fallbackZhNote": "(Some content is Chinese-only; teaching demo)",
    "recipeBodyAdvice": "Suggest by body reading",
    "localeSuggest": "Browser/device language looks like {lang}. Switch? (optional)",
    "localeSuggestSwitch": "Switch to {lang}",
    "localeSuggestKeep": "Keep current language",
    "bodyStillZh": "Recipe body is still Chinese; the title follows your UI language."
  },
  "ja": {
    "loginTitle": "メールでログイン",
    "email": "メール",
    "password": "パスワード",
    "captcha": "画像認証（メールではない）",
    "captchaRefresh": "画像を更新",
    "captchaPlaceholder": "画像の文字を入力（メール送信ではありません）",
    "captchaAlt": "画像認証",
    "loginBtn": "ログイン",
    "goRegister": "新規登録へ",
    "mysqlChecking": "MySQL を確認中…",
    "mysqlOk": "MySQL 接続成功",
    "mysqlBad": "MySQL 応答異常",
    "mysqlOffline": "MySQL 未接続：",
    "requestFailed": "リクエスト失敗",
    "registerPageTitle": "アカウント作成",
    "registerSub": "メールとパスワードで登録し匿名 ID を作成します。パスワードはハッシュ保存。ニックネーム・生年・性別は次のページです。",
    "registerFormTitle": "登録情報",
    "emailAccount": "メールアカウント",
    "passwordMinHint": "6文字以上",
    "registerSubmit": "登録して匿名 ID を作成",
    "haveAccount": "アカウントあり？ログイン",
    "registerNeedFields": "メールと6文字以上のパスワードを入力してください",
    "registerOkPrefix": "匿名 ID を作成しました：",
    "profilePageTitle": "基本情報",
    "profileSub": "ニックネーム・生年・性別を入力するとカメラと今日の状態が使えます。メールはこのページのみ表示。",
    "accountHeading": "アカウント",
    "anonIdLabel": "匿名 ID：",
    "nickname": "ニックネーム",
    "birthYear": "生年",
    "gender": "性別",
    "genderPick": "選択してください",
    "genderFemale": "女",
    "genderMale": "男",
    "genderOther": "その他",
    "height": "身長 (cm)",
    "weight": "体重 (kg)",
    "conditionsHeading": "持病（複数可）",
    "conditionsNote": "教材デモ用。食事療法と経穴検索の方向づけで、診断や薬の助言ではありません。",
    "allergiesHeading": "アレルギー（複数可）",
    "allergiesNote": "Recipe.xls のアレルゲン欄と一般分類。選択した食材を含むレシピは勧めません。",
    "saveProfileEnter": "保存してホームへ",
    "backBtn": "戻る",
    "saved": "保存しました",
    "changePasswordHeading": "パスワード変更",
    "changePasswordNote": "現在のパスワードと、新しいパスワードを2回入力します。確認後 MySQL に保存し、以降は新パスワードでログインしてください。",
    "currentPassword": "現在のパスワード",
    "newPassword": "新しいパスワード",
    "newPasswordConfirm": "新しいパスワード（確認）",
    "changePasswordBtn": "パスワード変更を確定",
    "changePasswordConfirm": "パスワードを変更して MySQL に保存しますか？以降は新パスワードでログインしてください。",
    "changePasswordOk": "パスワードを更新しました。以降は新パスワードでログインしてください。",
    "changePasswordMismatch": "新しいパスワードが一致しません",
    "changePasswordNeedCurrent": "現在のパスワードを入力してください",
    "changePasswordSame": "新しいパスワードは現在のパスワードと別にしてください",
    "currentAccount": "現在のアカウント",
    "anonNote": "サイトと App はこの ID のみ表示し、メールは出しません。",
    "editProfile": "基本情報を編集",
    "logout": "ログアウト",
    "heightWeight": "身長・体重",
    "saveBody": "身体データを保存",
    "todayStatus": "今日の体調",
    "howFeel": "今日の調子は？",
    "howFeelPh": "例：疲れやすい、口渇、冷え…",
    "discomfort": "つらい箇所",
    "discomfortPh": "例：腰痛、胃もたれ、喉の痛み…",
    "openDialog": "今日の体調ダイアログを再開",
    "cameraHeading": "カメラ撮影",
    "alignHintFace": "顔合わせ：生え際〜あご、両耳の内側",
    "alignHintTongue": "舌合わせ：上縁を上の歯に揃え、黄枠を埋める",
    "alignHintStool": "便合わせ：黄円の中へ（教材デモ、診断ではない）",
    "alignHintUrine": "尿合わせ：黄円の中へ（教材デモ、診断ではない）",
    "cameraOpenReady": "カメラ起動。黄枠に合わせてから撮影してください",
    "alignReadyFace": "顔の黄枠準備完了。黄線に合わせてもう一度",
    "alignReadyTongue": "舌プレビュー準備完了。黄枠に合わせてもう一度",
    "alignReadyStool": "便撮影用カメラ起動。合わせてもう一度",
    "alignReadyUrine": "尿撮影用カメラ起動。合わせてもう一度",
    "alignReadyGeneric": "カメラ起動済み。合わせてもう一度",
    "btnFace": "顔／目／唇",
    "btnTongue": "舌",
    "btnStool": "便",
    "btnUrine": "尿",
    "cameraPrivacyNote": "注：撮影は色の判定にのみ使用します。写真はデータベースに保存しません。色の数値と判定結果だけを、利用者個人の記録として保存します。画像の記録は一切残しません。",
    "btnSaveToday": "今日の記録を保存（状態テキスト含む）",
    "faceGridHeading": "顔の区画（4×3・教材デモ）",
    "detailSummary": "詳細",
    "complexionHistory": "顔色履歴",
    "tongueGridHeading": "舌の区画（教材デモ）",
    "tongueDetailSummary": "詳細説明",
    "organMapHeading": "臓腑図（虚／実／熱／寒）",
    "organMapNote": "基本情報の性別で男女の体図を表示。証型がある臓腑だけステッカーを置きます。",
    "organMapWeight": "体重",
    "organMapTargetWeight": "目標体重",
    "legendStrongHot": "実証熱証",
    "legendStrongCold": "実証寒証",
    "legendWeakHot": "虚証熱証",
    "legendWeakCold": "虚証寒証",
    "legendMoisture": "湿が強い",
    "organScoreDetail": "明細",
    "organTrendHeading": "臓腑スコア推移",
    "organTrendNote": "横軸＝検査時刻、縦軸＝1–10（基準色に近いほど10、8–10は健康）。教材であり診断ではありません。",
    "trendEmpty": "推移を描く記録がまだ足りません。",
    "trendChartTitle": "スコア推移",
    "trendAxisX": "時刻",
    "trendAxisY": "スコア",
    "organ_heart": "心",
    "organ_liver": "肝",
    "organ_spleen": "脾",
    "organ_stomach": "胃",
    "organ_lung": "肺",
    "organ_kidney": "腎",
    "organ_gallbladder": "胆",
    "organ_large_intestine": "大腸",
    "organ_small_intestine": "小腸",
    "organ_bladder": "膀胱",
    "organ_uterus": "子宮",
    "organ_mingmen": "腎（命門）",
    "backupSummary": "共有DBバックアップ（Excel）",
    "backupNote": "レシピ・食材・栄養目安・検出差は MySQL で即時同期。必要ならダウンロードまたはローカル Excel へ書き戻し。",
    "backupLoading": "ログイン後に件数を読み込み…",
    "backupExport": "ローカル Excel に書き戻す",
    "recordsSummary": "履歴",
    "dialogTitle": "今日の体調",
    "dialogNote": "ログイン後に今日の感覚を書けます。わからなければ空欄でも後で補えます。",
    "dialogOk": "記録する",
    "dialogSkip": "あとで",
    "mealBreakfast": "朝食",
    "mealLunch": "昼食",
    "mealDinner": "夕食",
    "mealSnack": "間食",
    "mealCustom": "食事",
    "teachingDemo": "教材デモであり診断ではありません。",
    "dayCumulativeDisclaimer": "以下は本日の累積検査です（同日内の撮り直しはその項目のみ更新）。教材デモであり診断ではありません。",
    "fallbackZhNote": "（一部は中国語のみ・教材デモ）",
    "recipeBodyAdvice": "体調に合わせて提案",
    "localeSuggest": "ブラウザ／端末の言語が {lang} のようです。切り替えますか？（任意）",
    "localeSuggestSwitch": "{lang} に切り替える",
    "localeSuggestKeep": "今の言語のまま",
    "bodyStillZh": "本文はまだ中国語です。タイトルはUI言語に合わせています。"
  },
  "ko": {
    "loginTitle": "이메일 로그인",
    "email": "이메일",
    "password": "비밀번호",
    "captcha": "그림 인증(이메일이 아님)",
    "captchaRefresh": "그림 바꾸기",
    "captchaPlaceholder": "그림 글자 입력(이메일로 보내지 않음)",
    "captchaAlt": "그림 인증",
    "loginBtn": "로그인",
    "goRegister": "회원가입",
    "mysqlChecking": "MySQL 확인 중…",
    "mysqlOk": "MySQL 연결 성공",
    "mysqlBad": "MySQL 응답 이상",
    "mysqlOffline": "MySQL 미연결: ",
    "requestFailed": "요청 실패",
    "registerPageTitle": "계정 만들기",
    "registerSub": "이메일과 비밀번호로 등록해 익명 ID를 만듭니다. 비밀번호는 해시 저장. 닉네임·출생년·성별은 다음 페이지입니다.",
    "registerFormTitle": "등록 정보",
    "emailAccount": "이메일 계정",
    "passwordMinHint": "최소 6자",
    "registerSubmit": "등록하고 익명 ID 만들기",
    "haveAccount": "이미 계정이 있나요? 로그인",
    "registerNeedFields": "이메일과 6자 이상 비밀번호를 입력하세요",
    "registerOkPrefix": "익명 ID 생성: ",
    "profilePageTitle": "기본 정보",
    "profileSub": "닉네임·출생년·성별을 채우면 카메라와 오늘 상태를 쓸 수 있습니다. 이메일은 이 페이지만 표시.",
    "accountHeading": "계정",
    "anonIdLabel": "익명 ID: ",
    "nickname": "닉네임",
    "birthYear": "출생년",
    "gender": "성별",
    "genderPick": "선택하세요",
    "genderFemale": "여",
    "genderMale": "남",
    "genderOther": "기타",
    "height": "키 (cm)",
    "weight": "체중 (kg)",
    "conditionsHeading": "특수 질환(복수 선택)",
    "conditionsNote": "교육 시연용. 식이·혈자리 검색 방향용이며 진단·약 조언이 아닙니다.",
    "allergiesHeading": "알레르기(복수 선택)",
    "allergiesNote": "Recipe.xls 알레르기란과 일반 분류. 선택한 식재료가 든 레시피는 추천하지 않습니다.",
    "saveProfileEnter": "저장하고 홈으로",
    "backBtn": "뒤로",
    "saved": "저장됨",
    "changePasswordHeading": "비밀번호 변경",
    "changePasswordNote": "현재 비밀번호와 새 비밀번호를 두 번 입력하세요. 확인 후 MySQL에 저장되며, 이후에는 새 비밀번호로 로그인하세요.",
    "currentPassword": "현재 비밀번호",
    "newPassword": "새 비밀번호",
    "newPasswordConfirm": "새 비밀번호 확인",
    "changePasswordBtn": "비밀번호 변경 확인",
    "changePasswordConfirm": "비밀번호를 변경해 MySQL에 저장할까요? 이후에는 새 비밀번호로 로그인하세요.",
    "changePasswordOk": "비밀번호가 업데이트되었습니다. 이후에는 새 비밀번호로 로그인하세요.",
    "changePasswordMismatch": "새 비밀번호가 일치하지 않습니다",
    "changePasswordNeedCurrent": "현재 비밀번호를 입력하세요",
    "changePasswordSame": "새 비밀번호는 현재 비밀번호와 달라야 합니다",
    "currentAccount": "현재 계정",
    "anonNote": "웹과 앱은 이 ID만 보이며 이메일은 표시하지 않습니다.",
    "editProfile": "기본 정보 편집",
    "logout": "로그아웃",
    "heightWeight": "키·체중",
    "saveBody": "신체 데이터 저장",
    "todayStatus": "오늘 몸 상태",
    "howFeel": "오늘 기분은?",
    "howFeelPh": "예: 쉽게 피곤, 구강건조, 추위…",
    "discomfort": "불편한 곳",
    "discomfortPh": "예: 허리 아픔, 더부룩, 목 아픔…",
    "openDialog": "오늘 상태 대화상자 다시 열기",
    "cameraHeading": "카메라 촬영",
    "alignHintFace": "얼굴 맞춤: 헤어라인~턱, 양 귀 안쪽",
    "alignHintTongue": "혀 맞춤: 상단을 윗니에 맞추고 노란 칸을 채우세요",
    "alignHintStool": "대변 맞춤: 노란 원 안에 두세요(교육 시연, 진단 아님)",
    "alignHintUrine": "소변 맞춤: 노란 원 안에 두세요(교육 시연, 진단 아님)",
    "cameraOpenReady": "카메라가 켜졌습니다. 노란 칸에 맞춘 뒤 촬영하세요",
    "alignReadyFace": "얼굴 노란 칸 준비됨 — 노란 선에 맞춘 뒤 다시 누르세요",
    "alignReadyTongue": "혀 미리보기 준비됨 — 노란 칸에 맞춘 뒤 다시 누르세요",
    "alignReadyStool": "대변 촬영용 카메라 켜짐 — 맞춘 뒤 다시 누르세요",
    "alignReadyUrine": "소변 촬영용 카메라 켜짐 — 맞춘 뒤 다시 누르세요",
    "alignReadyGeneric": "카메라 켜짐 — 맞춘 뒤 다시 누르세요",
    "btnFace": "얼굴 / 눈 / 입술",
    "btnTongue": "혀",
    "btnStool": "대변",
    "btnUrine": "소변",
    "cameraPrivacyNote": "참고: 사진은 색 판정에만 사용됩니다. 사진은 데이터베이스에 저장되지 않습니다. 색 수치와 판정 결과만 사용자 개인 기록으로 저장하며, 이미지 기록은 남기지 않습니다.",
    "btnSaveToday": "오늘 기록 저장(상태 글 포함)",
    "faceGridHeading": "얼굴 구역(4×3, 교육 시연)",
    "detailSummary": "상세",
    "complexionHistory": "안색 기록",
    "tongueGridHeading": "혀 구역(교육 시연)",
    "tongueDetailSummary": "세부 설명",
    "organMapHeading": "장부도(허/실/열/한)",
    "organMapNote": "기본 정보의 성별에 따라 남/여 체형도. 증형이 있는 장부만 스티커를 둡니다.",
    "organMapWeight": "체중",
    "organMapTargetWeight": "목표 체중",
    "legendStrongHot": "실증 열증",
    "legendStrongCold": "실증 한증",
    "legendWeakHot": "허증 열증",
    "legendWeakCold": "허증 한증",
    "legendMoisture": "습이 무거움",
    "organScoreDetail": "세부 설명",
    "organTrendHeading": "장부 점수 추세",
    "organTrendNote": "가로=검사 시각, 세로=1–10(기준색에 가까울수록 10, 8–10 건강). 교육 참고이며 진단이 아닙니다.",
    "trendEmpty": "추세를 그릴 기록이 아직 부족합니다.",
    "trendChartTitle": "점수 추세",
    "trendAxisX": "시간",
    "trendAxisY": "점수",
    "organ_heart": "심",
    "organ_liver": "간",
    "organ_spleen": "비",
    "organ_stomach": "위",
    "organ_lung": "폐",
    "organ_kidney": "신",
    "organ_gallbladder": "담",
    "organ_large_intestine": "대장",
    "organ_small_intestine": "소장",
    "organ_bladder": "방광",
    "organ_uterus": "자궁",
    "organ_mingmen": "신(명문)",
    "backupSummary": "공유 DB 백업(Excel)",
    "backupNote": "레시피·식재·영양 권장·검출 차이는 MySQL로 실시간 동기화. 필요 시 다운로드하거나 로컬 Excel로 되돌립니다.",
    "backupLoading": "로그인 후 건수 불러오는 중…",
    "backupExport": "로컬 Excel로 되돌리기",
    "recordsSummary": "기록",
    "dialogTitle": "오늘 몸 상태",
    "dialogNote": "로그인 후 오늘 느낌을 적을 수 있습니다. 모르면 비워 두고 나중에 채워도 됩니다.",
    "dialogOk": "기록",
    "dialogSkip": "나중에",
    "mealBreakfast": "아침",
    "mealLunch": "점심",
    "mealDinner": "저녁",
    "mealSnack": "간식",
    "mealCustom": "식사",
    "teachingDemo": "교육 시연이며 진단이 아닙니다.",
    "dayCumulativeDisclaimer": "아래는 오늘 누적 검사입니다(같은 날 재촬영은 해당 항목만 갱신). 교육 시연이며 진단이 아닙니다.",
    "fallbackZhNote": "(일부 내용은 중국어만 있음 · 교육 시연)",
    "recipeBodyAdvice": "몸 상태에 맞춰 추천",
    "localeSuggest": "브라우저/기기 언어가 {lang}인 것 같습니다. 바꿀까요? (선택)",
    "localeSuggestSwitch": "{lang}(으)로 전환",
    "localeSuggestKeep": "현재 언어 유지",
    "bodyStillZh": "본문은 아직 중국어입니다. 제목은 UI 언어를 따릅니다."
  }
};
Object.keys(UI_I18N_EXTRA).forEach((lang) => {
  UI_I18N[lang] = Object.assign({}, UI_I18N[lang] || {}, UI_I18N_EXTRA[lang]);
});

/** Shared TCM / exam / diet token maps (canonical zh → en/ja/ko). Mirrors app/tcm_i18n.py. */
const TCM_I18N = {
  bias: {
    "實熱": { en: "Excess heat", ja: "実熱", ko: "실열" },
    "虛熱": { en: "Deficiency heat", ja: "虚熱", ko: "허열" },
    "實寒": { en: "Excess cold", ja: "実寒", ko: "실한" },
    "虛寒": { en: "Deficiency cold", ja: "虚寒", ko: "허한" },
    "濕氣": { en: "Dampness", ja: "湿気", ko: "습기" },
    "濕熱": { en: "Damp-heat", ja: "湿熱", ko: "습열" },
    "寒濕": { en: "Cold-damp", ja: "寒湿", ko: "한습" },
    "血瘀": { en: "Blood stasis", ja: "血瘀", ko: "혈어" },
    "偏紅": { en: "Reddish", ja: "やや赤い", ko: "다소 붉음" },
    "偏白": { en: "Pale", ja: "やや白い", ko: "다소 창백" },
    "偏青紫": { en: "Bluish-purple", ja: "青紫寄り", ko: "청자색" },
    "淡白無血色": { en: "Pale, bloodless", ja: "淡白で血色なし", ko: "담백·혈색 없음" },
    "黃苔": { en: "Yellow coating", ja: "黄苔", ko: "황태" },
    "焦黃苔": { en: "Scorched yellow coat", ja: "焦黄苔", ko: "초황태" },
    "白厚苔": { en: "Thick white coat", ja: "白厚苔", ko: "백후태" },
    "剝苔": { en: "Peeled coating", ja: "剥苔", ko: "박태" },
    "邊紅": { en: "Red edges", ja: "辺が赤い", ko: "가장자리 붉음" },
    "邊紅暗紫": { en: "Dark-purple edges", ja: "辺が紅暗紫", ko: "가장자리 홍암자" },
    "邊淡白": { en: "Pale edges", ja: "辺が淡白", ko: "가장자리 담백" },
    "需留意": { en: "Needs attention", ja: "要注意", ko: "주의 필요" },
    "正常": { en: "Normal", ja: "正常", ko: "정상" },
    "已測": { en: "Checked", ja: "測定済", ko: "측정됨" },
    "健康": { en: "Healthy", ja: "健康", ko: "건강" },
    "待觀察": { en: "Watch", ja: "経過観察", ko: "관찰 필요" },
    "實證熱證": { en: "Excess heat", ja: "実証熱証", ko: "실증 열증" },
    "實證寒證": { en: "Excess cold", ja: "実証寒証", ko: "실증 한증" },
    "虛證熱證": { en: "Deficiency heat", ja: "虚証熱証", ko: "허증 열증" },
    "虛證寒證": { en: "Deficiency cold", ja: "虚証寒証", ko: "허증 한증" },
    "濕氣較重": { en: "Dampness", ja: "湿が強い", ko: "습이 무거움" },
    "基本色": { en: "Baseline", ja: "基準色", ko: "기준색" },
    "鮮紅": { en: "Bright red", ja: "鮮紅", ko: "선홍" },
    "深紅": { en: "Deep red", ja: "深紅", ko: "심홍" },
    "青紫": { en: "Bluish-purple", ja: "青紫", ko: "청자색" },
    "淡白晄白": { en: "Pale / bright-white", ja: "淡白晄白", ko: "담백·晄백" },
    "苔色中性": { en: "Neutral coating color", ja: "苔色中性", ko: "태색 중성" },
    "黑灰苔": { en: "Dark-gray coating", ja: "黒灰苔", ko: "흑회태" },
    "白苔很少": { en: "Very little white coat", ja: "白苔が少ない", ko: "백태 거의 없음" },
    "少白苔": { en: "Scant white coat", ja: "少白苔", ko: "소백태" },
    "未見黃": { en: "No yellow", ja: "黄なし", ko: "황태 없음" },
    "中性": { en: "Neutral", ja: "中性", ko: "중성" },
    "近似": { en: "approx.", ja: "近似", ko: "근사" },
    "膩苔": { en: "Greasy coating", ja: "膩苔", ko: "니태" },
    "接近": { en: "Near", ja: "近い", ko: "가까움" },
    "淡紅": { en: "Pale-red", ja: "淡紅", ko: "담홍" },
    "少苔": { en: "Scant coating", ja: "少苔", ko: "소태" },
    "無苔": { en: "No coating", ja: "無苔", ko: "무태" },
    "剝落苔": { en: "Peeled coating", ja: "剥落苔", ko: "박락태" },
    "無法對照": { en: "No match", ja: "照合不可", ko: "대조 불가" },
  },
  phrase: {
    "心火盛": { en: "Heart fire", ja: "心火旺", ko: "심화 왕성" },
    "心肺氣虛": { en: "Heart–lung qi deficiency", ja: "心肺気虚", ko: "심폐기허" },
    "肝火旺": { en: "Liver fire", ja: "肝火旺", ko: "간화 왕성" },
    "肝血虛": { en: "Liver blood deficiency", ja: "肝血虚", ko: "간혈허" },
    "肝膽濕熱": { en: "Liver–gallbladder damp-heat", ja: "肝胆湿熱", ko: "간담습열" },
    "氣鬱化火": { en: "Qi stagnation turning to fire", ja: "気鬱化火", ko: "기울화화" },
    "腎陰虛": { en: "Kidney yin deficiency", ja: "腎陰虚", ko: "신음허" },
    "腎陽虛": { en: "Kidney yang deficiency", ja: "腎陽虚", ko: "신양허" },
    "命門火衰": { en: "Mingmen fire decline", ja: "命門火衰", ko: "명문화쇠" },
    "胃腸實熱": { en: "GI excess heat", ja: "胃腸実熱", ko: "위장 실열" },
    "腸胃實熱": { en: "GI excess heat", ja: "腸胃実熱", ko: "장위 실열" },
    "胃腸濕熱": { en: "GI damp-heat", ja: "胃腸湿熱", ko: "위장 습열" },
    "腎寒濕": { en: "Kidney cold-damp", ja: "腎の寒湿", ko: "신 한습" },
    "心肺實寒": { en: "Heart–lung excess cold", ja: "心肺実寒", ko: "심폐 실한" },
    "脾胃濕": { en: "Spleen–stomach damp", ja: "脾胃の湿", ko: "비위 습" },
    "肝膽脾胃濕": { en: "Liver–gallbladder–spleen–stomach damp", ja: "肝胆脾胃の湿", ko: "간담비위 습" },
    "熱盛傷津": { en: "Heat damaging fluids", ja: "熱盛傷津", ko: "열성상진" },
    "胃虛寒": { en: "Stomach deficiency cold", ja: "胃虚寒", ko: "위 허한" },
    "脾腎陽虛": { en: "Spleen–kidney yang deficiency", ja: "脾腎陽虚", ko: "비신양허" },
    "肝實熱": { en: "Liver excess heat", ja: "肝実熱", ko: "간 실열" },
    "肺實熱": { en: "Lung excess heat", ja: "肺実熱", ko: "폐 실열" },
    "肺虛寒": { en: "Lung deficiency cold", ja: "肺虚寒", ko: "폐 허한" },
    "心實熱": { en: "Heart excess heat", ja: "心実熱", ko: "심 실열" },
    "心虛寒": { en: "Heart deficiency cold", ja: "心虚寒", ko: "심 허한" },
    "脾虛寒": { en: "Spleen deficiency cold", ja: "脾虚寒", ko: "비 허한" },
    "全臉實寒": { en: "Whole-face excess cold", ja: "全顔の実寒", ko: "전면 실한" },
    "全臉實熱": { en: "Whole-face excess heat", ja: "全顔の実熱", ko: "전면 실열" },
    "全臉虛寒": { en: "Whole-face deficiency cold", ja: "全顔の虚寒", ko: "전면 허한" },
    "全臉虛熱": { en: "Whole-face deficiency heat", ja: "全顔の虚熱", ko: "전면 허열" },
    "血瘀傾向": { en: "Blood-stasis tendency", ja: "血瘀傾向", ko: "혈어 경향" },
    "寒邪凝滯": { en: "Cold pathogen stagnation", ja: "寒邪凝滞", ko: "한사 응체" },
    "陽虛血虛": { en: "Yang and blood deficiency", ja: "陽虚血虚", ko: "양허·혈허" },
    "實熱證": { en: "Excess-heat pattern", ja: "実熱証", ko: "실열증" },
    "實寒證": { en: "Excess-cold pattern", ja: "実寒証", ko: "실한증" },
    "虛熱證": { en: "Deficiency-heat pattern", ja: "虚熱証", ko: "허열증" },
    "虛寒證": { en: "Deficiency-cold pattern", ja: "虚寒証", ko: "허한증" },
    "未見黃／黑灰／少白苔": { en: "No yellow / dark-gray / scant white coat", ja: "黄／黒灰／少白苔なし", ko: "황·흑회·소백태 없음" },
    "舌質偏青紫": { en: "Tongue body bluish-purple", ja: "舌質が青紫寄り", ko: "설질 청자색" },
    "舌質偏紅": { en: "Tongue body reddish", ja: "舌質がやや赤い", ko: "설질 다소 붉음" },
    "舌質偏白": { en: "Tongue body pale", ja: "舌質がやや白い", ko: "설질 다소 창백" },
    "舌質偏淡嫩": { en: "Tongue body pale and tender", ja: "舌質が淡嫩", ko: "설질 담연" },
    "未見明顯偏色": { en: "No clear color bias", ja: "明らかな偏色なし", ko: "뚜렷한 편색 없음" },
    "未見全臉色偏": { en: "No whole-face color bias", ja: "全顔の偏色なし", ko: "전면 편색 없음" },
    "未見明顯色差": { en: "No clear color difference", ja: "明らかな色差なし", ko: "뚜렷한 색차 없음" },
    "接近基本色": { en: "Near baseline color", ja: "基準色に近い", ko: "기준색에 가까움" },
    "面舌相符": { en: "face and tongue agree", ja: "面舌一致", ko: "면·설 일치" },
    "面舌與今日感覺相符": { en: "face, tongue, and today’s symptoms agree", ja: "面舌と今日の体調が一致", ko: "면·설과 오늘 컨디션 일치" },
    "面舌與特殊疾病／今日感覺相符": { en: "face, tongue, conditions, and today’s symptoms agree", ja: "面舌と特殊疾患／今日の体調が一致", ko: "면·설과 특수질환／오늘 컨디션 일치" },
    "面舌相符，並參考特殊疾病": { en: "face and tongue agree; special conditions noted", ja: "面舌一致（特殊疾患も参考）", ko: "면·설 일치(특수질환 참고)" },
    "與臉色相符": { en: "agrees with complexion", ja: "顔色と一致", ko: "안색과 일치" },
    "與臉色不一致，暫待觀察": { en: "differs from complexion; watch for now", ja: "顔色と不一致、経過観察", ko: "안색과 불일치, 관찰" },
    "暫待觀察": { en: "watch for now", ja: "経過観察", ko: "관찰" },
    "臉色偏熱": { en: "Complexion leans heat", ja: "顔色が熱寄り", ko: "안색 열 경향" },
    "臉色偏寒": { en: "Complexion leans cold", ja: "顔色が寒寄り", ko: "안색 한 경향" },
    "臉色偏濕熱": { en: "Complexion leans damp-heat", ja: "顔色が湿熱寄り", ko: "안색 습열 경향" },
    "臉色偏寒濕": { en: "Complexion leans cold-damp", ja: "顔色が寒湿寄り", ko: "안색 한습 경향" },
    "舌象偏熱": { en: "Tongue leans heat", ja: "舌象が熱寄り", ko: "설상 열 경향" },
    "舌象偏寒": { en: "Tongue leans cold", ja: "舌象が寒寄り", ko: "설상 한 경향" },
    "舌象偏濕熱": { en: "Tongue leans damp-heat", ja: "舌象が湿熱寄り", ko: "설상 습열 경향" },
    "舌象偏寒濕": { en: "Tongue leans cold-damp", ja: "舌象が寒湿寄り", ko: "설상 한습 경향" },
    "未見明顯偏色（面舌相符）": { en: "No clear color bias (face and tongue agree)", ja: "明らかな偏色なし（面舌一致）", ko: "뚜렷한 편색 없음(면·설 일치)" },
    "尚待面舌互參": { en: "awaiting face–tongue cross-check", ja: "面舌の相互参照待ち", ko: "면·설 상호 대조 대기" },
    "色象與今日感覺不一致，暫待觀察": { en: "Color reading differs from today’s symptoms; watch for now", ja: "色象と今日の体調が不一致、経過観察", ko: "색상과 오늘 컨디션 불일치, 관찰" },
    "臉色與舌象不一致，暫待觀察": { en: "Complexion and tongue disagree; watch for now", ja: "顔色と舌象が不一致、経過観察", ko: "안색과 설상 불일치, 관찰" },
    "面舌不一致，依今日感覺暫從": { en: "Face–tongue disagree; follow today’s symptoms toward", ja: "面舌不一致、今日の体調に従い", ko: "면·설 불일치, 오늘 컨디션에 따라" },
    "面舌不一致，參考特殊疾病與今日感覺暫從": { en: "Face–tongue disagree; follow conditions and today’s symptoms toward", ja: "面舌不一致、特殊疾患と今日の体調に従い", ko: "면·설 불일치, 특수질환·오늘 컨디션에 따라" },
    "與特殊疾病相符": { en: "agrees with special conditions", ja: "特殊疾患と一致", ko: "특수질환과 일치" },
    "與今日感覺相符": { en: "agrees with today’s symptoms", ja: "今日の体調と一致", ko: "오늘 컨디션과 일치" },
    "建議參考": { en: "Suggested recipes", ja: "参考レシピ", ko: "참고 레시피" },
    "教學參考非診斷。": { en: "Teaching reference, not a diagnosis.", ja: "教材参考であり診断ではありません。", ko: "교육 참고이며 진단이 아닙니다." },
    "教學參考非診斷": { en: "Teaching reference, not a diagnosis", ja: "教材参考であり診断ではありません", ko: "교육 참고이며 진단이 아닙니다" },
    "簡結": { en: "summary", ja: "要約", ko: "요약" },
    "口乾": { en: "Dry mouth", ja: "口渇", ko: "구건" },
    "燥熱": { en: "Dry heat", ja: "燥熱", ko: "조열" },
    "寒濕阻滯": { en: "Cold-damp obstruction", ja: "寒湿阻滞", ko: "한습 저체" },
    "阻滯": { en: "obstruction", ja: "阻滞", ko: "저체" },
    "白膩苔": { en: "Thick greasy white coating", ja: "白膩苔", ko: "백니태" },
    "黃膩苔": { en: "Thick greasy yellow coating", ja: "黄膩苔", ko: "황니태" },
    "上區白膩苔": { en: "Upper-zone thick greasy white coating", ja: "上区の白膩苔", ko: "상구 백니태" },
    "上區黃膩苔": { en: "Upper-zone thick greasy yellow coating", ja: "上区の黄膩苔", ko: "상구 황니태" },
    "教學示範": { en: "Teaching demo", ja: "教材デモ", ko: "교육 시연" },
    "臉色簡結": { en: "Face summary", ja: "顔色要約", ko: "안색 요약" },
    "五臟六腑簡結": { en: "Organ summary", ja: "五臓六腑要約", ko: "오장육부 요약" },
    "接近正常": { en: "Near normal", ja: "正常に近い", ko: "정상에 가까움" },
    "近淡紅舌、薄白苔": { en: "Near pale-red tongue, thin white coating", ja: "淡紅舌・薄白苔に近い", ko: "담홍설·박백태에 가까움" },
    "近淡紅舌": { en: "Near pale-red tongue", ja: "淡紅舌に近い", ko: "담홍설에 가까움" },
    "近淡紅": { en: "Near pale-red", ja: "淡紅に近い", ko: "담홍에 가까움" },
    "淡紅舌": { en: "Pale-red tongue", ja: "淡紅舌", ko: "담홍설" },
    "薄白苔": { en: "Thin white coating", ja: "薄白苔", ko: "박백태" },
    "紅潤適中": { en: "Healthy rosy tone", ja: "紅潤適中", ko: "홍윤 적중" },
    "半透明白": { en: "Translucent white", ja: "半透明の白", ko: "반투명 백색" },
    "上區少苔、剝落苔或無苔 → 子宮陰血極度虧虛": { en: "Upper-zone scant, peeled, or absent coating → severe uterine yin-blood deficiency", ja: "上区の少苔・剥落苔または無苔 → 子宮の陰血が極度に虧虚", ko: "상구 소태·박락태 또는 무태 → 자궁 음혈 극도 허손" },
    "上區舌紅而少苔或無苔 → 子宮虛熱": { en: "Upper-zone red tongue with scant or no coating → uterine deficiency heat", ja: "上区の舌紅で少苔または無苔 → 子宮虚熱", ko: "상구 설홍·소태 또는 무태 → 자궁 허열" },
    "上區舌質鮮紅或深紅 → 子宮實熱": { en: "Upper-zone bright- or deep-red tongue body → uterine excess heat", ja: "上区の舌質が鮮紅または深紅 → 子宮実熱", ko: "상구 설질 선홍 또는 심홍 → 자궁 실열" },
    "上區舌質淡白、無血色 → 子宮虛寒": { en: "Upper-zone pale, bloodless tongue body → uterine deficiency cold", ja: "上区の舌質が淡白・血色なし → 子宮虚寒", ko: "상구 설질 담백·혈색 없음 → 자궁 허한" },
    "上區白膩苔 → 子宮寒濕（寒濕阻滯）": { en: "Upper-zone thick greasy white coating → uterine cold-damp (cold-damp obstruction)", ja: "上区の白膩苔 → 子宮寒湿（寒湿阻滞）", ko: "상구 백니태 → 자궁 한습(한습 저체)" },
    "淡黃色／帶油光（近似）": { en: "Pale yellow / oily sheen (approx.)", ja: "淡黄／油光（近似）", ko: "연노랑／유광(근사)" },
    "淡／鵝黃色（近似）": { en: "Pale / goose-yellow (approx.)", ja: "淡／ガチョウ黄（近似）", ko: "옅은／거위 노랑(근사)" },
    "淡黃色／帶油光": { en: "Pale yellow / oily sheen", ja: "淡黄／油光", ko: "연노랑／유광" },
    "大便外觀帶油光：胰臟／膽囊／小腸（教學示範，非診斷）": { en: "Stool looks oily: pancreas / gallbladder / small intestine (teaching demo, not a diagnosis)", ja: "便の外観に油光あり：膵臓／胆嚢／小腸（教材デモ、診断ではありません）", ko: "대변 겉모습이 유광: 췌장／담낭／소장(교육 시연, 진단 아님)" },
    "淡／鵝黃色": { en: "Pale / goose-yellow", ja: "淡／ガチョウ黄", ko: "옅은／거위 노랑" },
    "透明無色": { en: "Clear / colorless", ja: "透明無色", ko: "투명 무색" },
    "深黃色（脫水）": { en: "Deep yellow (dehydration)", ja: "濃い黄色（脱水）", ko: "진한 노랑(탈수)" },
    "濃茶／可樂色": { en: "Dark tea / cola", ja: "濃い茶／コーラ色", ko: "진한 차／콜라색" },
    "膽紅素橘褐": { en: "Bilirubin orange-brown", ja: "ビリルビン橙褐", ko: "빌리루빈 주황갈" },
    "紅色／粉紅色（血尿）": { en: "Red / pink (hematuria)", ja: "赤／ピンク（血尿）", ko: "빨강／분홍(혈뇨)" },
    "乳白色／混濁": { en: "Milky / cloudy", ja: "乳白色／混濁", ko: "유백색／혼탁" },
    "黑色／瀝青色": { en: "Black / tarry", ja: "黒／タール色", ko: "검정／타르색" },
    "灰白色／陶土色": { en: "Clay / gray-white", ja: "灰白／陶土色", ko: "회백／점토색" },
    "鮮紅色／暗紅色": { en: "Bright / dark red", ja: "鮮赤／暗赤", ko: "선홍／암홍" },
    "墨綠色／深綠色": { en: "Dark / deep green", ja: "深緑／濃緑", ko: "진녹／짙은 초록" },
    "黃褐色／金黃色": { en: "Yellow-brown / golden", ja: "黄褐／金色", ko: "황갈／금황" },
    "黃褐色／金黃色（近似）": { en: "Yellow-brown / golden (approx.)", ja: "黄褐／金色（近似）", ko: "황갈／금황(근사)" },
    "黑色／瀝青色（近似）": { en: "Black / tarry (approx.)", ja: "黒／タール色（近似）", ko: "검정／타르색(근사)" },
    "灰白色／陶土色（近似）": { en: "Clay / gray-white (approx.)", ja: "灰白／陶土色（近似）", ko: "회백／점토색(근사)" },
    "鮮紅色／暗紅色（近似）": { en: "Bright / dark red (approx.)", ja: "鮮赤／暗赤（近似）", ko: "선홍／암홍(근사)" },
    "墨綠色／深綠色（近似）": { en: "Dark / deep green (approx.)", ja: "深緑／濃緑（近似）", ko: "진녹／짙은 초록(근사)" },
    "接近判定標準": { en: "near teaching standard", ja: "判定標準に近い", ko: "판정 표준에 가까움" },
    "偏離教學色盤": { en: "off teaching palette", ja: "教材パレットから外れる", ko: "교육 색판에서 벗어남" },
    "以下為今日累積檢測（同一天內換拍只更新該項）。教學示範，非診斷。": {
      en: "Below is today’s cumulative session (retakes on the same day update only that item). Teaching demo, not a diagnosis.",
      ja: "以下は本日の累積検査です（同日内の撮り直しはその項目のみ更新）。教材デモであり診断ではありません。",
      ko: "아래는 오늘 누적 검사입니다(같은 날 재촬영은 해당 항목만 갱신). 교육 시연이며 진단이 아닙니다.",
    },
  },
  prefix: {
    "臉色": { en: "Complexion", ja: "顔色", ko: "안색" },
    "臉": { en: "Face", ja: "顔", ko: "얼굴" },
    "唇": { en: "Lips", ja: "唇", ko: "입술" },
    "舌質": { en: "Tongue body", ja: "舌質", ko: "설질" },
    "舌苔": { en: "Tongue coat", ja: "舌苔", ko: "설태" },
    "舌": { en: "Tongue", ja: "舌", ko: "혀" },
    "脈": { en: "Pulse", ja: "脈", ko: "맥" },
    "大便": { en: "Stool", ja: "便", ko: "대변" },
    "尿尿": { en: "Urine", ja: "尿", ko: "소변" },
    "食療整理": { en: "Diet notes", ja: "食養生まとめ", ko: "식양생 정리" },
    "主要證型": { en: "Main patterns", ja: "主な証型", ko: "주요 증형" },
    "本場有測來源": { en: "Sources this session", ja: "今回の測定源", ko: "이번 측정 출처" },
    "大腸": { en: "Large intestine", ja: "大腸", ko: "대장" },
    "小腸": { en: "Small intestine", ja: "小腸", ko: "소장" },
    "腸胃": { en: "Intestine–stomach", ja: "腸胃", ko: "장위" },
    "脾胃": { en: "Spleen–stomach", ja: "脾胃", ko: "비위" },
    "肝膽": { en: "Liver–gallbladder", ja: "肝胆", ko: "간담" },
    "心肺": { en: "Heart–lung", ja: "心肺", ko: "심폐" },
    "脾腎": { en: "Spleen–kidney", ja: "脾腎", ko: "비신" },
    "肝腎": { en: "Liver–kidney", ja: "肝腎", ko: "간신" },
    "膀胱": { en: "Bladder", ja: "膀胱", ko: "방광" },
    "子宮": { en: "Uterus", ja: "子宮", ko: "자궁" },
    "命門": { en: "Mingmen", ja: "命門", ko: "명문" },
    "心": { en: "Heart", ja: "心", ko: "심" },
    "肝": { en: "Liver", ja: "肝", ko: "간" },
    "脾": { en: "Spleen", ja: "脾", ko: "비" },
    "肺": { en: "Lung", ja: "肺", ko: "폐" },
    "腎": { en: "Kidney", ja: "腎", ko: "신" },
    "膽": { en: "Gallbladder", ja: "胆", ko: "담" },
    "胃": { en: "Stomach", ja: "胃", ko: "위" },
    "腸": { en: "Intestine", ja: "腸", ko: "장" },
    "教學示範，非診斷。": { en: "Teaching demo, not a diagnosis.", ja: "教材デモであり診断ではありません。", ko: "교육 시연이며 진단이 아닙니다." },
  },
};

/** Localize short exam/diet TCM strings when UI lang ≠ zh. */
function localizeTcmText(text) {
  const lang = (typeof getUiLang === "function") ? getUiLang() : "zh";
  const code = normalizeUiLang(lang);
  if (code === "zh" || !text) return String(text || "");
  let s = String(text);
  const entries = [];
  [TCM_I18N.phrase, TCM_I18N.bias, TCM_I18N.prefix].forEach((table) => {
    Object.keys(table || {}).forEach((zh) => entries.push([zh, table[zh]]));
  });
  entries.sort((a, b) => b[0].length - a[0].length).forEach(([zh, maps]) => {
    const loc = maps && maps[code];
    if (loc && s.indexOf(zh) >= 0) s = s.split(zh).join(loc);
  });
  if (code === "en" || code === "ja" || code === "ko") {
    s = s
      .replace(/：/g, ": ")
      .replace(/；/g, "; ")
      .replace(/、/g, ", ")
      .replace(/／/g, " / ")
      .replace(/（/g, " (")
      .replace(/）/g, ")");
    s = s.replace(/[ \t]{2,}/g, " ").trim();
  }
  return s;
}



function readCookie(name) {
  const parts = ("; " + document.cookie).split("; " + name + "=");
  if (parts.length < 2) return "";
  return decodeURIComponent(parts.pop().split(";").shift() || "");
}

function writeCookie(name, value) {
  document.cookie = name + "=" + encodeURIComponent(value) + ";path=/;max-age=31536000;samesite=lax";
}

function normalizeUiLang(value) {
  const raw = String(value || "").trim().toLowerCase();
  if (raw === "en" || raw === "english") return "en";
  if (raw === "ja" || raw === "jp" || raw.indexOf("日本") >= 0) return "ja";
  if (raw === "ko" || raw === "kr" || raw.indexOf("한국") >= 0 || raw.indexOf("韓") >= 0) return "ko";
  return "zh";
}

/** Map Accept-Language / navigator locale tag → zh|en|ja|ko, or null if unsupported. */
function mapLocaleTagToUiLang(value) {
  const raw = String(value || "").trim().toLowerCase().replace(/_/g, "-");
  if (!raw) return null;
  const primary = raw.split("-")[0];
  if (primary === "zh") return "zh";
  if (primary === "en") return "en";
  if (primary === "ja") return "ja";
  if (primary === "ko") return "ko";
  return null;
}

/** Browser language from navigator.languages (mirrors Accept-Language preference order). */
function detectBrowserUiLang() {
  const candidates = [];
  try {
    if (Array.isArray(navigator.languages)) candidates.push(...navigator.languages);
  } catch (_err) { /* ignore */ }
  try {
    if (navigator.language) candidates.push(navigator.language);
  } catch (_err) { /* ignore */ }
  for (let i = 0; i < candidates.length; i += 1) {
    const mapped = mapLocaleTagToUiLang(candidates[i]);
    if (mapped) return mapped;
  }
  return null;
}

function getLocaleSuggestAck() {
  try {
    return String(localStorage.getItem(UI_LANG_SUGGEST_ACK_KEY) || "").trim().toLowerCase();
  } catch (_err) {
    return "";
  }
}

function setLocaleSuggestAck(lang) {
  const value = String(lang || "").trim().toLowerCase();
  if (!value) return;
  try { localStorage.setItem(UI_LANG_SUGGEST_ACK_KEY, value); } catch (_err) { /* ignore */ }
}

function getUiLang() {
  // Stored preference only. First-visit detect uses soft tip (navigator → /api/config/locale),
  // never force-write preferred_lang / LS from detection alone.
  return normalizeUiLang(localStorage.getItem(UI_LANG_KEY) || readCookie(UI_LANG_KEY) || "zh");
}

function setUiLang(lang) {
  const value = normalizeUiLang(lang);
  try { localStorage.setItem(UI_LANG_KEY, value); } catch (_err) { /* ignore */ }
  writeCookie(UI_LANG_KEY, value);
  const htmlLang = { zh: "zh-Hant", en: "en", ja: "ja", ko: "ko" }[value] || "zh-Hant";
  document.documentElement.lang = htmlLang;
  return value;
}

function uiTextForLang(lang, key) {
  const pack = UI_I18N[lang] || UI_I18N.zh;
  return pack[key] || UI_I18N.zh[key] || key;
}

function hideLocaleSuggestTips() {
  document.querySelectorAll(".js-locale-suggest").forEach((el) => {
    el.classList.add("hidden");
  });
}

function renderLocaleSuggestTip(suggested) {
  const label = UI_LANG_LABELS[suggested] || suggested;
  // Tip copy in the suggested language so the visitor can read the offer.
  const msg = uiTextForLang(suggested, "localeSuggest").replace(/\{lang\}/g, label);
  const switchLabel = uiTextForLang(suggested, "localeSuggestSwitch").replace(/\{lang\}/g, label);
  const keepLabel = uiTextForLang(suggested, "localeSuggestKeep");
  document.querySelectorAll(".js-locale-suggest").forEach((box) => {
    const msgEl = box.querySelector(".locale-suggest-msg");
    const switchBtn = box.querySelector(".locale-suggest-switch");
    const keepBtn = box.querySelector(".locale-suggest-keep");
    if (msgEl) msgEl.textContent = msg;
    if (switchBtn) {
      switchBtn.textContent = switchLabel;
      switchBtn.dataset.suggested = suggested;
    }
    if (keepBtn) {
      keepBtn.textContent = keepLabel;
      keepBtn.dataset.suggested = suggested;
    }
    box.classList.remove("hidden");
  });
}

function maybeShowLocaleSuggest() {
  const boxes = document.querySelectorAll(".js-locale-suggest");
  if (!boxes.length) return;
  const detected = detectBrowserUiLang();
  if (detected) {
    const current = getUiLang();
    if (detected === current || getLocaleSuggestAck() === detected) {
      hideLocaleSuggestTips();
      return;
    }
    renderLocaleSuggestTip(detected);
    return;
  }
  // Navigator unsupported → soft-check /api/config/locale (CF-IPCountry) without force-write.
  hideLocaleSuggestTips();
  if (typeof api !== "function") return;
  api("/api/config/locale")
    .then((data) => {
      const suggested = mapLocaleTagToUiLang(data && (data.suggested || data.detected));
      if (!suggested) return;
      const current = getUiLang();
      if (suggested === current || getLocaleSuggestAck() === suggested) return;
      renderLocaleSuggestTip(suggested);
    })
    .catch(() => {});
}

function bindLocaleSuggestTips(onChange) {
  document.querySelectorAll(".js-locale-suggest").forEach((box) => {
    if (box.dataset.bound === "1") return;
    box.dataset.bound = "1";
    const switchBtn = box.querySelector(".locale-suggest-switch");
    const keepBtn = box.querySelector(".locale-suggest-keep");
    if (switchBtn) {
      switchBtn.addEventListener("click", (e) => {
        e.preventDefault();
        const suggested = switchBtn.dataset.suggested || detectBrowserUiLang();
        if (!suggested) return;
        setLocaleSuggestAck(suggested);
        const lang = setUiLang(suggested);
        document.querySelectorAll(".js-ui-lang, #ui-lang").forEach((sel) => {
          if (sel) sel.value = lang;
        });
        applyUiLangChrome();
        syncPreferredLangToServer(lang);
        hideLocaleSuggestTips();
        if (typeof onChange === "function") onChange(lang);
      });
    }
    if (keepBtn) {
      keepBtn.addEventListener("click", (e) => {
        e.preventDefault();
        const suggested = keepBtn.dataset.suggested || detectBrowserUiLang();
        if (suggested) setLocaleSuggestAck(suggested);
        hideLocaleSuggestTips();
      });
    }
  });
  maybeShowLocaleSuggest();
}

function uiText(key) {
  const pack = UI_I18N[getUiLang()] || UI_I18N.zh;
  return pack[key] || UI_I18N.zh[key] || key;
}

function applyUiLangChrome() {
  const lang = setUiLang(getUiLang());
  document.querySelectorAll(".js-ui-lang").forEach((select) => {
    if (select.value !== lang) select.value = lang;
  });
  const select = document.getElementById("ui-lang");
  if (select && select.value !== lang) select.value = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (!key) return;
    const text = uiText(key);
    if (el.tagName === "TITLE") {
      document.title = text;
      return;
    }
    el.textContent = text;
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (key) el.placeholder = uiText(key);
  });
  document.querySelectorAll("[data-i18n-alt]").forEach((el) => {
    const key = el.getAttribute("data-i18n-alt");
    if (key) el.alt = uiText(key);
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    const key = el.getAttribute("data-i18n-title");
    if (key) el.title = uiText(key);
  });
  const pageTitle = document.querySelector("title[data-i18n]");
  if (pageTitle) document.title = uiText(pageTitle.getAttribute("data-i18n"));
  const langLabel = document.getElementById("lang-label");
  if (langLabel) langLabel.textContent = uiText("langLabel");
  document.querySelectorAll(".js-lang-label").forEach((el) => {
    el.textContent = uiText("langLabel");
  });
  const sub = document.getElementById("home-sub");
  if (sub) sub.textContent = uiText("homeSub");
  const heading = document.getElementById("recipe-heading");
  if (heading) heading.textContent = uiText("recipeHeading");
  const note = document.getElementById("recipe-note");
  if (note) {
    const recipeNoteText = uiText("recipeNote");
    note.textContent = recipeNoteText;
    note.classList.toggle("hidden", !String(recipeNoteText || "").trim());
  }
  const bodyAdvice = document.getElementById("recipe-body-advice");
  if (bodyAdvice) bodyAdvice.textContent = uiText("recipeBodyAdvice");
  const countryLabel = document.getElementById("recipe-country-label");
  if (countryLabel) countryLabel.textContent = uiText("country");
  const recipeLabel = document.getElementById("recipe-name-label");
  if (recipeLabel) recipeLabel.textContent = uiText("recipe");
  const countryInput = document.getElementById("recipe-country");
  if (countryInput) countryInput.placeholder = uiText("pickCountry");
  const recipeInput = document.getElementById("recipe-name");
  if (recipeInput) recipeInput.placeholder = uiText("pickRecipe");
  const mealHeading = document.getElementById("meal-calendar-heading");
  if (mealHeading) mealHeading.textContent = uiText("mealCalendarHeading");
  const mealNote = document.getElementById("meal-calendar-note");
  if (mealNote) mealNote.textContent = uiText("mealCalendarNote");
  const mealSlotLabel = document.getElementById("meal-slot-label");
  if (mealSlotLabel) mealSlotLabel.textContent = uiText("mealSlot");
  const mealServingsLabel = document.getElementById("meal-servings-label");
  if (mealServingsLabel) mealServingsLabel.textContent = uiText("mealServings");
  const mealAddBtn = document.getElementById("meal-add-btn");
  if (mealAddBtn) {
    mealAddBtn.textContent = (typeof mealEditId !== "undefined" && mealEditId != null)
      ? uiText("mealSaveEdit")
      : uiText("mealAdd");
  }
  const mealCancelEditBtn = document.getElementById("meal-cancel-edit-btn");
  if (mealCancelEditBtn) mealCancelEditBtn.textContent = uiText("mealCancelEdit");
  const mealDateLabel = document.getElementById("meal-date-label");
  if (mealDateLabel) mealDateLabel.textContent = uiText("mealDate");
  const mealChartEmpty = document.getElementById("meal-chart-empty");
  if (mealChartEmpty) mealChartEmpty.textContent = uiText("mealChartEmpty");
  const mealStepsHeading = document.getElementById("meal-steps-heading");
  if (mealStepsHeading) mealStepsHeading.textContent = uiText("mealStepsHeading");
  const mealStepsManualLabel = document.getElementById("meal-steps-manual-label");
  if (mealStepsManualLabel) mealStepsManualLabel.textContent = uiText("mealStepsManualLabel");
  const mealStepsSaveBtn = document.getElementById("meal-steps-save-btn");
  if (mealStepsSaveBtn) mealStepsSaveBtn.textContent = uiText("mealStepsSave");
  const mealSlot = document.getElementById("meal-slot");
  if (mealSlot) {
    const map = {
      "早餐": "mealBreakfast",
      "午餐": "mealLunch",
      "晚餐": "mealDinner",
      "點心": "mealSnack",
      "餐點": "mealCustom",
    };
    Array.from(mealSlot.options).forEach((opt) => {
      const key = map[opt.value];
      if (key) opt.textContent = uiText(key);
    });
  }
  // BMI line follows UI lang (過重／參考／建議體重 → en/ja/ko).
  const bmiLive = document.getElementById("bmi-live");
  const heightEl = document.getElementById("height");
  const weightEl = document.getElementById("weight");
  if (bmiLive && heightEl && weightEl) {
    bmiLive.textContent = formatBmiDisplay(heightEl.value, weightEl.value, lang);
  }
  if (heightEl && weightEl && typeof refreshOrganMapWeightOverlay === "function") {
    refreshOrganMapWeightOverlay(heightEl.value, weightEl.value, lang);
  }
  // Let pages refresh dynamic blocks (score cards, charts) after lang chrome.
  if (typeof window !== "undefined" && typeof window.__onUiLangChrome === "function") {
    try { window.__onUiLangChrome(lang); } catch (_err) { /* ignore */ }
  }
}

function syncPreferredLangToServer(lang) {
  if (typeof api !== "function") return;
  api("/api/profile", {
    method: "POST",
    body: formBody({ preferred_lang: lang }),
  }).catch(() => {});
}

function bindUiLang(onChange) {
  const selects = Array.from(document.querySelectorAll(".js-ui-lang, #ui-lang"));
  const unique = [];
  const seen = new Set();
  selects.forEach((el) => {
    if (!el || seen.has(el)) return;
    seen.add(el);
    unique.push(el);
  });
  unique.forEach((select) => {
    if (select.dataset.bound === "1") return;
    select.dataset.bound = "1";
    select.addEventListener("change", () => {
      const lang = setUiLang(select.value);
      unique.forEach((other) => {
        if (other !== select) other.value = lang;
      });
      // Manual switcher choice counts as acknowledging the current browser locale tip.
      const detected = detectBrowserUiLang();
      if (detected) setLocaleSuggestAck(detected);
      applyUiLangChrome();
      syncPreferredLangToServer(lang);
      hideLocaleSuggestTips();
      loadHealthFlagOptions(lang).then(() => fillHealthFlags(document, window.__healthingUser || {}));
      if (typeof onChange === "function") onChange(lang);
    });
  });
  applyUiLangChrome();
  bindLocaleSuggestTips((lang) => {
    loadHealthFlagOptions(lang).then(() => fillHealthFlags(document, window.__healthingUser || {}));
    if (typeof onChange === "function") onChange(lang);
  });
}

function applyPreferredLangFromUser(user) {
  if (!user || !user.preferred_lang) return;
  const lang = normalizeUiLang(user.preferred_lang);
  if (lang && lang !== getUiLang()) {
    setUiLang(lang);
    applyUiLangChrome();
  }
}

function compactPatternLabel(label) {
  const text = String(label || "");
  if (!text || text === "健康" || text === "未定" || text === "待觀察" || text === "色差基準") return "";
  if (text.indexOf("濕") >= 0) return "濕";
  if (text.indexOf("虛") >= 0 && text.indexOf("熱") >= 0) return "虛熱";
  if (text.indexOf("實") >= 0 && text.indexOf("熱") >= 0) return "實熱";
  if (text.indexOf("虛") >= 0 && text.indexOf("寒") >= 0) return "虛寒";
  if (text.indexOf("實") >= 0 && text.indexOf("寒") >= 0) return "實寒";
  return "";
}

function bindBmiInputs(heightInput, weightInput, outputEl) {
  if (!heightInput || !weightInput || !outputEl) return () => {};
  const update = () => {
    outputEl.textContent = formatBmiDisplay(heightInput.value, weightInput.value);
  };
  heightInput.addEventListener("input", update);
  weightInput.addEventListener("input", update);
  update();
  return update;
}
