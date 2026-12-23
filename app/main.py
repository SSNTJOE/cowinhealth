from __future__ import annotations

import asyncio
import base64
import logging
import json
import random
import re
from datetime import datetime
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, SignatureExpired, TimestampSigner
from pymysql.err import IntegrityError
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from .advice import build_advice, enrich_stored_advice
from .affiliate import router as affiliate_router
from .analysis import analyze_session, rewrite_face_statement_payload
from .config import COOKIE_NAME, ROOT, SECRET_KEY
from .db import connect, init_schema
from .deviation import fetch_latest_same_day_mst, record_deviation
from .mst import mst_from_face_result
from .health_flags import (
    CONDITION_SET,
    CONDITION_OPTIONS,
    allergy_option_set,
    allergy_options,
    canonicalize_allergy_label,
    dumps_labels,
    history_summary,
    parse_label_list,
    user_allergies,
    user_conditions,
)
from .nutrient_targets import lookup_targets
from .recipe_ensure import ensure_recipe
from .recipes import (
    HEALTH_FILTER_REJECT_NOTE,
    TEACHING_DISCLAIMER,
    filter_recipes,
    find_recipes_by_name,
    recipe_blocked_by_health,
    split_csv,
    usable_countries,
)
from .security import (
    assert_allowed_columns,
    assert_allowed_table,
    hash_password,
    issue_captcha,
    needs_rehash,
    reject_bot_or_captcha,
    verify_password,
)
from .syndrome import ORGAN_KEYS, ORGAN_META, PATTERN_KEYS, omit_uterus_judgment, overlay_from_pattern_label
from .trend import build_trend, iso_time
from . import user_activity, user_meals

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"
MEDIA_ALIASES = {
    "boy-body.pgn": "boy-body.png",
    "girl-body.pgn": "girl-body.png",
    "week-hot.png": "weak-hot.png",
    "week-hot.pgn": "weak-hot.png",
    "week-cold.png": "weak-cold.png",
    "week-cold.pgn": "weak-cold.png",
    "strong-hot.pgn": "strong-hot.png",
    "strong-cold.pgn": "strong-cold.png",
    "weak-hot.pgn": "weak-hot.png",
    "weak-cold.pgn": "weak-cold.png",
    "moisture.png": "mositure.png",
    "mositure.png": "mositure.png",
}
signer = TimestampSigner(SECRET_KEY)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Login/register stay strict; captcha must be looser — App auto-refreshes on
# launch, 套用, 換一張圖, and after every failed auth. Sharing 5/minute with
# login made phones hit HTTP 429 and show a blank captcha (cannot log in).
AUTH_RATE_LIMIT = "5/minute"
CAPTCHA_RATE_LIMIT = "60/minute"

limiter = Limiter(key_func=get_remote_address, default_limits=[])
app = FastAPI(title="Health-ing")
app.state.limiter = limiter


def _auth_rate_limit_handler(request: Request, exc: RateLimitExceeded):
    """Chinese 429 detail; distinguish captcha refresh vs login/register."""
    del exc
    path = request.url.path if request else ""
    if path.rstrip("/").endswith("/api/captcha"):
        detail = "驗證碼請求過於頻繁，請稍候再按「換一張圖」"
    else:
        detail = "嘗試次數過多，請稍後再試（帳號／密碼，不是驗證碼）"
    return JSONResponse(status_code=429, content={"detail": detail})


app.add_exception_handler(RateLimitExceeded, _auth_rate_limit_handler)
app.add_middleware(
    CORSMiddleware,
    # LAN phone/browser origins vary by ipconfig IPv4; regex covers local + RFC1918.
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(affiliate_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def startup():
    init_schema()
    try:
        from .shared_catalog import seed_from_excel_if_empty

        seed_from_excel_if_empty()
    except Exception:
        logger.exception("startup catalog seed failed")
    try:
        from .affiliate import seed_demo_affiliate_rows
        from .shared_catalog import invalidate_foods_mysql_cache, invalidate_recipe_mysql_cache

        seed_demo_affiliate_rows()
        invalidate_recipe_mysql_cache()
        invalidate_foods_mysql_cache()
    except Exception:
        logger.exception("startup affiliate seed failed")
    # Warm foods + a few country slices off the request path (first App country pick).
    try:
        import threading

        from .recipes import warm_recipe_catalog

        threading.Thread(
            target=warm_recipe_catalog,
            name="warm-recipe-catalog",
            daemon=True,
        ).start()
    except Exception:
        logger.exception("startup recipe catalog warm failed")


GENDER_VALUES = {"female", "male", "other"}
GENDER_ALIASES = {
    "female": "female",
    "f": "female",
    "girl": "female",
    "woman": "female",
    "女": "female",
    "女生": "female",
    "male": "male",
    "m": "male",
    "boy": "male",
    "man": "male",
    "男": "male",
    "男生": "male",
    "other": "other",
    "其他": "other",
}


def allocate_user_id(cur) -> str:
    for _ in range(30):
        user_id = f"user_{random.randint(100000, 999999)}"
        cur.execute("SELECT user_id FROM users WHERE user_id = %s", (user_id,))
        if cur.fetchone() is None:
            return user_id
    raise HTTPException(status_code=500, detail="無法產生匿名 ID")


def parse_nickname(nickname: str) -> str:
    name = (nickname or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="請填寫暱稱")
    if len(name) > 64:
        raise HTTPException(status_code=400, detail="暱稱太長")
    return name


def parse_birth_year(value: int | str) -> int:
    try:
        year = int(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="出生年不正確") from exc
    this_year = datetime.now().year
    if year < 1900 or year > this_year:
        raise HTTPException(status_code=400, detail="出生年不正確")
    if this_year - year > 120:
        raise HTTPException(status_code=400, detail="出生年不正確")
    return year


def parse_gender(gender: str) -> str:
    raw = (gender or "").strip()
    value = GENDER_ALIASES.get(raw) or GENDER_ALIASES.get(raw.lower())
    if value not in GENDER_VALUES:
        raise HTTPException(status_code=400, detail="請選擇性別")
    return value


def age_from_birth_year(birth_year: int) -> int:
    return datetime.now().year - birth_year


def is_profile_complete(user: dict) -> bool:
    return bool(user.get("nickname") and user.get("birth_year") and user.get("gender"))


def _positive_float(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def compute_bmi(height, weight) -> float | None:
    height_cm = _positive_float(height)
    weight_kg = _positive_float(weight)
    if height_cm is None or weight_kg is None:
        return None
    meters = height_cm / 100.0
    return round(weight_kg / (meters * meters), 1)


def bmi_category_tw(bmi: float | None) -> str | None:
    if bmi is None:
        return None
    if bmi < 18.5:
        return "過輕"
    if bmi < 24:
        return "健康體重"
    if bmi < 27:
        return "過重"
    if bmi < 30:
        return "輕度肥胖"
    if bmi < 35:
        return "中度肥胖"
    return "重度肥胖"


def healthy_weight_range(height) -> str | None:
    height_cm = _positive_float(height)
    if height_cm is None:
        return None
    h2 = (height_cm * height_cm) / 10000.0
    min_kg = round(18.5 * h2, 1)
    exclusive_kg = 24 * h2
    max_kg = round(int(exclusive_kg * 10 + 1e-8) / 10 - 0.1, 1)
    if min_kg <= 0 or max_kg < min_kg:
        return None
    return f"{min_kg:.1f}–{max_kg:.1f} kg"


def serialize_user(user: dict, include_email: bool = False) -> dict:
    height = float(user["height"]) if user.get("height") is not None else None
    weight = float(user["weight"]) if user.get("weight") is not None else None
    bmi = compute_bmi(height, weight)
    public = {
        "user_id": user.get("user_id"),
        "nickname": user.get("nickname"),
        "birth_year": user.get("birth_year"),
        "age": int(user["age"]) if user.get("age") is not None else None,
        "gender": user.get("gender"),
        "height": height,
        "weight": weight,
        "bmi": bmi,
        "bmi_category": bmi_category_tw(bmi),
        "healthy_bmi_range": "18.5–23.9" if _positive_float(height) else None,
        "healthy_weight_range": healthy_weight_range(height),
        "medical_history": user.get("medical_history"),
        "conditions": user_conditions(user),
        "allergies": user_allergies(user),
        "allergy_options": list(allergy_options()),
        "preferred_lang": (user.get("preferred_lang") or "").strip().lower() or None,
        "profile_complete": is_profile_complete(user),
    }
    if include_email:
        public["email"] = user.get("email")
    return public


def set_session(response: Response, user_id: str) -> str:
    token = signer.sign(user_id.encode("utf-8")).decode("utf-8")
    response.set_cookie(
        COOKIE_NAME,
        token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 14,
    )
    return token


def current_user_id(request: Request) -> str | None:
    header = request.headers.get("Authorization") or ""
    token = None
    if header.lower().startswith("bearer "):
        token = header.split(" ", 1)[1].strip()
    if not token:
        token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        return signer.unsign(token, max_age=60 * 60 * 24 * 14).decode("utf-8")
    except (BadSignature, SignatureExpired):
        return None


def require_user(request: Request) -> str:
    user_id = current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="請先登入")
    return user_id


DESIGNER_EMAIL = "cowin.parts@gmail.com"


def require_designer(request: Request) -> str:
    """Same gate as tip/App DesignerAccess: logged-in cowin.parts@gmail.com only."""
    user_id = require_user(request)
    user = fetch_user(user_id) or {}
    email = str(user.get("email") or "").strip().lower()
    if email != DESIGNER_EMAIL:
        raise HTTPException(status_code=403, detail="僅設計師帳號可用")
    return user_id


def fetch_user(user_id: str) -> dict | None:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT user_id, email, nickname, birth_year, height, weight, age, gender,
                       medical_history, conditions_json, allergies_json, complexion_lab_json,
                       lighting_calib_json, preferred_lang
                FROM users WHERE user_id = %s
                """,
                (user_id,),
            )
            return cur.fetchone()
    finally:
        conn.close()


def decode_image(upload: UploadFile | None, image_base64: str | None) -> bytes | None:
    if upload is not None:
        return None  # caller awaits read
    if not image_base64:
        return None
    payload = image_base64.split(",", 1)[-1]
    try:
        return base64.b64decode(payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Base64 圖片無法解析") from exc


def _stored_organ_score(scores: dict, key: str):
    """Persist organ score; 0 = no real source this session (DB columns are NOT NULL)."""
    if isinstance(scores, dict) and key in scores and scores[key] is not None:
        try:
            n = int(scores[key])
        except (TypeError, ValueError):
            n = 0
        # Only 1–10 are real composites; 0 means missing source (same sentinel as male uterus).
        return n if 1 <= n <= 10 else 0
    return 0


def _stored_organ_pattern(patterns: dict, key: str) -> str:
    value = patterns.get(key) if isinstance(patterns, dict) else None
    if value not in (None, ""):
        return value
    if key == "uterus_pattern":
        return "未定"
    raise KeyError(key)


_HEALTH_RECORD_INSERT_COLUMNS = (
    "user_id",
    "record_date",
    "symptoms",
    "discomfort",
    "face_color",
    "lip_color",
    "tongue_body_color",
    "tongue_coat_color",
    *ORGAN_KEYS,
    *PATTERN_KEYS,
    "diet_advice",
    "diet_url",
    "diet_video_url",
    "diet_query",
    "diet_video_query",
    "acupoint_url",
    "acupoint_video_url",
    "acupoint_query",
    "acupoint_video_query",
    "pulse_json",
    "face_grid_json",
    "face_measurements_json",
    "complexion_label",
    "complexion_hex",
    "complexion_hsv_json",
    "tongue_grid_json",
    "tongue_measurements_json",
    "organ_composite_json",
)


def insert_record(user_id: str, result: dict, extra: dict) -> int:
    record_date = datetime.now()
    columns = assert_allowed_columns(
        _HEALTH_RECORD_INSERT_COLUMNS,
        _HEALTH_RECORD_INSERT_COLUMNS,
    )
    colors = result.get("region_colors") or {}
    complexion = result.get("complexion") or {}
    face_grid = result.get("face_grid")
    measurements = (face_grid or {}).get("measurements")
    tongue_grid = result.get("tongue_grid")
    tongue_measurements = (tongue_grid or {}).get("measurements")
    values = [
        user_id,
        record_date,
        extra.get("symptoms"),
        extra.get("discomfort"),
        colors.get("face_color"),
        colors.get("lip_color"),
        colors.get("tongue_body_color"),
        colors.get("tongue_coat_color"),
        *[_stored_organ_score(result["scores"], key) for key in ORGAN_KEYS],
        *[_stored_organ_pattern(result["patterns"], key) for key in PATTERN_KEYS],
        extra.get("diet_advice"),
        extra.get("diet_url"),
        extra.get("diet_video_url"),
        extra.get("diet_query"),
        extra.get("diet_video_query"),
        extra.get("acupoint_url"),
        extra.get("acupoint_video_url"),
        extra.get("acupoint_query"),
        extra.get("acupoint_video_query"),
        extra.get("pulse_json"),
        json.dumps(face_grid, ensure_ascii=False) if face_grid else None,
        json.dumps(measurements, ensure_ascii=False) if measurements else None,
        complexion.get("bias") or extra.get("complexion_label"),
        complexion.get("hex"),
        json.dumps(complexion.get("hsv"), ensure_ascii=False) if complexion.get("hsv") else None,
        json.dumps(tongue_grid, ensure_ascii=False) if tongue_grid else None,
        json.dumps(tongue_measurements, ensure_ascii=False) if tongue_measurements else None,
        json.dumps(result.get("organ_health"), ensure_ascii=False) if result.get("organ_health") else None,
    ]
    conn = connect()
    try:
        with conn.cursor() as cur:
            placeholders = ", ".join(["%s"] * len(columns))
            col_sql = ", ".join(columns)
            cur.execute(
                "INSERT INTO health_records (" + col_sql + ") VALUES (" + placeholders + ")",
                values,
            )
            record_id = cur.lastrowid
            lab = complexion.get("lab")
            if lab:
                payload = dict(lab)
                if complexion.get("S") is not None:
                    payload["S"] = complexion.get("S")
                cur.execute(
                    "UPDATE users SET complexion_lab_json = %s WHERE user_id = %s",
                    (json.dumps(payload, ensure_ascii=False), user_id),
                )
    finally:
        conn.close()
    result["record_id"] = record_id
    result["record_date"] = record_date.isoformat(timespec="seconds")
    result["user_id"] = user_id
    result.update(
        {
            k: extra.get(k)
            for k in (
                "symptoms",
                "discomfort",
                "diet_advice",
                "diet_url",
                "diet_video_url",
                "diet_query",
                "diet_video_query",
                "acupoint_url",
                "acupoint_video_url",
                "acupoint_query",
                "acupoint_video_query",
            )
        }
    )
    return record_id


def _html_page(name: str) -> FileResponse:
    """Serve HTML without caching so ?v= cache-bust on linked assets takes effect."""
    return FileResponse(
        STATIC_DIR / name,
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@app.get("/")
def index():
    return _html_page("index.html")


@app.get("/register")
def register_page():
    return _html_page("register.html")


@app.get("/profile")
def profile_page():
    return _html_page("profile.html")


@app.get("/admin-affiliate")
def admin_affiliate_page():
    return _html_page("admin-affiliate.html")


@app.get("/media/{name}")
def body_image(name: str):
    wanted = MEDIA_ALIASES.get(name, name)
    for candidate in (ROOT / wanted, STATIC_DIR / wanted, ROOT / name, STATIC_DIR / name):
        if candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
    raise HTTPException(status_code=404, detail="找不到圖檔")


@app.get("/api/health")
def health():
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            row = cur.fetchone()
            catalog = {}
            for table in (
                "catalog_recipes",
                "catalog_foods",
                "catalog_daily_nutrient",
                "catalog_deviations",
            ):
                try:
                    safe = assert_allowed_table(table)
                    cur.execute("SELECT COUNT(*) AS c FROM `" + safe + "`")
                    catalog[table] = int((cur.fetchone() or {}).get("c") or 0)
                except Exception:
                    catalog[table] = None
        return {"ok": True, "mysql": row["ok"] == 1, "catalog": catalog}
    finally:
        conn.close()


@app.get("/api/captcha")
@limiter.limit(CAPTCHA_RATE_LIMIT)
def api_captcha(request: Request):
    """Local ImageCaptcha — no third-party API quota."""
    del request  # required by slowapi
    payload = issue_captcha()
    return {
        "captcha_token": payload["captcha_token"],
        "image_base64": payload["image_base64"],
        "mime": payload["mime"],
        "expires_in": int(payload["expires_in"]),
    }


@app.get("/api/backup/status")
def backup_status(request: Request):
    require_user(request)
    from .shared_catalog import table_count

    return {
        "ok": True,
        "source": "mysql",
        "counts": {
            "Recipe.xls": table_count("catalog_recipes"),
            "Foods.xls": table_count("catalog_foods"),
            "daily_nutrient.xlsx": table_count("catalog_daily_nutrient"),
            "deviation.xls": table_count("catalog_deviations"),
        },
        "download": {
            "Recipe.xls": "/api/backup/Recipe.xls",
            "Foods.xls": "/api/backup/Foods.xls",
            "daily_nutrient.xlsx": "/api/backup/daily_nutrient.xlsx",
            "deviation.xls": "/api/backup/deviation.xls",
            "all": "/api/backup/export-all",
        },
        "note": "網站與 App 共用 MySQL；下載可把即時資料備存成 Excel。",
    }


@app.get("/api/backup/{name}")
def backup_download(name: str, request: Request):
    """Export live MySQL catalog rows to Excel for local backup."""
    require_user(request)
    from .shared_catalog import (
        export_daily_xlsx,
        export_deviation_xls,
        export_foods_xls,
        export_recipes_xls,
    )

    mapping = {
        "Recipe.xls": ("Recipe.xls", export_recipes_xls, "application/vnd.ms-excel"),
        "Foods.xls": ("Foods.xls", export_foods_xls, "application/vnd.ms-excel"),
        "daily_nutrient.xlsx": (
            "daily_nutrient.xlsx",
            export_daily_xlsx,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        "deviation.xls": ("deviation.xls", export_deviation_xls, "application/vnd.ms-excel"),
    }
    item = mapping.get(name)
    if not item:
        raise HTTPException(status_code=404, detail="未知備存檔名")
    filename, exporter, media = item
    try:
        path = exporter()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"匯出失敗：{exc}") from exc
    return FileResponse(path, media_type=media, filename=filename)


@app.post("/api/backup/export-all")
def backup_export_all(request: Request):
    """Rewrite local Excel backups from MySQL for the operator machine."""
    require_user(request)
    from .shared_catalog import export_all_backups

    try:
        paths = export_all_backups()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"備存失敗：{exc}") from exc
    return {"ok": True, "files": paths}


@app.get("/api/config/locale")
def api_config_locale(request: Request):
    """Suggest UI lang from query / X-App-Lang / Accept-Language / CF-IPCountry.

    Soft tip only — clients must not force-write preferred_lang from this.
    """
    from .locale import detect_locale_payload

    return detect_locale_payload(request)


@app.get("/api/flags")
def health_flag_options(request: Request, lang: str | None = None):
    """Special-disease + allergen checkbox options localized to UI lang.

    Each option is ``{value, label}`` where ``value`` is the canonical zh token
    stored in profiles, and ``label`` follows ``lang`` (COALESCE MySQL/xls → zh).
    """
    from .health_labels import flags_payload, sync_health_labels_from_xls
    from .locale import resolve_ui_lang

    try:
        sync_health_labels_from_xls(force=False)
    except Exception:
        logger.exception("health label sync before /api/flags failed")
    code = resolve_ui_lang(request, lang)
    return flags_payload(code)


def latest_record_judgment(user_id: str) -> tuple[dict[str, int], dict[str, str]]:
    columns = assert_allowed_columns([*ORGAN_KEYS, *PATTERN_KEYS], [*ORGAN_KEYS, *PATTERN_KEYS])
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT "
                + ", ".join(columns)
                + """
                FROM health_records
                WHERE user_id = %s
                ORDER BY record_date DESC
                LIMIT 1
                """,
                (user_id,),
            )
            row = cur.fetchone() or {}
    finally:
        conn.close()
    scores: dict[str, int] = {}
    for key in ORGAN_KEYS:
        raw = row.get(key)
        if raw is None or raw == "":
            continue
        try:
            n = int(raw)
        except (TypeError, ValueError):
            continue
        if n < 1:
            continue
        scores[key] = n
    patterns = {key: (row.get(key) or "") for key in PATTERN_KEYS}
    return scores, patterns


def fetch_week_records_for_advice(user_id: str) -> list[dict]:
    """Last 7 days of symptoms/discomfort + color fields for search keyword aggregation."""
    allowed = [
        "symptoms",
        "discomfort",
        "face_color",
        "lip_color",
        "tongue_body_color",
        "tongue_coat_color",
        "complexion_label",
        *PATTERN_KEYS,
    ]
    columns = assert_allowed_columns(allowed, allowed)
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT "
                + ", ".join(columns)
                + """
                FROM health_records
                WHERE user_id = %s
                  AND record_date >= (NOW() - INTERVAL 7 DAY)
                ORDER BY record_date DESC
                LIMIT 21
                """,
                (user_id,),
            )
            rows = cur.fetchall() or []
    finally:
        conn.close()
    return list(rows)


def _parse_json_dict(raw) -> dict | None:
    if raw is None or raw == "":
        return None
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _is_same_local_day(record_date) -> bool:
    if record_date is None:
        return False
    try:
        if isinstance(record_date, datetime):
            day = record_date.date()
        elif hasattr(record_date, "year") and hasattr(record_date, "month"):
            day = record_date  # datetime.date
        else:
            text = str(record_date).replace("T", " ")[:10]
            day = datetime.strptime(text, "%Y-%m-%d").date()
        return day == datetime.now().date()
    except (TypeError, ValueError):
        return False


def fetch_same_day_feeling(user_id: str) -> dict[str, str]:
    """Latest non-empty 今日感覺／不舒服 for today (scan past blank same-day rows)."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT record_date, symptoms, discomfort
                FROM health_records
                WHERE user_id = %s
                ORDER BY record_date DESC, record_id DESC
                LIMIT 30
                """,
                (user_id,),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    symptoms = ""
    discomfort = ""
    for row in rows or []:
        if not _is_same_local_day(row.get("record_date")):
            break
        if not symptoms:
            text = str(row.get("symptoms") or "").strip()
            if text:
                symptoms = text
        if not discomfort:
            text = str(row.get("discomfort") or "").strip()
            if text:
                discomfort = text
        if symptoms and discomfort:
            break
    return {"symptoms": symptoms, "discomfort": discomfort}


def resolve_day_feeling(
    user_id: str,
    symptoms: str | None,
    discomfort: str | None,
) -> tuple[str, str]:
    """Keep same-day saved feeling unless the client sends new non-empty text."""
    incoming_s = str(symptoms or "").strip()
    incoming_d = str(discomfort or "").strip()
    if incoming_s and incoming_d:
        return incoming_s, incoming_d
    prior = fetch_same_day_feeling(user_id)
    return incoming_s or prior["symptoms"], incoming_d or prior["discomfort"]


def _merge_same_day_modality_context(rows: list[dict]) -> dict:
    """
    Newest-first fill of today's face/tongue/stool/urine/pulse so a later
    face-only (or tongue-only) shot cannot wipe earlier same-day modalities.
    """
    face_grid = None
    tongue_grid = None
    pulse = None
    stool_urine: dict = {}
    day_modalities: dict = {}
    region_colors: dict = {
        "face_color": None,
        "lip_color": None,
        "tongue_body_color": None,
        "tongue_coat_color": None,
    }
    symptoms = None
    discomfort = None
    for row in rows:
        if not _is_same_local_day(row.get("record_date")):
            break
        composite = _parse_json_dict(row.get("organ_composite_json")) or {}
        if face_grid is None:
            face_grid = _parse_json_dict(row.get("face_grid_json"))
        if tongue_grid is None:
            tongue_grid = _parse_json_dict(row.get("tongue_grid_json"))
        if pulse is None:
            pulse = _parse_json_dict(row.get("pulse_json"))
        if symptoms is None:
            text = str(row.get("symptoms") or "").strip()
            if text:
                symptoms = text
        if discomfort is None:
            text = str(row.get("discomfort") or "").strip()
            if text:
                discomfort = text
        for key in region_colors:
            if not region_colors.get(key):
                val = row.get(key)
                if val:
                    region_colors[key] = val
        dm = composite.get("day_modalities") if isinstance(composite.get("day_modalities"), dict) else {}
        for key, block in dm.items():
            if key not in day_modalities and isinstance(block, dict) and block:
                day_modalities[key] = block
        su = composite.get("stool_urine") if isinstance(composite.get("stool_urine"), dict) else {}
        for key in ("stool", "urine", "findings"):
            if key == "findings":
                if not stool_urine.get("findings") and isinstance(su.get("findings"), list):
                    stool_urine["findings"] = list(su["findings"])
                continue
            # Treat null as missing so a wiped face-only row cannot block fill.
            if not isinstance(stool_urine.get(key), dict) and isinstance(su.get(key), dict) and su.get(key):
                stool_urine[key] = su[key]
        # Also recover stool/urine notes nested only under day_modalities.
        for kind in ("stool", "urine"):
            if isinstance(stool_urine.get(kind), dict):
                continue
            block = day_modalities.get(kind) if isinstance(day_modalities.get(kind), dict) else None
            note = block.get("note") if isinstance(block, dict) else None
            if isinstance(note, dict) and note:
                stool_urine[kind] = note
    return {
        "symptoms": symptoms,
        "discomfort": discomfort,
        "face_grid": face_grid,
        "tongue_grid": tongue_grid,
        "pulse": pulse,
        "stool_urine": stool_urine or None,
        "day_modalities": day_modalities or None,
        "region_colors": region_colors,
    }


def _mst_from_record_row(row: dict | None) -> int | None:
    """Silent MST 1–10 from a stored /api/records row (face_grid / day_modalities.face)."""
    if not isinstance(row, dict):
        return None
    return mst_from_face_result(row)


def _mst_from_user_complexion_lab(user_id: str) -> int | None:
    """Fallback MST from users.complexion_lab_json (updated on each face save)."""
    from .mst import classify_mst_lab

    profile = fetch_user(user_id) or {}
    raw = profile.get("complexion_lab_json")
    if not raw:
        return None
    try:
        lab = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return classify_mst_lab(lab if isinstance(lab, dict) else None)


def build_today_judgment_from_records(
    rows: list[dict],
    *,
    user_id: str | None = None,
) -> dict | None:
    """
    Client-facing same-day merge from already-parsed /api/records rows.
    Prefer this over records[0] for 今日檢測總結 / circle panel (designer + normal).
    Includes top-level ``mst`` (1–10) from latest same-day face Lab / deviations
    so designer tip web can restore MST：N after hard refresh without re-shoot.
    """
    same_day: list[dict] = []
    for row in rows or []:
        if not _is_same_local_day(row.get("record_date")):
            break
        same_day.append(row)
    if not same_day:
        return None
    latest = dict(same_day[0])
    region = {
        "face_color": latest.get("face_color"),
        "lip_color": latest.get("lip_color"),
        "tongue_body_color": latest.get("tongue_body_color"),
        "tongue_coat_color": latest.get("tongue_coat_color"),
    }
    health = dict(latest.get("organ_health") or {}) if isinstance(latest.get("organ_health"), dict) else {}
    dm = dict(health.get("day_modalities") or {}) if isinstance(health.get("day_modalities"), dict) else {}
    su = dict(health.get("stool_urine") or {}) if isinstance(health.get("stool_urine"), dict) else {}
    for row in same_day[1:]:
        if not latest.get("tongue_grid") and row.get("tongue_grid"):
            latest["tongue_grid"] = row["tongue_grid"]
        if not latest.get("face_grid") and row.get("face_grid"):
            latest["face_grid"] = row["face_grid"]
        for key in region:
            if not region.get(key) and row.get(key):
                region[key] = row[key]
                latest[key] = row[key]
        row_health = row.get("organ_health") if isinstance(row.get("organ_health"), dict) else {}
        row_dm = row_health.get("day_modalities") if isinstance(row_health.get("day_modalities"), dict) else {}
        for key, block in row_dm.items():
            if key not in dm and isinstance(block, dict) and block:
                dm[key] = block
            elif key == "face" and isinstance(block, dict) and isinstance(dm.get("face"), dict):
                # Keep face color_label from newer row; backfill silent MST/Lab from earlier face.
                face_dm = dm["face"]
                if face_dm.get("mst") is None and block.get("mst") is not None:
                    face_dm["mst"] = block["mst"]
                if not isinstance(face_dm.get("lab"), dict) and isinstance(block.get("lab"), dict):
                    face_dm["lab"] = block["lab"]
        row_su = row_health.get("stool_urine") if isinstance(row_health.get("stool_urine"), dict) else {}
        for key in ("stool", "urine"):
            if not isinstance(su.get(key), dict) and isinstance(row_su.get(key), dict):
                su[key] = row_su[key]
            if not isinstance(latest.get(key), dict) and isinstance(row.get(key), dict):
                latest[key] = row[key]
        if not su.get("findings") and isinstance(row_su.get("findings"), list):
            su["findings"] = list(row_su["findings"])
    for kind in ("stool", "urine"):
        if not isinstance(su.get(kind), dict):
            block = dm.get(kind) if isinstance(dm.get(kind), dict) else None
            note = block.get("note") if isinstance(block, dict) else None
            if isinstance(note, dict):
                su[kind] = note
        if not isinstance(latest.get(kind), dict) and isinstance(su.get(kind), dict):
            latest[kind] = su[kind]
    if dm:
        health["day_modalities"] = dm
    if su:
        from .stool_urine import sanitize_oily_shine_findings

        if isinstance(su.get("findings"), list):
            su["findings"] = sanitize_oily_shine_findings(su["findings"])
        health["stool_urine"] = su
    if isinstance(dm.get("stool"), dict) and isinstance(dm["stool"].get("findings"), list):
        from .stool_urine import sanitize_oily_shine_findings

        dm["stool"] = dict(dm["stool"])
        dm["stool"]["findings"] = sanitize_oily_shine_findings(dm["stool"]["findings"])
        health["day_modalities"] = dm
    latest["organ_health"] = health
    latest["region_colors"] = region
    # Prefer newest same-day face Lab / day_modalities.face.mst;
    # then catalog_deviations; then users.complexion_lab_json.
    mst_value = None
    for row in same_day:
        mst_value = _mst_from_record_row(row)
        if mst_value is not None:
            break
    if mst_value is None:
        mst_value = _mst_from_record_row(latest)
    if mst_value is None and user_id:
        mst_value = fetch_latest_same_day_mst(str(user_id))
    if mst_value is None and user_id:
        mst_value = _mst_from_user_complexion_lab(str(user_id))
    if mst_value is not None:
        latest["mst"] = int(mst_value)
        face_dm = dm.get("face") if isinstance(dm.get("face"), dict) else None
        if face_dm is not None and face_dm.get("mst") is None:
            face_dm["mst"] = int(mst_value)
            health["day_modalities"] = dm
            latest["organ_health"] = health
    else:
        latest.pop("mst", None)
    return latest


def fetch_prior_session_context(user_id: str) -> dict | None:
    """Latest scores/lighting; same-day modalities merged across today's rows."""
    allowed = [
        *ORGAN_KEYS,
        "organ_composite_json",
        "record_date",
        "symptoms",
        "discomfort",
        "face_grid_json",
        "tongue_grid_json",
        "pulse_json",
        "face_color",
        "lip_color",
        "tongue_body_color",
        "tongue_coat_color",
    ]
    columns = assert_allowed_columns(allowed, allowed)
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT "
                + ", ".join(columns)
                + """
                FROM health_records
                WHERE user_id = %s
                ORDER BY record_date DESC, record_id DESC
                LIMIT 40
                """,
                (user_id,),
            )
            rows = list(cur.fetchall() or [])
    finally:
        conn.close()
    if not rows:
        return None
    row = rows[0]
    scores: dict[str, int] = {}
    for key in ORGAN_KEYS:
        raw = row.get(key)
        if raw is None or raw == "":
            continue
        try:
            n = int(raw)
        except (TypeError, ValueError):
            continue
        # 0 = no real source (do not invent / stabilize from sentinel).
        if n < 1:
            continue
        scores[key] = n
    lighting = None
    composite = _parse_json_dict(row.get("organ_composite_json"))
    if composite:
        lighting = composite.get("lighting")
        # Prefer composite scores (only real sources) when present.
        if isinstance(composite.get("scores"), dict):
            from_json: dict[str, int] = {}
            for key, value in composite["scores"].items():
                try:
                    n = int(value)
                except (TypeError, ValueError):
                    continue
                if n >= 1:
                    from_json[key] = n
            if from_json:
                scores = from_json
    same_day = _is_same_local_day(row.get("record_date"))
    out: dict = {
        "scores": scores,
        "lighting": lighting,
        "record_date": row.get("record_date"),
        "same_day": same_day,
    }
    if not same_day:
        if not scores and not lighting:
            return None
        return out
    merged = _merge_same_day_modality_context(rows)
    out.update(merged)
    if not scores and not lighting and not any(
        [
            merged.get("face_grid"),
            merged.get("tongue_grid"),
            merged.get("pulse"),
            merged.get("stool_urine"),
            merged.get("day_modalities"),
        ]
    ):
        return None
    return out


def _json_object(raw: str | None, label: str) -> dict | None:
    if raw is None or not str(raw).strip():
        return None
    text = str(raw).strip()
    if not text.startswith("{"):
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"{label} JSON 不正確") from exc
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail=f"{label} 必須是物件")
    return data


def _is_female(explicit: str | None, profile: dict | None) -> bool:
    if explicit is not None and str(explicit).strip() != "":
        return str(explicit).strip().lower() in {"1", "true", "yes", "female", "f", "女"}
    return (profile or {}).get("gender") == "female"


def _recipe_filter_args(
    request: Request,
    patterns: str | None,
    scores: str | None,
    allergies: str | None,
    conditions: str | None,
    female: str | None,
) -> dict:
    user_id = current_user_id(request)
    profile = fetch_user(user_id) if user_id else None
    allergy_list = split_csv(allergies) if allergies is not None else user_allergies(profile)
    condition_list = split_csv(conditions) if conditions is not None else user_conditions(profile)
    client_scores = _json_object(scores, "scores")
    client_patterns = _json_object(patterns, "patterns")
    if client_scores is not None or client_patterns is not None:
        score_map = client_scores or {}
        pattern_map = {
            str(key): "" if value is None else str(value)
            for key, value in (client_patterns or {}).items()
        }
    elif user_id:
        score_map, pattern_map = latest_record_judgment(user_id)
    else:
        score_map, pattern_map = {}, {}
    return {
        "patterns": pattern_map,
        "scores": score_map,
        "allergies": allergy_list,
        "conditions": condition_list,
        "female": _is_female(female, profile),
    }


@app.get("/api/recipes/countries")
def api_recipe_countries(
    request: Request,
    prefix: str | None = None,
    lang: str = "zh",
    patterns: str | None = None,
    scores: str | None = None,
    allergies: str | None = None,
    conditions: str | None = None,
    female: str | None = None,
    by_body: bool = False,
):
    del lang  # country names stay column 1; lang is accepted so the client can reuse recipe params
    args = _recipe_filter_args(request, patterns, scores, allergies, conditions, female)
    try:
        names = usable_countries(prefix, by_body=by_body, **args)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="找不到 Recipe.xls") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "countries": names,
        "prefix": (prefix or "").strip(),
        "by_body": bool(by_body),
        "disclaimer": TEACHING_DISCLAIMER,
    }


@app.get("/api/foods")
def api_foods(q: str | None = None, limit: int = 50):
    """List catalog foods with affiliate JOIN payload (active links only)."""
    from .shared_catalog import fetch_foods_index

    index = fetch_foods_index() or {}
    needle = (q or "").strip().lower()
    seen: set[str] = set()
    foods: list[dict] = []
    for key, item in index.items():
        zh = str(item.get("name_zh") or "").strip()
        if not zh or zh in seen:
            continue
        # Skip alias keys that point at the same row.
        if key != zh and key in (item.get("name_en"), item.get("name_ja"), item.get("name_ko")):
            continue
        seen.add(zh)
        if needle and needle not in zh.lower() and needle not in str(item.get("name_en") or "").lower():
            continue
        foods.append(
            {
                "id": item.get("_id"),
                "name_zh": zh,
                "name_en": item.get("name_en") or "",
                "name_ja": item.get("name_ja") or "",
                "name_ko": item.get("name_ko") or "",
                "benefit": item.get("benefit") or "",
                "ban": item.get("ban") or "",
                "nutrient": item.get("nutrient") or "",
                "kcal": item.get("kcal"),
                "protein_g": item.get("protein_g"),
                "affiliate_slug": item.get("affiliate_slug") or "",
                "affiliate": item.get("affiliate")
                if isinstance(item.get("affiliate"), dict)
                else None,
            }
        )
        if len(foods) >= max(1, min(int(limit or 50), 200)):
            break
    return {"foods": foods, "count": len(foods)}


@app.get("/api/recipes")
def api_recipes(
    request: Request,
    country: str = "",
    name: str | None = None,
    lang: str | None = None,
    patterns: str | None = None,
    scores: str | None = None,
    allergies: str | None = None,
    conditions: str | None = None,
    female: str | None = None,
    by_body: bool = False,
    limit: int | None = None,
    offset: int = 0,
    fields: str | None = None,
):
    """List recipes for a country (or search by name).

    Pagination: ``limit`` / ``offset`` (default country page = 80 so App dropdowns
    fill before phone timeouts; pass a larger limit or page to load the rest).
    ``fields=list`` returns slim picker rows (id/name) for fast grid paint;
    omit or ``fields=full`` for detail payloads. Long fields COALESCE from
    ``recipe_translations`` when lang ≠ zh.
    """
    from .locale import resolve_ui_lang

    lang = resolve_ui_lang(request, lang)
    args = _recipe_filter_args(request, patterns, scores, allergies, conditions, female)
    allergy_list = args["allergies"]
    condition_list = args["conditions"]
    page_offset = max(0, int(offset or 0))
    # Cap a single page so a buggy client cannot request 20k full payloads.
    if limit is None:
        page_limit = 80 if (country or "").strip() else 40
    else:
        page_limit = max(1, min(int(limit), 500))
    try:
        if (country or "").strip():
            payload = filter_recipes(
                country=country,
                lang=lang,
                by_body=by_body,
                limit=page_limit,
                offset=page_offset,
                fields=fields,
                **args,
            )
        else:
            # No country: search dish name across all countries in Recipe.xls.
            payload = find_recipes_by_name(
                name=name or "",
                lang=lang,
                by_body=by_body,
                limit=page_limit,
                offset=page_offset,
                fields=fields,
                **args,
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="找不到 Recipe.xls") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    payload["allergies"] = allergy_list
    payload["conditions"] = condition_list
    return payload


def _api_recipes_create_or_ensure(
    country: str,
    name: str,
    lang: str | None,
    request: Request | None = None,
    background_tasks: BackgroundTasks | None = None,
    category: str | None = None,
):
    """Find or create a recipe row; country may be blank (lookup / infer / Global).

    On create/update, enqueue non-blocking Qwen translation for the other
    three UI langs (name_* + recipe_translations). Missing API key → skip quietly.

    Also enqueue full-column Recipe/Foods backfill (numeric nutrients, Foods
    元素表, thin-ingredient repair). Queues on create/update, and whenever the
    resolved row still has blank columns (covers prior partial creates).

    After resolve/create, hard-filter against the signed-in user's allergies and
    special diseases (same recipe_excluded rules as /api/recipes) so diet article
    / video candidates are never shown or used when unsafe.

    Optional ``category`` (餐點/點心/飲料) is a user pick for the recipe grid;
    when blank, ensure auto-classifies (default 餐點). Legacy 食品/主食/甜點 map in.
    """
    from .locale import resolve_ui_lang
    from .recipe_column_backfill import schedule_recipe_column_backfill
    from .recipe_translate import schedule_recipe_translate
    from .recipes import normalize_lang

    profile = None
    if request is not None:
        preferred = None
        user_id = current_user_id(request)
        if user_id:
            profile = fetch_user(user_id) or {}
            preferred = profile.get("preferred_lang")
        lang = resolve_ui_lang(request, lang, preferred_lang=preferred)
    else:
        lang = normalize_lang(lang)
    try:
        result = ensure_recipe(
            country=country or "",
            name=name,
            lang=lang,
            category=category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="找不到 Recipe.xls 或 Foods.xls") from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"寫入食譜資料失敗：{exc}") from exc

    if isinstance(result, dict) and result.get("recipe") and profile is not None:
        allergy_list = user_allergies(profile)
        condition_list = user_conditions(profile)
        if allergy_list or condition_list:
            try:
                blocked = recipe_blocked_by_health(
                    result["recipe"],
                    allergies=allergy_list,
                    conditions=condition_list,
                    by_body=False,
                )
            except Exception:
                blocked = False
            if blocked:
                return {
                    "created": False,
                    "updated": False,
                    "rejected": True,
                    "reason": "health_filter",
                    "partial": False,
                    "country_corrected": bool(result.get("country_corrected")),
                    "recipe": None,
                    "foods_added": [],
                    "note": HEALTH_FILTER_REJECT_NOTE,
                    "disclaimer": TEACHING_DISCLAIMER,
                    "allergies": allergy_list,
                    "conditions": condition_list,
                }

    if background_tasks is not None and isinstance(result, dict):
        recipe = result.get("recipe") or {}
        # Names already present on the saved row (wiki / research) are skipped
        # inside translate_recipe_missing_langs — pass source lang only.
        schedule_recipe_translate(
            background_tasks,
            recipe.get("id"),
            lang,
            created=bool(result.get("created")),
            updated=bool(result.get("updated")),
        )
        # Always schedule on create/update; re-queue when any Recipe/Foods column
        # is still incomplete (clients must not short-circuit past this API).
        queued = schedule_recipe_column_backfill(
            background_tasks,
            recipe.get("id"),
            created=bool(result.get("created")),
            updated=bool(result.get("updated")),
            lang=lang,
        )
        result["column_backfill_queued"] = bool(queued)
    elif isinstance(result, dict):
        result["column_backfill_queued"] = False
    return result


@app.post("/api/recipes/ensure")
def api_recipes_ensure(
    request: Request,
    background_tasks: BackgroundTasks,
    country: str = Form(""),
    name: str = Form(...),
    lang: str | None = Form(None),
    category: str | None = Form(None),
):
    return _api_recipes_create_or_ensure(
        country,
        name,
        lang,
        request,
        background_tasks=background_tasks,
        category=category,
    )


@app.post("/api/recipes/create")
def api_recipes_create(
    request: Request,
    background_tasks: BackgroundTasks,
    country: str = Form(""),
    name: str = Form(...),
    lang: str | None = Form(None),
    category: str | None = Form(None),
):
    """Alias of /api/recipes/ensure — country optional; missing rows are researched."""
    return _api_recipes_create_or_ensure(
        country,
        name,
        lang,
        request,
        background_tasks=background_tasks,
        category=category,
    )


@app.get("/api/nutrient-targets")
def api_nutrient_targets(request: Request, age: int | None = None, gender: str | None = None):
    user_id = current_user_id(request)
    user = fetch_user(user_id) if user_id else None
    use_age = age
    use_gender = gender
    if user:
        if use_age is None:
            use_age = user.get("age")
            if use_age is None and user.get("birth_year"):
                use_age = age_from_birth_year(int(user["birth_year"]))
        if not use_gender:
            use_gender = user.get("gender")
    try:
        return lookup_targets(use_age, use_gender)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="找不到 daily_nutrient.xlsx") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/meals/day")
def api_meals_day(request: Request, date: str | None = None, lang: str | None = None):
    user_id = require_user(request)
    user = fetch_user(user_id) or {}
    from .locale import resolve_ui_lang

    ui_lang = resolve_ui_lang(request, lang, preferred_lang=user.get("preferred_lang"))
    try:
        summary = user_meals.day_summary(user_id, user, date, lang=ui_lang)
        return user_activity.attach_activity_to_day(summary, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="找不到 daily_nutrient.xlsx")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/meals/month")
def api_meals_month(request: Request, year: int | None = None, month: int | None = None):
    user_id = require_user(request)
    user = fetch_user(user_id) or {}
    now = datetime.now()
    use_year = int(year or now.year)
    use_month = int(month or now.month)
    try:
        return user_meals.month_overview(user_id, user, use_year, use_month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="找不到 daily_nutrient.xlsx")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/meals/trend")
def api_meals_trend(request: Request, days: int = 90):
    """Nutrient-gap trend history (default 90 days). Calendar month stays on /month."""
    user_id = require_user(request)
    user = fetch_user(user_id) or {}
    try:
        return user_meals.trend_overview(user_id, user, days=days)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="找不到 daily_nutrient.xlsx")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/meals")
async def api_meals_add(request: Request):
    """Add or replace a meal for a slot. Accepts multipart/form or JSON body.
    「餐點」 appends multiple entries; fixed slots replace by default.
    """
    user_id = require_user(request)
    content_type = (request.headers.get("content-type") or "").lower()
    payload: dict = {}
    if "application/json" in content_type:
        body = await request.json()
        if isinstance(body, dict):
            payload = body
    else:
        form = await request.form()
        payload = {key: form.get(key) for key in form.keys()}

    recipe_id = payload.get("recipe_id")
    if recipe_id is None or str(recipe_id).strip() == "":
        raise HTTPException(status_code=400, detail="缺少 recipe_id")
    meal_date = payload.get("meal_date")
    meal_slot = payload.get("meal_slot") or payload.get("meal_type") or payload.get("slot")
    servings_raw = payload.get("servings", 1)
    lang = str(payload.get("lang") or "zh")
    multi = user_meals.slot_allows_multiple(meal_slot)
    if "replace_slot" in payload:
        replace_raw = payload.get("replace_slot")
        if isinstance(replace_raw, str):
            replace_slot = replace_raw.strip().lower() not in {"0", "false", "no", "off"}
        else:
            replace_slot = bool(replace_raw)
    else:
        replace_slot = not multi

    try:
        servings = float(servings_raw)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="份量不正確") from exc

    try:
        meal = user_meals.add_meal(
            user_id,
            recipe_id=recipe_id,
            meal_date=meal_date,
            meal_slot=meal_slot,
            servings=servings,
            lang=lang,
            replace_slot=replace_slot,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        detail = str(exc) or "找不到食譜"
        if "Recipe.xls" in detail or "daily_nutrient" in detail:
            detail = "找不到食譜或營養建議資料檔"
        raise HTTPException(status_code=404, detail=detail) from exc
    user = fetch_user(user_id) or {}
    from .locale import resolve_ui_lang

    ui_lang = resolve_ui_lang(request, lang, preferred_lang=user.get("preferred_lang"))
    summary = user_activity.attach_activity_to_day(
        user_meals.day_summary(user_id, user, meal["meal_date"], lang=ui_lang),
        user_id,
    )
    return {"ok": True, "meal": meal, "day": summary}


@app.patch("/api/meals/{meal_id}")
async def api_meals_update(request: Request, meal_id: int):
    """Edit recipe / slot / servings / date for an existing meal entry."""
    user_id = require_user(request)
    content_type = (request.headers.get("content-type") or "").lower()
    payload: dict = {}
    if "application/json" in content_type:
        body = await request.json()
        if isinstance(body, dict):
            payload = body
    else:
        form = await request.form()
        payload = {key: form.get(key) for key in form.keys()}

    meal_date = payload.get("meal_date")
    meal_slot = payload.get("meal_slot") or payload.get("meal_type") or payload.get("slot")
    recipe_id = payload.get("recipe_id")
    servings_raw = payload.get("servings")
    lang = str(payload.get("lang") or "zh")
    servings = None
    if servings_raw is not None and str(servings_raw).strip() != "":
        try:
            servings = float(servings_raw)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="份量不正確") from exc

    try:
        meal = user_meals.update_meal(
            user_id,
            meal_id,
            recipe_id=recipe_id,
            meal_date=meal_date,
            meal_slot=meal_slot,
            servings=servings,
            lang=lang,
        )
    except ValueError as exc:
        detail = str(exc)
        status = 404 if "找不到這筆飲食紀錄" in detail else 400
        raise HTTPException(status_code=status, detail=detail) from exc
    except FileNotFoundError as exc:
        detail = str(exc) or "找不到食譜"
        if "Recipe.xls" in detail or "daily_nutrient" in detail:
            detail = "找不到食譜或營養建議資料檔"
        raise HTTPException(status_code=404, detail=detail) from exc

    user = fetch_user(user_id) or {}
    from .locale import resolve_ui_lang

    ui_lang = resolve_ui_lang(request, lang, preferred_lang=user.get("preferred_lang"))
    summary = user_activity.attach_activity_to_day(
        user_meals.day_summary(user_id, user, meal["meal_date"], lang=ui_lang),
        user_id,
    )
    return {"ok": True, "meal": meal, "day": summary}


@app.delete("/api/meals/{meal_id}")
def api_meals_delete(request: Request, meal_id: int, date: str | None = None, lang: str | None = None):
    user_id = require_user(request)
    if not user_meals.delete_meal(user_id, meal_id):
        raise HTTPException(status_code=404, detail="找不到這筆飲食紀錄")
    user = fetch_user(user_id) or {}
    from .locale import resolve_ui_lang

    ui_lang = resolve_ui_lang(request, lang, preferred_lang=user.get("preferred_lang"))
    summary = user_activity.attach_activity_to_day(
        user_meals.day_summary(user_id, user, date, lang=ui_lang),
        user_id,
    )
    return {"ok": True, "day": summary}


def _activity_payload_from_request(payload: dict) -> dict:
    steps = payload.get("steps")
    if steps is None:
        steps = payload.get("actual_steps")
    return {
        "date": payload.get("date") or payload.get("activity_date"),
        "steps": steps,
        "burned_kcal": payload.get("burned_kcal"),
        "source": payload.get("source"),
    }


async def _read_json_or_form(request: Request) -> dict:
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        body = await request.json()
        return body if isinstance(body, dict) else {}
    form = await request.form()
    return {key: form.get(key) for key in form.keys()}


@app.get("/api/activity/today")
def api_activity_today_get(request: Request, date: str | None = None):
    """Today's (or date's) meal-based step recommendation + synced phone activity."""
    user_id = require_user(request)
    user = fetch_user(user_id) or {}
    try:
        return user_activity.today_payload(user_id, user, date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="找不到 daily_nutrient.xlsx")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/activity/today")
async def api_activity_today_post(request: Request):
    """Upsert today's steps / burned kcal (Android Health Connect, sensor, or manual)."""
    user_id = require_user(request)
    payload = _activity_payload_from_request(await _read_json_or_form(request))
    if payload.get("steps") is None:
        raise HTTPException(status_code=400, detail="缺少 steps")
    try:
        saved = user_activity.upsert_activity(
            user_id,
            activity_date=payload.get("date"),
            steps=payload["steps"],
            burned_kcal=payload.get("burned_kcal"),
            source=payload.get("source"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = fetch_user(user_id) or {}
    return user_activity.today_payload(user_id, user, saved["date"]) | {
        "ok": True,
        "activity": saved,
    }


@app.post("/api/activity/steps")
async def api_activity_steps(request: Request):
    """Back-compat alias for POST /api/activity/today."""
    user_id = require_user(request)
    payload = _activity_payload_from_request(await _read_json_or_form(request))
    if payload.get("steps") is None:
        raise HTTPException(status_code=400, detail="缺少 actual_steps")
    try:
        saved = user_activity.upsert_activity(
            user_id,
            activity_date=payload.get("date"),
            steps=payload["steps"],
            burned_kcal=payload.get("burned_kcal"),
            source=payload.get("source"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = fetch_user(user_id) or {}
    from .locale import resolve_ui_lang

    ui_lang = resolve_ui_lang(
        request,
        payload.get("lang"),
        preferred_lang=user.get("preferred_lang"),
    )
    day = user_activity.attach_activity_to_day(
        user_meals.day_summary(user_id, user, saved["date"], lang=ui_lang),
        user_id,
    )
    return {"ok": True, "activity": saved, "day": day}


@app.post("/api/register")
@limiter.limit(AUTH_RATE_LIMIT)
def register(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    captcha_token: str = Form(...),
    captcha_answer: str = Form(...),
    website_url: str = Form(""),
):
    del request
    reject_bot_or_captcha(
        website_url=website_url,
        captcha_token=captcha_token,
        captcha_answer=captcha_answer,
    )
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="E-mail 格式不正確")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="密碼至少 6 個字元")

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="此 E-mail 已註冊")
            user_id = allocate_user_id(cur)
            cur.execute(
                """
                INSERT INTO users (user_id, email, password_hash)
                VALUES (%s, %s, %s)
                """,
                (user_id, email, hash_password(password)),
            )
    except HTTPException:
        raise
    except IntegrityError:
        raise HTTPException(status_code=409, detail="此 E-mail 已註冊")
    finally:
        conn.close()

    token = signer.sign(user_id.encode("utf-8")).decode("utf-8")
    payload = JSONResponse(
        {
            "user_id": user_id,
            "token": token,
            "profile_complete": False,
        }
    )
    set_session(payload, user_id)
    return payload


@app.post("/api/login")
@limiter.limit(AUTH_RATE_LIMIT)
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    captcha_token: str = Form(...),
    captcha_answer: str = Form(...),
    website_url: str = Form(""),
):
    del request
    reject_bot_or_captcha(
        website_url=website_url,
        captcha_token=captcha_token,
        captcha_answer=captcha_answer,
    )
    email = email.strip().lower()
    user_id: str | None = None
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT user_id, password_hash FROM users WHERE email = %s",
                (email,),
            )
            row = cur.fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                raise HTTPException(status_code=401, detail="E-mail 或密碼錯誤")
            user_id = row["user_id"]
            # Upgrade legacy pbkdf2 hashes to bcrypt after a successful login.
            if needs_rehash(row["password_hash"]):
                cur.execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s",
                    (hash_password(password), user_id),
                )
    except HTTPException:
        raise
    finally:
        conn.close()

    if not user_id:
        raise HTTPException(status_code=401, detail="E-mail 或密碼錯誤")
    token = signer.sign(user_id.encode("utf-8")).decode("utf-8")
    user = fetch_user(user_id) or {"user_id": user_id}
    payload = JSONResponse(
        {
            "user_id": user_id,
            "token": token,
            "profile_complete": is_profile_complete(user),
        }
    )
    set_session(payload, user_id)
    return payload


@app.post("/api/logout")
def logout():
    payload = JSONResponse({"ok": True})
    payload.delete_cookie(COOKIE_NAME)
    return payload


@app.get("/api/me")
def me(request: Request, include_email: bool = False):
    user_id = current_user_id(request)
    if not user_id:
        return {"logged_in": False}
    user = fetch_user(user_id)
    if not user:
        return {"logged_in": False}
    public = serialize_user(user, include_email=include_email)
    return {
        "logged_in": True,
        "user": public,
        "profile_complete": public["profile_complete"],
    }


@app.get("/api/designer/mst-deviation-charts")
def designer_mst_deviation_charts(request: Request):
    """Designer-only MST 符合／不符合 aggregate counts for tip charts."""
    require_designer(request)
    from .deviation import fetch_mst_chart_payload

    return fetch_mst_chart_payload()


def normalize_preferred_lang(value: str | None) -> str | None:
    raw = str(value or "").strip().lower()
    if raw in {"zh", "en", "ja", "ko"}:
        return raw
    if raw in {"zh-hant", "zh-tw", "zh-cn", "chinese"}:
        return "zh"
    if raw in {"english"}:
        return "en"
    if raw in {"jp", "japanese"}:
        return "ja"
    if raw in {"kr", "korean"}:
        return "ko"
    return None


@app.post("/api/profile")
def update_profile(
    request: Request,
    nickname: str | None = Form(default=None),
    birth_year: int | None = Form(default=None),
    height: float | None = Form(default=None),
    weight: float | None = Form(default=None),
    gender: str | None = Form(default=None),
    medical_history: str | None = Form(default=None),
    conditions_json: str | None = Form(default=None),
    allergies_json: str | None = Form(default=None),
    preferred_lang: str | None = Form(default=None),
):
    user_id = require_user(request)
    current = fetch_user(user_id)
    if not current:
        raise HTTPException(status_code=401, detail="請先登入")

    next_nickname = (
        parse_nickname(nickname)
        if nickname is not None and str(nickname).strip()
        else current.get("nickname")
    )
    next_birth = parse_birth_year(birth_year) if birth_year is not None else current.get("birth_year")
    next_gender = parse_gender(gender) if gender else current.get("gender")
    next_age = age_from_birth_year(next_birth) if next_birth else current.get("age")
    next_height = height if height is not None else current.get("height")
    next_weight = weight if weight is not None else current.get("weight")
    if preferred_lang is not None and str(preferred_lang).strip():
        next_lang = normalize_preferred_lang(preferred_lang)
        if next_lang is None:
            raise HTTPException(status_code=400, detail="preferred_lang 必須是 zh/en/ja/ko")
    else:
        next_lang = normalize_preferred_lang(current.get("preferred_lang")) or current.get("preferred_lang")
    if conditions_json is not None:
        next_conditions = parse_label_list(
            conditions_json, CONDITION_SET, CONDITION_OPTIONS, "conditions_json"
        )
    else:
        next_conditions = user_conditions(current)
    if allergies_json is not None:
        next_allergies = parse_label_list(
            allergies_json,
            allergy_option_set(),
            allergy_options(),
            "allergies_json",
            canonicalize=canonicalize_allergy_label,
        )
    else:
        next_allergies = user_allergies(current)
    if conditions_json is not None or allergies_json is not None:
        next_history = history_summary(next_conditions, next_allergies)
    elif medical_history is not None:
        next_history = medical_history
    else:
        next_history = current.get("medical_history")

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET nickname = %s, birth_year = %s, height = %s, weight = %s,
                    age = %s, gender = %s, medical_history = %s,
                    conditions_json = %s, allergies_json = %s, preferred_lang = %s
                WHERE user_id = %s
                """,
                (
                    next_nickname,
                    next_birth,
                    next_height,
                    next_weight,
                    next_age,
                    next_gender,
                    next_history,
                    dumps_labels(next_conditions),
                    dumps_labels(next_allergies),
                    next_lang,
                    user_id,
                ),
            )
    finally:
        conn.close()
    user = fetch_user(user_id) or {}
    public = serialize_user(user, include_email=True)
    return {"ok": True, "user": public, "profile_complete": public["profile_complete"]}


@app.post("/api/change-password")
@limiter.limit(AUTH_RATE_LIMIT)
def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    new_password_confirm: str = Form(...),
):
    """Require current password; set a new bcrypt hash in MySQL for this session user."""
    user_id = require_user(request)
    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="密碼至少 6 個字元")
    if new_password != new_password_confirm:
        raise HTTPException(status_code=400, detail="兩次輸入的新密碼不一致")
    if new_password == current_password:
        raise HTTPException(status_code=400, detail="新密碼不可與目前密碼相同")

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT password_hash FROM users WHERE user_id = %s",
                (user_id,),
            )
            row = cur.fetchone()
            if not row or not verify_password(current_password, row.get("password_hash")):
                raise HTTPException(status_code=401, detail="目前密碼不正確")
            cur.execute(
                "UPDATE users SET password_hash = %s WHERE user_id = %s",
                (hash_password(new_password), user_id),
            )
    except HTTPException:
        raise
    finally:
        conn.close()

    return {"ok": True}


async def collect_images(
    face: UploadFile | None,
    tongue: UploadFile | None,
    face_base64: str | None,
    tongue_base64: str | None,
    image: UploadFile | None,
    image_base64: str | None,
    shot_type: str | None,
) -> list[tuple[str, bytes]]:
    images: list[tuple[str, bytes]] = []
    if image is not None:
        raw = await image.read()
        if raw:
            images.append((shot_type or "face", raw))
    elif image_base64:
        raw = decode_image(None, image_base64)
        if raw:
            images.append((shot_type or "face", raw))
    if face is not None:
        raw = await face.read()
        if raw:
            images.append(("face", raw))
    elif face_base64:
        raw = decode_image(None, face_base64)
        if raw:
            images.append(("face", raw))
    if tongue is not None:
        raw = await tongue.read()
        if raw:
            images.append(("tongue", raw))
    elif tongue_base64:
        raw = decode_image(None, tongue_base64)
        if raw:
            images.append(("tongue", raw))
    return images


@app.post("/api/analyze")
@app.post("/api/record")
async def analyze(
    request: Request,
    shot_type: str | None = Form(default=None),
    image: UploadFile | None = File(default=None),
    image_base64: str | None = Form(default=None),
    face: UploadFile | None = File(default=None),
    tongue: UploadFile | None = File(default=None),
    face_base64: str | None = Form(default=None),
    tongue_base64: str | None = Form(default=None),
    symptoms: str | None = Form(default=None),
    discomfort: str | None = Form(default=None),
    pulse_json: str | None = Form(default=None),
    include_pulse: str | None = Form(default=None),
    color_temperature_k: str | None = Form(default=None),
    confounders: str | None = Form(default=None),
    device_hint: str | None = Form(default=None),
    circle_fast: str | None = Form(default=None),
):
    user_id = require_user(request)
    images = await collect_images(
        face, tongue, face_base64, tongue_base64, image, image_base64, shot_type
    )
    # Stool/urine-only: always skip week-advice + deviation xls (keep same-day merge).
    # circle_fast form kept for older App clients; missing flag used to re-run heavy advice.
    _ = str(circle_fast or "").strip().lower() in {"1", "true", "yes"}
    shot_kinds = {s for s, _ in images}
    circle_only = bool(shot_kinds) and shot_kinds.issubset({"stool", "urine"})
    use_circle_fast = circle_only
    # Blank form fields keep today's prior 今日感覺／不舒服 (do not wipe on re-shot).
    symptoms, discomfort = resolve_day_feeling(user_id, symptoms, discomfort)
    pulse = None
    if pulse_json:
        try:
            pulse = json.loads(pulse_json)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="pulse_json 不是合法 JSON") from exc

    profile = fetch_user(user_id) or {}
    personal_lab = None
    raw_lab = profile.get("complexion_lab_json")
    if raw_lab:
        try:
            personal_lab = json.loads(raw_lab) if isinstance(raw_lab, str) else raw_lab
        except json.JSONDecodeError:
            personal_lab = None
    lighting_calib = None
    raw_calib = profile.get("lighting_calib_json")
    if raw_calib:
        try:
            lighting_calib = json.loads(raw_calib) if isinstance(raw_calib, str) else raw_calib
        except json.JSONDecodeError:
            lighting_calib = None
    # Silent device hint: form field, else User-Agent (never ask the user).
    hint = (device_hint or "").strip() or (request.headers.get("user-agent") or "").strip()
    confirm_with_pulse = str(include_pulse or "").strip().lower() in {"1", "true", "yes", "android"}
    prior_session = fetch_prior_session_context(user_id)
    # Same calendar day: keep prior pulse until pulse is retested.
    carried_pulse = False
    if (
        pulse is None
        and isinstance(prior_session, dict)
        and prior_session.get("same_day")
        and isinstance(prior_session.get("pulse"), dict)
    ):
        pulse = prior_session["pulse"]
        carried_pulse = True
        if not pulse_json:
            pulse_json = json.dumps(pulse, ensure_ascii=False)
    condition_list = user_conditions(profile)
    allergy_list = user_allergies(profile)
    profile_age = None
    try:
        if (profile or {}).get("age") is not None:
            profile_age = int(profile["age"])
    except (TypeError, ValueError):
        profile_age = None
    profile_height = float(profile["height"]) if (profile or {}).get("height") is not None else None
    profile_weight = float(profile["weight"]) if (profile or {}).get("weight") is not None else None
    # Bound Lab+merge so a hung worker cannot leave the App on 「分析中…」 forever.
    analyze_timeout_s = 40.0 if use_circle_fast else 120.0
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(
                analyze_session,
                images,
                symptoms or "",
                discomfort or "",
                pulse,
                personal_lab=personal_lab,
                confirm_with_pulse=confirm_with_pulse or carried_pulse,
                female=(profile or {}).get("gender") == "female",
                color_temperature_k=color_temperature_k,
                prior_session=prior_session,
                conditions=condition_list,
                allergies=allergy_list,
                confounders=confounders,
                lighting_calib=lighting_calib,
                device_hint=hint,
                user_id=user_id,
                age=profile_age,
                height_cm=profile_height,
                weight_kg=profile_weight,
            ),
            timeout=analyze_timeout_s,
        )
    except TimeoutError as exc:
        logger.exception(
            "analyze_session timed out after %.0fs (circle_fast=%s kinds=%s)",
            analyze_timeout_s,
            use_circle_fast,
            sorted(shot_kinds),
        )
        raise HTTPException(
            status_code=504,
            detail="分析逾時，請重拍（尿尿／大便）或稍後再試",
        ) from exc
    # Persist learned lighting compensation for this user+device.
    updated_calib = result.get("lighting_calib_json")
    if updated_calib is not None:
        try:
            from .lighting_calib import dump_calib

            conn = connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE users SET lighting_calib_json = %s WHERE user_id = %s",
                        (dump_calib(updated_calib), user_id),
                    )
            finally:
                conn.close()
        except Exception:
            logger.exception("lighting_calib_json 寫入失敗")
    if use_circle_fast:
        # Skip week MySQL + heavy advice merge; keep stub keys for App binders.
        week_records: list[dict] = []
        advice = {
            "diet_advice": "",
            "diet_url": "",
            "diet_video_url": "",
            "diet_query": "",
            "diet_video_query": "",
            "diet_recipes": [],
            "acupoint_url": "",
            "acupoint_video_url": "",
            "acupoint_query": "",
            "acupoint_video_query": "",
        }
    else:
        week_records = fetch_week_records_for_advice(user_id)
        advice = build_advice(
            result["findings"],
            symptoms or "",
            discomfort or "",
            conditions=condition_list,
            allergies=allergy_list,
            result=result,
            week_records=week_records,
        )
    result["diet_query"] = advice.get("diet_query")
    result["diet_video_query"] = advice.get("diet_video_query")
    result["diet_video_url"] = advice.get("diet_video_url")
    result["diet_recipes"] = advice.get("diet_recipes") or []
    result["acupoint_query"] = advice.get("acupoint_query")
    result["acupoint_video_query"] = advice.get("acupoint_video_query")
    result["acupoint_video_url"] = advice.get("acupoint_video_url")
    extra = {
        "symptoms": symptoms,
        "discomfort": discomfort,
        "diet_advice": advice.get("diet_advice") or "",
        "diet_url": advice.get("diet_url") or "",
        "diet_video_url": advice.get("diet_video_url"),
        "diet_query": advice.get("diet_query"),
        "diet_video_query": advice.get("diet_video_query"),
        "acupoint_url": advice.get("acupoint_url") or "",
        "acupoint_video_url": advice.get("acupoint_video_url"),
        "acupoint_query": advice.get("acupoint_query"),
        "acupoint_video_query": advice.get("acupoint_video_query"),
        "pulse_json": pulse_json,
    }
    insert_record(user_id, result, extra)
    # Online MySQL color calibration: persist features + EWMA state (disease/allergen cross-check).
    try:
        from .analysis import severe_health_gate
        from .color_calib_online import persist_session_calibration

        quiet = not severe_health_gate(condition_list, symptoms or "", discomfort or "")
        conn = connect()
        try:
            result["color_calib"] = persist_session_calibration(
                conn,
                reports=result.get("calib_reports") or [],
                user_id=user_id,
                record_id=result.get("record_id"),
                device_key=result.get("device_key"),
                conditions=condition_list,
                allergies=allergy_list,
                quiet=quiet,
            )
        finally:
            conn.close()
    except Exception:
        logger.exception("online color calibration persist failed")
    if not use_circle_fast:
        try:
            record_deviation(user_id, profile, result, symptoms or "", discomfort or "")
        except Exception:
            logger.exception("檢測差異沒有寫入 deviation.xls")
    rewrite_face_statement_payload(result)
    if (profile or {}).get("gender") != "female":
        omit_uterus_judgment(result)
    return result


@app.get("/api/records")
def records(request: Request):
    user_id = require_user(request)
    conn = connect()
    try:
        with conn.cursor() as cur:
            organ_cols = ", ".join(assert_allowed_columns(ORGAN_KEYS, ORGAN_KEYS))
            pattern_cols = ", ".join(assert_allowed_columns(PATTERN_KEYS, PATTERN_KEYS))
            cur.execute(
                """
                SELECT record_id, user_id, record_date, symptoms, discomfort,
                       face_color, lip_color, tongue_body_color, tongue_coat_color,
                       """
                + organ_cols
                + ", "
                + pattern_cols
                + """,
                       diet_advice, diet_url, diet_video_url, diet_query, diet_video_query,
                       acupoint_url, acupoint_video_url, acupoint_query, acupoint_video_query,
                       face_grid_json, face_measurements_json,
                       complexion_label, complexion_hex, complexion_hsv_json,
                       tongue_grid_json, tongue_measurements_json, organ_composite_json
                FROM health_records
                WHERE user_id = %s
                ORDER BY record_date DESC, record_id DESC
                LIMIT 50
                """,
                (user_id,),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    profile = fetch_user(user_id) or {}
    female = profile.get("gender") == "female"
    for row in rows:
        row["record_date"] = iso_time(row.get("record_date"))
        row["overlays"] = {
            key: overlay_from_pattern_label(row.get(pattern_key))
            for key, _name, _score_key, pattern_key in ORGAN_META
        }
        raw_grid = row.get("face_grid_json")
        if raw_grid:
            try:
                row["face_grid"] = json.loads(raw_grid)
            except json.JSONDecodeError:
                row["face_grid"] = None
        else:
            row["face_grid"] = None
        raw_tongue = row.get("tongue_grid_json")
        if raw_tongue:
            try:
                row["tongue_grid"] = json.loads(raw_tongue)
            except json.JSONDecodeError:
                row["tongue_grid"] = None
        else:
            row["tongue_grid"] = None
        raw_health = row.get("organ_composite_json")
        if raw_health:
            try:
                row["organ_health"] = json.loads(raw_health)
            except json.JSONDecodeError:
                row["organ_health"] = None
        else:
            row["organ_health"] = None
        health = row.get("organ_health")
        if isinstance(health, dict) and isinstance(health.get("pattern_scores"), dict):
            row["pattern_scores"] = health["pattern_scores"]
        # Hoist stool/urine notes so App/Web bind like live /api/record (top-level keys).
        if isinstance(health, dict):
            su = health.get("stool_urine") if isinstance(health.get("stool_urine"), dict) else {}
            dm = health.get("day_modalities") if isinstance(health.get("day_modalities"), dict) else {}
            for kind in ("stool", "urine"):
                if row.get(kind):
                    continue
                note = su.get(kind) if isinstance(su.get(kind), dict) else None
                if not note:
                    block = dm.get(kind) if isinstance(dm.get(kind), dict) else None
                    nested = block.get("note") if isinstance(block, dict) else None
                    note = nested if isinstance(nested, dict) else None
                if isinstance(note, dict) and note:
                    row[kind] = note
        if isinstance(row.get("organ_health"), dict):
            from .stool_urine import sanitize_oily_shine_findings

            oh = dict(row["organ_health"])
            su_row = oh.get("stool_urine") if isinstance(oh.get("stool_urine"), dict) else None
            if isinstance(su_row, dict) and isinstance(su_row.get("findings"), list):
                su_row = dict(su_row)
                su_row["findings"] = sanitize_oily_shine_findings(su_row["findings"])
                oh["stool_urine"] = su_row
            dm_row = oh.get("day_modalities") if isinstance(oh.get("day_modalities"), dict) else None
            if isinstance(dm_row, dict) and isinstance(dm_row.get("stool"), dict):
                stool_dm = dict(dm_row["stool"])
                if isinstance(stool_dm.get("findings"), list):
                    stool_dm["findings"] = sanitize_oily_shine_findings(stool_dm["findings"])
                    dm_row = dict(dm_row)
                    dm_row["stool"] = stool_dm
                    oh["day_modalities"] = dm_row
            row["organ_health"] = oh
        rewrite_face_statement_payload(row)
        if not female:
            omit_uterus_judgment(row)
        enrich_stored_advice(
            row,
            allergies=user_allergies(profile),
            conditions=user_conditions(profile),
        )
    today_feeling = fetch_same_day_feeling(user_id)
    # Attach silent MST on each row that has face Lab so client merges keep MST：N.
    for row in rows:
        if row.get("mst") is not None:
            continue
        mst_value = _mst_from_record_row(row)
        if mst_value is not None:
            row["mst"] = mst_value
    today_judgment = build_today_judgment_from_records(rows, user_id=user_id)
    if isinstance(today_judgment, dict):
        rewrite_face_statement_payload(today_judgment)
        if not female:
            omit_uterus_judgment(today_judgment)
    return {
        "user_id": user_id,
        "records": rows,
        "trend": build_trend(rows, include_uterus=female),
        "today_feeling": today_feeling,
        # Merged same-day face/tongue/stool/urine (+ mst) for App+web day panels
        # (latest face-only row must not hide earlier circle/tongue shots).
        "today_judgment": today_judgment,
    }
