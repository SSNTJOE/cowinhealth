"""One row per reading. MySQL catalog_deviations is live; deviation.xls is backup view."""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

import xlwt

from .config import ROOT
from .health_flags import canonicalize_condition_label, user_conditions
from .mst import mst_from_face_result

logger = logging.getLogger(__name__)

DB_PATH = ROOT / "deviation.db"
XLS_PATH = ROOT / "deviation.xls"
XLS_ROW_LIMIT = 65000
# Same edge as analysis.NORMAL_DELTA_E: inside this ΔE the color is still in spec.
NORMAL_DELTA_E = 3.0
_LOCK = threading.Lock()

FACE_IDS = tuple(range(1, 13))
TONGUE_ZONES = (
    ("top", "舌上"),
    ("center", "舌中"),
    ("bottom", "舌下"),
    ("left", "舌左"),
    ("right", "舌右"),
)
GENDER_LABELS = {"female": "女", "male": "男", "other": "其他"}
# Quiet people (no disease / discomfort) floor at 4; 4–7 is outside-spec without severe gate.
QUIET_LOW = 4.0
QUIET_HIGH = 7.0
# Below this for quiet cohorts should not happen under the gated 1–3 rule.
SEVERE_HIGH = 3.0

# MST chart age bands (user correction 2026-12-18). Under 10 excluded from series.
CHART_AGE_TEEN = "青少年"
CHART_AGE_ADULT = "成年人"
CHART_AGE_SENIOR = "老年"
CHART_AGE_BANDS = (CHART_AGE_TEEN, CHART_AGE_ADULT, CHART_AGE_SENIOR)

# Exact special-disease chart series (same as app checkboxes; anticoagulant omitted).
CHART_DISEASE_NONE = "無特殊疾病"
CHART_DISEASE_TYPES = (
    "糖尿病",
    "中風",
    "痛風",
    "腎臟病",
    "肝病",
    "高血壓",
    "心臟病",
    "肺病",
    "胃病",
    CHART_DISEASE_NONE,
)
CHART_DISEASE_SET = frozenset(CHART_DISEASE_TYPES)

# Similar-peer context thresholds (documented in notes).
SIMILAR_CCT_DELTA_K = 400.0
SIMILAR_BRIGHTNESS_GAIN_DELTA = 0.15
# Need ≥2 similar peers (same MST×gender×age + CCT/brightness) to leave 樣本不足.
PEER_MIN_N = 2
# 「差不大」→ 符合；「差很大」→ 不符合 (vs similar-peer mean_all).
MATCH_SCORE_DELTA_MAX = 1.5
MISMATCH_SCORE_DELTA_MIN = 2.5

MATCH_OK = "符合"
MATCH_BAD = "不符合"
MATCH_SPARSE = "樣本不足"

# Core teaching sheet + MST chart fields (Excel SoT for designer aggregates only).
HEADER = (
    ["年齡", "性別", "特殊疾病與不舒服"]
    + [f"臉色{cell_id}" for cell_id in FACE_IDS]
    + [f"{label}質／苔" for _zone_id, label in TONGUE_ZONES]
    + [
        "檢測時間",
        "年齡區塊",
        "臉色均分",
        "舌色均分",
        "舌苔均分",
        "三者均分",
        "學習標記",
        "MST",
        "圖表年齡帶",
        "特殊疾病類型",
        "符合標記",
        "CCT",
        "亮度增益",
        "同儕數",
        "同儕均分",
        "分數差",
        "臉色判斷",
        "舌色判斷",
        "舌苔判斷",
    ]
)

MST_XLS_TAIL_KEYS = (
    "mst",
    "chart_age_band",
    "disease_types",
    "match_bucket",
    "cct",
    "brightness_gain",
    "peer_n",
    "peer_mean_all",
    "score_delta",
    "judgment_face",
    "judgment_tongue",
    "judgment_coat",
)

SQLITE_EXTRA_COLUMNS = (
    ("mst", "INTEGER"),
    ("cct", "REAL"),
    ("brightness_gain", "REAL"),
    ("chart_age_band", "TEXT"),
    ("disease_types", "TEXT"),
    ("match_bucket", "TEXT"),
    ("peer_n", "INTEGER"),
    ("peer_mean_all", "REAL"),
    ("score_delta", "REAL"),
    ("judgment_face", "TEXT"),
    ("judgment_tongue", "TEXT"),
    ("judgment_coat", "TEXT"),
)


def age_band(age: int | None) -> str:
    if age is None or age < 0:
        return "未填"
    decade = min(int(age) // 10, 8)
    if decade >= 8:
        return "80+"
    start = decade * 10
    return f"{start}-{start + 9}"


def chart_age_band(age: int | None) -> str | None:
    """青少年 10–19 / 成年人 20–64 / 老年 ≥65. Under 10 → None (exclude from chart series)."""
    if age is None:
        return None
    try:
        years = int(age)
    except (TypeError, ValueError):
        return None
    if years < 10:
        return None
    if years <= 19:
        return CHART_AGE_TEEN
    if years <= 64:
        return CHART_AGE_ADULT
    return CHART_AGE_SENIOR


def chart_disease_types(profile: dict[str, Any] | None) -> list[str]:
    """Map profile diseases onto the nine chart buckets; skip anticoagulant / unknown."""
    out: list[str] = []
    for raw in user_conditions(profile):
        canon = canonicalize_condition_label(str(raw or ""))
        if canon in CHART_DISEASE_SET and canon not in out:
            out.append(canon)
    return out


def _judgment_family(text: str | None) -> str:
    blob = str(text or "")
    for token in ("實熱", "實寒", "虛熱", "虛寒", "健康", "基本色", "接近基本色", "待觀察"):
        if token in blob:
            if token in ("基本色", "接近基本色"):
                return "健康"
            return token
    return "未定"


def _face_judgment(result: dict[str, Any]) -> str:
    face = result.get("face_grid") if isinstance(result.get("face_grid"), dict) else {}
    complexion = face.get("complexion") if isinstance(face.get("complexion"), dict) else {}
    return _judgment_family(
        complexion.get("bias") or complexion.get("pattern") or complexion.get("interpretation")
    )


def _tongue_judgments(result: dict[str, Any]) -> tuple[str, str]:
    tongue = result.get("tongue_grid") if isinstance(result.get("tongue_grid"), dict) else {}
    body = tongue.get("body") if isinstance(tongue.get("body"), dict) else {}
    coat = tongue.get("coating") if isinstance(tongue.get("coating"), dict) else {}
    if not body:
        bian = tongue.get("bianzheng") if isinstance(tongue.get("bianzheng"), dict) else {}
        body = {"bias": bian.get("body_bias") or bian.get("body")}
    return (
        _judgment_family(body.get("bias") or body.get("meaning")),
        _judgment_family(coat.get("bias") or coat.get("meaning")),
    )


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 1)


def _face_by_id(result: dict[str, Any]) -> dict[int, dict[str, Any]]:
    cells = ((result.get("face_grid") or {}).get("cells")) or []
    found: dict[int, dict[str, Any]] = {}
    for cell in cells:
        try:
            found[int(cell.get("id"))] = cell
        except (TypeError, ValueError):
            continue
    return found


def _tongue_by_id(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    zones = ((result.get("tongue_grid") or {}).get("zones")) or []
    return {str(zone.get("id")): zone for zone in zones if zone.get("id")}


def _complaint(profile: dict[str, Any] | None, symptoms: str, discomfort: str) -> str:
    diseases = "、".join(user_conditions(profile))
    uneasy = "、".join(part.strip() for part in (discomfort, symptoms) if part and part.strip())
    parts: list[str] = []
    if diseases:
        parts.append("特殊疾病：" + diseases)
    if uneasy:
        parts.append("不舒服：" + uneasy)
    return "；".join(parts) if parts else "無"


def _mark(complaint: str, mean_score: float | None) -> str:
    if complaint != "無":
        return "有不適，不列入無病參考"
    if mean_score is None:
        return "缺測"
    if mean_score <= SEVERE_HIGH:
        return "重症"
    if QUIET_LOW <= mean_score <= QUIET_HIGH:
        return "符合無病參考"
    if mean_score > QUIET_HIGH:
        return "高於無病參考"
    return "低於無病參考"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS deviations (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          user_id TEXT,
          recorded_at TEXT NOT NULL,
          age INTEGER,
          age_band TEXT NOT NULL,
          gender TEXT NOT NULL,
          complaint TEXT NOT NULL,
          face_de TEXT NOT NULL,
          face_score TEXT NOT NULL,
          tongue_body_de TEXT NOT NULL,
          tongue_body_score TEXT NOT NULL,
          tongue_coat_de TEXT NOT NULL,
          tongue_coat_score TEXT NOT NULL,
          mean_face REAL,
          mean_body REAL,
          mean_coat REAL,
          mean_all REAL,
          learning_mark TEXT NOT NULL,
          mst INTEGER,
          cct REAL,
          brightness_gain REAL,
          chart_age_band TEXT,
          disease_types TEXT,
          match_bucket TEXT,
          peer_n INTEGER,
          peer_mean_all REAL,
          score_delta REAL,
          judgment_face TEXT,
          judgment_tongue TEXT,
          judgment_coat TEXT
        )
        """
    )
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(deviations)").fetchall()
    }
    for name, ddl in SQLITE_EXTRA_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE deviations ADD COLUMN {name} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_age_sex ON deviations(age_band, gender)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_dev_mst_match ON deviations(mst, match_bucket, chart_age_band)"
    )
    return conn


def _peers_similar(row: dict[str, Any], peer: dict[str, Any]) -> bool:
    if row.get("mst") is None or peer.get("mst") is None:
        return False
    if int(row["mst"]) != int(peer["mst"]):
        return False
    if (row.get("gender") or "") != (peer.get("gender") or ""):
        return False
    if (row.get("chart_age_band") or "") != (peer.get("chart_age_band") or ""):
        return False
    if not row.get("chart_age_band"):
        return False
    try:
        cct_a = float(row["cct"]) if row.get("cct") is not None else None
        cct_b = float(peer["cct"]) if peer.get("cct") is not None else None
        if cct_a is None or cct_b is None or abs(cct_a - cct_b) > SIMILAR_CCT_DELTA_K:
            return False
    except (TypeError, ValueError):
        return False
    try:
        g_a = float(row["brightness_gain"]) if row.get("brightness_gain") is not None else None
        g_b = float(peer["brightness_gain"]) if peer.get("brightness_gain") is not None else None
        if g_a is None or g_b is None or abs(g_a - g_b) > SIMILAR_BRIGHTNESS_GAIN_DELTA:
            return False
    except (TypeError, ValueError):
        return False
    diseases_a = set((row.get("disease_types") or "").split(",")) - {""}
    diseases_b = set((peer.get("disease_types") or "").split(",")) - {""}
    if not diseases_a and not diseases_b:
        return True
    return bool(diseases_a & diseases_b)


def _fetch_peer_candidates(
    conn: sqlite3.Connection | None,
    row: dict[str, Any],
    *,
    limit: int = 400,
) -> list[dict[str, Any]]:
    """Prefer MySQL catalog; fall back to local SQLite mirror."""
    mst = row.get("mst")
    gender = row.get("gender")
    band = row.get("chart_age_band")
    if mst is None or not gender or not band:
        return []
    try:
        from .shared_catalog import fetch_mst_peer_candidates

        return fetch_mst_peer_candidates(
            mst=int(mst),
            gender=str(gender),
            chart_age_band=str(band),
            limit=limit,
        )
    except Exception:
        logger.debug("MySQL peer fetch failed; using SQLite", exc_info=True)
    if conn is None:
        return []
    rows = conn.execute(
        """
        SELECT mst, cct, brightness_gain, chart_age_band, gender, disease_types,
               mean_all, judgment_face, judgment_tongue, judgment_coat
        FROM deviations
        WHERE mst = ? AND gender = ? AND chart_age_band = ?
        ORDER BY id DESC LIMIT ?
        """,
        (int(mst), str(gender), str(band), int(limit)),
    ).fetchall()
    return [dict(item) for item in rows]


def classify_match_bucket(
    row: dict[str, Any],
    peers: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare this reading to similar CCT/brightness/MST/gender/age/disease peers."""
    similar = [peer for peer in peers if _peers_similar(row, peer)]
    means = [
        float(peer["mean_all"])
        for peer in similar
        if peer.get("mean_all") is not None
    ]
    peer_n = len(means)
    peer_mean = round(sum(means) / peer_n, 1) if peer_n else None
    score = row.get("mean_all")
    score_delta = None
    if score is not None and peer_mean is not None:
        score_delta = round(abs(float(score) - float(peer_mean)), 1)

    families = []
    for peer in similar:
        fam = peer.get("judgment_face") or peer.get("judgment_tongue") or peer.get("judgment_coat")
        if fam and fam != "未定":
            families.append(str(fam))
    majority = Counter(families).most_common(1)[0][0] if families else None
    self_family = (
        row.get("judgment_face")
        if row.get("judgment_face") not in (None, "未定")
        else row.get("judgment_tongue")
        if row.get("judgment_tongue") not in (None, "未定")
        else row.get("judgment_coat")
    )
    family_ok = True
    if majority and self_family and self_family != "未定":
        family_ok = str(self_family) == str(majority)

    if peer_n < PEER_MIN_N or score_delta is None:
        bucket = MATCH_SPARSE
    elif score_delta <= MATCH_SCORE_DELTA_MAX and family_ok:
        bucket = MATCH_OK
    elif score_delta >= MISMATCH_SCORE_DELTA_MIN or not family_ok:
        bucket = MATCH_BAD
    else:
        bucket = MATCH_SPARSE

    return {
        "match_bucket": bucket,
        "peer_n": peer_n,
        "peer_mean_all": peer_mean,
        "score_delta": score_delta,
    }


def _dump(values: list[float | None]) -> str:
    return ",".join("" if value is None else f"{value:.1f}" for value in values)


def _load(text: str, width: int) -> list[float | None]:
    loaded: list[float | None] = []
    for part in (text or "").split(",")[:width]:
        if part == "":
            loaded.append(None)
        else:
            loaded.append(float(part))
    return loaded + [None] * (width - len(loaded))


def build_deviation_row(
    profile: dict[str, Any] | None,
    result: dict[str, Any],
    symptoms: str = "",
    discomfort: str = "",
    recorded_at: datetime | None = None,
) -> dict[str, Any]:
    profile = profile or {}
    when = recorded_at or datetime.now()
    try:
        age = int(profile["age"]) if profile.get("age") is not None else None
    except (TypeError, ValueError):
        age = None
    if age is None and profile.get("birth_year"):
        try:
            age = when.year - int(profile["birth_year"])
        except (TypeError, ValueError):
            age = None
    gender = GENDER_LABELS.get(str(profile.get("gender") or "").strip().lower(), "未填")
    complaint = _complaint(profile, symptoms, discomfort)
    face = _face_by_id(result)
    tongue = _tongue_by_id(result)
    face_de: list[float | None] = []
    face_score: list[float | None] = []
    for cell_id in FACE_IDS:
        cell = face.get(cell_id) or {}
        face_de.append(_number(cell.get("delta_e")))
        face_score.append(_number(cell.get("health_score")))
    body_de: list[float | None] = []
    body_score: list[float | None] = []
    coat_de: list[float | None] = []
    coat_score: list[float | None] = []
    for zone_id, _label in TONGUE_ZONES:
        zone = tongue.get(zone_id) or {}
        body_de.append(_number(zone.get("delta_e")))
        body_score.append(_number(zone.get("health_score")))
        coat_de.append(_number(zone.get("coat_delta_e")))
        coat_score.append(_number(zone.get("coat_health_score")))
    mean_face = _mean([value for value in face_score if value is not None])
    mean_body = _mean([value for value in body_score if value is not None])
    mean_coat = _mean([value for value in coat_score if value is not None])
    mean_all = _mean([value for value in (mean_face, mean_body, mean_coat) if value is not None])
    j_face = _face_judgment(result)
    j_tongue, j_coat = _tongue_judgments(result)
    diseases = chart_disease_types(profile)
    cct = result.get("color_temperature_k")
    try:
        cct_f = float(cct) if cct is not None and cct != "" else None
    except (TypeError, ValueError):
        cct_f = None
    gain = result.get("brightness_gain")
    try:
        gain_f = float(gain) if gain is not None and gain != "" else None
    except (TypeError, ValueError):
        gain_f = None
    mst = result.get("mst")
    if mst is None:
        mst = mst_from_face_result(result)
    try:
        mst_i = int(mst) if mst is not None else None
    except (TypeError, ValueError):
        mst_i = None
    if mst_i is not None and not (1 <= mst_i <= 10):
        mst_i = None
    return {
        "recorded_at": when.strftime("%Y-%m-%d %H:%M:%S"),
        "age": age,
        "age_band": age_band(age),
        "gender": gender,
        "complaint": complaint,
        "face_de": face_de,
        "face_score": face_score,
        "tongue_body_de": body_de,
        "tongue_body_score": body_score,
        "tongue_coat_de": coat_de,
        "tongue_coat_score": coat_score,
        "mean_face": mean_face,
        "mean_body": mean_body,
        "mean_coat": mean_coat,
        "mean_all": mean_all,
        "learning_mark": _mark(complaint, mean_all),
        "mst": mst_i,
        "cct": cct_f,
        "brightness_gain": gain_f,
        "chart_age_band": chart_age_band(age),
        "disease_types": ",".join(diseases),
        "match_bucket": MATCH_SPARSE,
        "peer_n": 0,
        "peer_mean_all": None,
        "score_delta": None,
        "judgment_face": j_face,
        "judgment_tongue": j_tongue,
        "judgment_coat": j_coat,
    }


def _insert(conn: sqlite3.Connection, user_id: str, row: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO deviations (
          user_id, recorded_at, age, age_band, gender, complaint,
          face_de, face_score, tongue_body_de, tongue_body_score,
          tongue_coat_de, tongue_coat_score,
          mean_face, mean_body, mean_coat, mean_all, learning_mark,
          mst, cct, brightness_gain, chart_age_band, disease_types,
          match_bucket, peer_n, peer_mean_all, score_delta,
          judgment_face, judgment_tongue, judgment_coat
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            row["recorded_at"],
            row["age"],
            row["age_band"],
            row["gender"],
            row["complaint"],
            _dump(row["face_de"]),
            _dump(row["face_score"]),
            _dump(row["tongue_body_de"]),
            _dump(row["tongue_body_score"]),
            _dump(row["tongue_coat_de"]),
            _dump(row["tongue_coat_score"]),
            row["mean_face"],
            row["mean_body"],
            row["mean_coat"],
            row["mean_all"],
            row["learning_mark"],
            row.get("mst"),
            row.get("cct"),
            row.get("brightness_gain"),
            row.get("chart_age_band"),
            row.get("disease_types") or "",
            row.get("match_bucket") or MATCH_SPARSE,
            row.get("peer_n") or 0,
            row.get("peer_mean_all"),
            row.get("score_delta"),
            row.get("judgment_face") or "",
            row.get("judgment_tongue") or "",
            row.get("judgment_coat") or "",
        ),
    )


def _cohorts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT age_band, gender,
               COUNT(*) AS n_all,
               SUM(CASE WHEN complaint = '無' THEN 1 ELSE 0 END) AS n_quiet,
               AVG(CASE WHEN complaint = '無' THEN mean_face END) AS face_mean,
               AVG(CASE WHEN complaint = '無' THEN mean_body END) AS body_mean,
               AVG(CASE WHEN complaint = '無' THEN mean_coat END) AS coat_mean,
               AVG(CASE WHEN complaint = '無' THEN mean_all END) AS all_mean
        FROM deviations
        GROUP BY age_band, gender
        ORDER BY age_band, gender
        """
    ).fetchall()
    cohorts: list[dict[str, Any]] = []
    for item in rows:
        mean_all = None if item["all_mean"] is None else round(float(item["all_mean"]), 1)
        n_quiet = int(item["n_quiet"] or 0)
        if n_quiet < 5:
            verdict = "樣本不足"
        elif mean_all is None:
            verdict = "缺測"
        elif mean_all <= SEVERE_HIGH:
            verdict = "無病者均分落在1–3，視為重症，這個年齡性別的判讀偏嚴"
        elif mean_all < QUIET_LOW:
            verdict = "無病者均分低於4，異常偏低"
        elif mean_all <= QUIET_HIGH:
            verdict = "無病者均分在4–7，符合規格外一般色差參考"
        else:
            verdict = "無病者均分在8–10健康帶"
        cohorts.append(
            {
                "age_band": item["age_band"],
                "gender": item["gender"],
                "n_all": int(item["n_all"]),
                "n_quiet": n_quiet,
                "face_mean": None if item["face_mean"] is None else round(float(item["face_mean"]), 1),
                "body_mean": None if item["body_mean"] is None else round(float(item["body_mean"]), 1),
                "coat_mean": None if item["coat_mean"] is None else round(float(item["coat_mean"]), 1),
                "all_mean": mean_all,
                "verdict": verdict,
            }
        )
    return cohorts


def _font(color: str) -> xlwt.XFStyle:
    style = xlwt.XFStyle()
    font = xlwt.Font()
    font.colour_index = xlwt.Style.colour_map[color]
    style.font = font
    return style


_GREEN = None
_RED = None
_PLAIN = None


def _styles() -> tuple[xlwt.XFStyle, xlwt.XFStyle, xlwt.XFStyle]:
    global _GREEN, _RED, _PLAIN
    if _GREEN is None:
        _GREEN = _font("green")
        _RED = _font("red")
        _PLAIN = xlwt.XFStyle()
    return _GREEN, _RED, _PLAIN


def _delta_style(value: float | None, green: xlwt.XFStyle, red: xlwt.XFStyle, plain: xlwt.XFStyle) -> xlwt.XFStyle:
    if value is None:
        return plain
    return green if value <= NORMAL_DELTA_E else red


def _write_pair(sheet: xlwt.Worksheet, row_index: int, col: int, body: float | None, coat: float | None) -> None:
    green, red, plain = _styles()
    present = [value for value in (body, coat) if value is not None]
    if not present:
        sheet.write(row_index, col, "", plain)
        return
    text = "／".join(
        part
        for part in (
            "" if body is None else f"質{body:.1f}",
            "" if coat is None else f"苔{coat:.1f}",
        )
        if part
    )
    style = green if all(value <= NORMAL_DELTA_E for value in present) else red
    sheet.write(row_index, col, text, style)


def export_workbook(conn: sqlite3.Connection) -> None:
    rows = conn.execute(
        "SELECT * FROM deviations ORDER BY id DESC LIMIT ?",
        (XLS_ROW_LIMIT,),
    ).fetchall()
    rows = list(reversed(rows))
    book = xlwt.Workbook(encoding="utf-8")
    sheet = book.add_sheet("檢測差異")
    green, red, plain = _styles()
    for col, title in enumerate(HEADER):
        sheet.write(0, col, title, plain)
        sheet.col(col).width = 256 * (22 if col >= 2 else 14)
    for row_index, item in enumerate(rows, start=1):
        face_de = _load(item["face_de"], 12)
        body_de = _load(item["tongue_body_de"], 5)
        coat_de = _load(item["tongue_coat_de"], 5)
        values = [
            "" if item["age"] is None else int(item["age"]),
            item["gender"],
            item["complaint"],
        ]
        for col, value in enumerate(values):
            sheet.write(row_index, col, value, plain)
        for offset, value in enumerate(face_de):
            style = _delta_style(value, green, red, plain)
            if value is None:
                sheet.write(row_index, 3 + offset, "", style)
            else:
                sheet.write(row_index, 3 + offset, value, style)
        for offset, (body, coat) in enumerate(zip(body_de, coat_de)):
            _write_pair(sheet, row_index, 15 + offset, body, coat)
        tail = [
            item["recorded_at"],
            item["age_band"],
            item["mean_face"],
            item["mean_body"],
            item["mean_coat"],
            item["mean_all"],
            item["learning_mark"],
        ]
        for offset, value in enumerate(tail):
            sheet.write(row_index, 20 + offset, "" if value is None else value, plain)
        for offset, key in enumerate(MST_XLS_TAIL_KEYS):
            try:
                value = item[key]
            except (KeyError, IndexError, TypeError):
                value = None
            sheet.write(row_index, 27 + offset, "" if value is None else value, plain)
    learning = book.add_sheet("年齡性別學習")
    note = (
        "差異值是與教學正常色的ΔE。ΔE在3以內為綠色，超過為紅色。"
        "沒有特殊疾病、也沒有不舒服的人，臉色、舌色、舌苔平均健康分應在4到7（規格外一般色差；健康帶為8–10）；"
        "平均1到3視為重症（不應在無嚴重門時出現）。"
        "同一年齡區塊、同一性別累積至少5次無不適紀錄後，用這個範圍核對判讀偏鬆或偏嚴。"
        "MST／圖表年齡帶／特殊疾病類型／符合標記等欄僅供設計師聚合（青少年10–19、成年人20–64、老年≥65；未滿10不進三組）。"
        "完整每次紀錄在 deviation.db／MySQL catalog_deviations；本表只顯示最近65000列。"
    )
    learning.write_merge(0, 0, 0, 8, note, plain)
    learning_header = ["年齡區塊", "性別", "全部次數", "無不適次數", "臉色均分", "舌色均分", "舌苔均分", "三者均分", "對照"]
    for col, title in enumerate(learning_header):
        learning.write(1, col, title, plain)
        learning.col(col).width = 256 * (18 if col < 8 else 42)
    for row_index, cohort in enumerate(_cohorts(conn), start=2):
        learning.write(row_index, 0, cohort["age_band"], plain)
        learning.write(row_index, 1, cohort["gender"], plain)
        learning.write(row_index, 2, cohort["n_all"], plain)
        learning.write(row_index, 3, cohort["n_quiet"], plain)
        learning.write(row_index, 4, "" if cohort["face_mean"] is None else cohort["face_mean"], plain)
        learning.write(row_index, 5, "" if cohort["body_mean"] is None else cohort["body_mean"], plain)
        learning.write(row_index, 6, "" if cohort["coat_mean"] is None else cohort["coat_mean"], plain)
        learning.write(row_index, 7, "" if cohort["all_mean"] is None else cohort["all_mean"], plain)
        learning.write(row_index, 8, cohort["verdict"], plain)
    temporary = XLS_PATH.with_name("deviation.xls.new")
    book.save(str(temporary))
    os.replace(temporary, XLS_PATH)


def record_deviation(
    user_id: str,
    profile: dict[str, Any] | None,
    result: dict[str, Any],
    symptoms: str = "",
    discomfort: str = "",
) -> None:
    row = build_deviation_row(profile, result, symptoms, discomfort)
    with _LOCK:
        peers: list[dict[str, Any]] = []
        sqlite_conn: sqlite3.Connection | None = None
        try:
            sqlite_conn = _connect()
            peers = _fetch_peer_candidates(sqlite_conn, row)
        except Exception:
            logger.debug("peer candidate prefetch failed", exc_info=True)
        match = classify_match_bucket(row, peers)
        row.update(match)

        mysql_ok = False
        try:
            from .shared_catalog import best_effort_export, insert_deviation

            insert_deviation(user_id, row)
            mysql_ok = True
            best_effort_export("deviation")
        except Exception:
            logger.exception("檢測差異寫入 MySQL 失敗，改寫本地 deviation.db")
        if mysql_ok:
            # Keep local SQLite mirror for offline tools.
            try:
                conn = sqlite_conn or _connect()
                try:
                    _insert(conn, user_id, row)
                    conn.commit()
                finally:
                    conn.close()
                    sqlite_conn = None
            except Exception:
                logger.warning("deviation.db 鏡像寫入失敗", exc_info=True)
            return
        conn = sqlite_conn or _connect()
        try:
            _insert(conn, user_id, row)
            conn.commit()
            try:
                export_workbook(conn)
            except OSError:
                logger.warning("deviation.xls 正在被開啟，這次先寫入 deviation.db")
        finally:
            conn.close()


def series_key(gender: str, chart_age: str, disease: str) -> str:
    return f"{gender}·{chart_age}·{disease}"


def _chart_disease_list(disease_types: str | None) -> list[str]:
    parts = [
        part
        for part in str(disease_types or "").split(",")
        if part and part in CHART_DISEASE_SET and part != CHART_DISEASE_NONE
    ]
    # Healthy / no special disease still needs a series bar (ssnt.joe etc.).
    return parts or [CHART_DISEASE_NONE]


def aggregate_mst_chart_counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build designer chart payload: per MST × (符合|不符合|樣本不足) → series counts."""
    # charts[mst][bucket][series_key] = count
    charts: dict[int, dict[str, dict[str, int]]] = {
        mst: {
            MATCH_OK: defaultdict(int),
            MATCH_BAD: defaultdict(int),
            MATCH_SPARSE: defaultdict(int),
        }
        for mst in range(1, 11)
    }
    totals = {MATCH_OK: 0, MATCH_BAD: 0, MATCH_SPARSE: 0}
    for item in rows:
        try:
            mst = int(item.get("mst"))
        except (TypeError, ValueError):
            continue
        if mst < 1 or mst > 10:
            continue
        bucket = str(item.get("match_bucket") or MATCH_SPARSE)
        if bucket not in (MATCH_OK, MATCH_BAD, MATCH_SPARSE):
            bucket = MATCH_SPARSE
        totals[bucket] += 1
        gender = str(item.get("gender") or "")
        if gender not in ("男", "女"):
            continue
        band = str(item.get("chart_age_band") or "")
        if band not in CHART_AGE_BANDS:
            continue
        for disease in _chart_disease_list(item.get("disease_types")):
            key = series_key(gender, band, disease)
            charts[mst][bucket][key] += 1

    out_mst: dict[str, Any] = {}
    for mst in range(1, 11):
        out_mst[str(mst)] = {
            MATCH_OK: dict(sorted(charts[mst][MATCH_OK].items())),
            MATCH_BAD: dict(sorted(charts[mst][MATCH_BAD].items())),
            MATCH_SPARSE: dict(sorted(charts[mst][MATCH_SPARSE].items())),
        }
    return {
        "mst": out_mst,
        "series_template": {
            "genders": ["男", "女"],
            "age_bands": list(CHART_AGE_BANDS),
            "diseases": list(CHART_DISEASE_TYPES),
        },
        "thresholds": {
            "similar_cct_delta_k": SIMILAR_CCT_DELTA_K,
            "similar_brightness_gain_delta": SIMILAR_BRIGHTNESS_GAIN_DELTA,
            "peer_min_n": PEER_MIN_N,
            "match_score_delta_max": MATCH_SCORE_DELTA_MAX,
            "mismatch_score_delta_min": MISMATCH_SCORE_DELTA_MIN,
            "chart_age_bands": {
                CHART_AGE_TEEN: "10–19",
                CHART_AGE_ADULT: "20–64",
                CHART_AGE_SENIOR: "≥65",
                "exclude": "<10",
            },
            "diseases": list(CHART_DISEASE_TYPES),
        },
        "totals": totals,
    }


def fetch_latest_same_day_mst(user_id: str) -> int | None:
    """
    Latest MST 1–10 for this user recorded today (server local date).
    Reads catalog_deviations first (silent MST store), then local deviation.db.
    """
    uid = str(user_id or "").strip()
    if not uid:
        return None
    today = datetime.now().strftime("%Y-%m-%d")

    def _norm(raw) -> int | None:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return None
        return value if 1 <= value <= 10 else None

    try:
        from .shared_catalog import _connect as mysql_connect

        conn = mysql_connect()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT mst FROM catalog_deviations
                    WHERE user_id = %s
                      AND mst IS NOT NULL
                      AND mst BETWEEN 1 AND 10
                      AND LEFT(recorded_at, 10) = %s
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    (uid, today),
                )
                row = cur.fetchone()
                if row:
                    hit = _norm(row.get("mst") if isinstance(row, dict) else row[0])
                    if hit is not None:
                        return hit
        finally:
            conn.close()
    except Exception:
        logger.debug("catalog_deviations same-day MST lookup failed", exc_info=True)

    try:
        with _LOCK:
            conn = _connect()
            try:
                cur = conn.execute(
                    """
                    SELECT mst FROM deviations
                    WHERE user_id = ?
                      AND mst IS NOT NULL
                      AND mst BETWEEN 1 AND 10
                      AND substr(recorded_at, 1, 10) = ?
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    (uid, today),
                )
                row = cur.fetchone()
                if row:
                    return _norm(row["mst"] if isinstance(row, sqlite3.Row) else row[0])
            finally:
                conn.close()
    except Exception:
        logger.debug("deviation.db same-day MST lookup failed", exc_info=True)
    return None


def backfill_mst_from_health_records(*, limit: int = 200) -> int:
    """
    Fill catalog_deviations.mst from same-user face_grid Lab when older rows
    were written before silent MST landed. One join batch (not N+1).
    """
    import json as _json

    from .mst import classify_mst_lab

    try:
        from .shared_catalog import _connect as mysql_connect
    except Exception:
        return 0
    updated = 0
    conn = mysql_connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT d.id AS dev_id, d.age, d.complaint, d.disease_types, d.chart_age_band,
                       h.face_grid_json
                FROM catalog_deviations d
                INNER JOIN health_records h
                  ON h.user_id = d.user_id
                 AND h.face_grid_json IS NOT NULL AND h.face_grid_json <> ''
                 AND ABS(TIMESTAMPDIFF(SECOND, h.record_date, d.recorded_at)) <= 180
                WHERE d.mst IS NULL
                ORDER BY d.id DESC
                LIMIT %s
                """,
                (int(limit),),
            )
            rows = list(cur.fetchall() or [])
            seen: set[int] = set()
            for row in rows:
                dev_id = int(row["dev_id"])
                if dev_id in seen:
                    continue
                seen.add(dev_id)
                try:
                    grid = _json.loads(row.get("face_grid_json") or "")
                except (TypeError, ValueError, _json.JSONDecodeError):
                    continue
                if not isinstance(grid, dict):
                    continue
                complexion = grid.get("complexion") if isinstance(grid.get("complexion"), dict) else {}
                lab = complexion.get("lab") if isinstance(complexion.get("lab"), dict) else None
                mst = classify_mst_lab(lab)
                if mst is None:
                    continue
                band = row.get("chart_age_band") or chart_age_band(row.get("age"))
                diseases = row.get("disease_types") or ""
                if not diseases:
                    diseases = ",".join(
                        part
                        for part in CHART_DISEASE_TYPES
                        if part != CHART_DISEASE_NONE
                        and part in str(row.get("complaint") or "")
                    )
                cur.execute(
                    """
                    UPDATE catalog_deviations
                    SET mst = %s,
                        chart_age_band = COALESCE(NULLIF(chart_age_band, ''), %s),
                        disease_types = COALESCE(NULLIF(disease_types, ''), %s)
                    WHERE id = %s AND mst IS NULL
                    """,
                    (int(mst), band, diseases, dev_id),
                )
                if cur.rowcount:
                    updated += 1
        conn.commit()
    finally:
        conn.close()
    return updated


def reclassify_mst_match_buckets(*, limit: int = 400) -> int:
    """Re-run 符合／不符合／樣本不足 against the current peer pool (in-memory peers)."""
    try:
        from .shared_catalog import _connect as mysql_connect
    except Exception:
        return 0
    # Load peer pool once, then classify locally (avoids N MySQL peer queries).
    conn = mysql_connect()
    updated = 0
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, mst, cct, brightness_gain, chart_age_band, gender, disease_types,
                       mean_all, judgment_face, judgment_tongue, judgment_coat
                FROM catalog_deviations
                WHERE mst IS NOT NULL
                ORDER BY id DESC
                LIMIT %s
                """,
                (int(limit),),
            )
            rows = [dict(item) for item in (cur.fetchall() or [])]
            cur.execute(
                """
                SELECT mst, cct, brightness_gain, chart_age_band, gender, disease_types,
                       mean_all, judgment_face, judgment_tongue, judgment_coat
                FROM catalog_deviations
                WHERE mst IS NOT NULL
                ORDER BY id DESC
                LIMIT %s
                """,
                (int(max(limit * 5, 800)),),
            )
            peer_pool = [dict(item) for item in (cur.fetchall() or [])]
            for row in rows:
                peers = [
                    peer
                    for peer in peer_pool
                    if peer.get("mst") == row.get("mst")
                    and peer.get("gender") == row.get("gender")
                    and peer.get("chart_age_band") == row.get("chart_age_band")
                    and not (
                        peer.get("cct") == row.get("cct")
                        and peer.get("mean_all") == row.get("mean_all")
                        and peer.get("brightness_gain") == row.get("brightness_gain")
                    )
                ]
                match = classify_match_bucket(row, peers)
                cur.execute(
                    """
                    UPDATE catalog_deviations
                    SET match_bucket = %s, peer_n = %s, peer_mean_all = %s, score_delta = %s
                    WHERE id = %s
                    """,
                    (
                        match["match_bucket"],
                        match["peer_n"],
                        match["peer_mean_all"],
                        match["score_delta"],
                        row["id"],
                    ),
                )
                updated += 1
        conn.commit()
    finally:
        conn.close()
    return updated


def fetch_mst_chart_payload() -> dict[str, Any]:
    try:
        # Fast path: aggregate only. Run backfill/reclassify via tools/_heal_mst_deviations.py
        # (or tip deploy) so chart GETs never stall on Railway RTT.
        from .shared_catalog import fetch_mst_deviation_rows

        rows = fetch_mst_deviation_rows()
        if rows:
            return aggregate_mst_chart_counts(rows)
    except Exception:
        logger.exception("MySQL MST chart aggregate failed; falling back to SQLite")
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT mst, match_bucket, gender, chart_age_band, disease_types
            FROM deviations
            WHERE mst IS NOT NULL
            """
        ).fetchall()
        return aggregate_mst_chart_counts([dict(item) for item in rows])
    finally:
        conn.close()
