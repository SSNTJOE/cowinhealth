import logging
import threading
import time

import pymysql
from pymysql.cursors import DictCursor

from .config import (
    MYSQL_DATABASE,
    MYSQL_HOST,
    MYSQL_PASSWORD,
    MYSQL_PORT,
    MYSQL_USER,
)
from .syndrome import PATTERN_KEYS

logger = logging.getLogger(__name__)
_schema_ready = False
# RLock so ensure_schema → seed → connect(ensure=True) can re-enter safely.
_schema_lock = threading.RLock()
_retry_started = False


def _color_calib_schema_sql() -> list[str]:
    from .color_calib_online import CALIB_SCHEMA_SQL

    return list(CALIB_SCHEMA_SQL)


SCHEMA_SQL = [
    """
    CREATE TABLE IF NOT EXISTS users (
      user_id VARCHAR(32) PRIMARY KEY,
      email VARCHAR(255) NOT NULL UNIQUE,
      password_hash VARCHAR(255) NOT NULL,
      nickname VARCHAR(64) NULL,
      birth_year INT NULL,
      height DECIMAL(5,1) NULL,
      weight DECIMAL(5,1) NULL,
      age INT NULL,
      gender VARCHAR(20) NULL,
      medical_history TEXT NULL,
      conditions_json TEXT NULL,
      allergies_json TEXT NULL,
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_meals (
      meal_id INT AUTO_INCREMENT PRIMARY KEY,
      user_id VARCHAR(32) NOT NULL,
      meal_date DATE NOT NULL,
      meal_slot VARCHAR(16) NOT NULL DEFAULT '午餐',
      recipe_id INT NULL,
      recipe_name VARCHAR(255) NULL,
      country VARCHAR(128) NULL,
      servings DECIMAL(6,2) NOT NULL DEFAULT 1,
      nutrients_json TEXT NULL,
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      INDEX idx_user_meals_day (user_id, meal_date),
      CONSTRAINT fk_meals_user FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_daily_activity (
      user_id VARCHAR(32) NOT NULL,
      activity_date DATE NOT NULL,
      actual_steps INT NOT NULL DEFAULT 0,
      burned_kcal DECIMAL(10,1) NULL,
      source VARCHAR(64) NULL,
      updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (user_id, activity_date),
      INDEX idx_user_activity_day (activity_date),
      CONSTRAINT fk_activity_user FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS health_records (
      record_id INT AUTO_INCREMENT PRIMARY KEY,
      user_id VARCHAR(32) NOT NULL,
      record_date DATETIME NOT NULL,
      symptoms TEXT NULL,
      discomfort TEXT NULL,
      face_color VARCHAR(255) NULL,
      lip_color VARCHAR(255) NULL,
      tongue_body_color VARCHAR(255) NULL,
      tongue_coat_color VARCHAR(255) NULL,
      heart_score INT NOT NULL,
      liver_score INT NOT NULL,
      spleen_score INT NOT NULL,
      lung_score INT NOT NULL,
      kidney_score INT NOT NULL,
      gallbladder_score INT NOT NULL,
      large_intestine_score INT NOT NULL,
      small_intestine_score INT NOT NULL,
      bladder_score INT NOT NULL,
      uterus_score INT NOT NULL,
      stomach_score INT NOT NULL DEFAULT 5,
      heart_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      liver_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      spleen_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      lung_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      kidney_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      gallbladder_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      large_intestine_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      small_intestine_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      bladder_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      uterus_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      stomach_pattern VARCHAR(10) NOT NULL DEFAULT '未定',
      diet_advice VARCHAR(80) NULL,
      diet_url TEXT NULL,
      acupoint_url TEXT NULL,
      pulse_json TEXT NULL,
      face_grid_json TEXT NULL,
      face_measurements_json TEXT NULL,
      complexion_label VARCHAR(128) NULL,
      complexion_hex VARCHAR(16) NULL,
      complexion_hsv_json TEXT NULL,
      tongue_grid_json TEXT NULL,
      tongue_measurements_json TEXT NULL,
      CONSTRAINT fk_health_user FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS affiliate_links (
      id INT AUTO_INCREMENT PRIMARY KEY,
      slug VARCHAR(100) NOT NULL UNIQUE COMMENT '短網址代稱，例如 olive-oil-01',
      title VARCHAR(255) NOT NULL COMMENT '商品或餐廳名稱',
      platform_name VARCHAR(50) NOT NULL COMMENT '主要平台，如 iHerb / Amazon / Klook',
      button_text VARCHAR(100) DEFAULT '前往查看優惠' COMMENT '按鈕顯示文字',
      category VARCHAR(32) NOT NULL DEFAULT 'diet' COMMENT 'carousel bucket: diet | fitness | restaurant | recipe_dest',
      url_tw TEXT NULL COMMENT '台灣訪客專屬網址',
      url_us TEXT NULL COMMENT '美國/英語系訪客網址',
      url_jp TEXT NULL COMMENT '日本訪客網址',
      url_default TEXT NOT NULL COMMENT '預設全球通用網址 (必填防呆)',
      is_active TINYINT(1) DEFAULT 1 COMMENT '1=啟用, 0=停用',
      click_count INT DEFAULT 0 COMMENT '點擊次數統計',
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
]

EXTRA_COLUMNS = [
    ("users", "email", "VARCHAR(255) NULL"),
    ("users", "password_hash", "VARCHAR(255) NULL"),
    ("users", "nickname", "VARCHAR(64) NULL"),
    ("users", "birth_year", "INT NULL"),
    ("users", "conditions_json", "TEXT NULL"),
    ("users", "allergies_json", "TEXT NULL"),
    ("users", "complexion_lab_json", "TEXT NULL"),
    ("users", "lighting_calib_json", "TEXT NULL"),
    ("users", "preferred_lang", "VARCHAR(8) NULL"),
    ("health_records", "symptoms", "TEXT NULL"),
    ("health_records", "discomfort", "TEXT NULL"),
    ("health_records", "face_color", "VARCHAR(255) NULL"),
    ("health_records", "lip_color", "VARCHAR(255) NULL"),
    ("health_records", "tongue_body_color", "VARCHAR(255) NULL"),
    ("health_records", "tongue_coat_color", "VARCHAR(255) NULL"),
    ("health_records", "diet_advice", "VARCHAR(80) NULL"),
    ("health_records", "diet_url", "TEXT NULL"),
    ("health_records", "acupoint_url", "TEXT NULL"),
    ("health_records", "pulse_json", "TEXT NULL"),
    ("health_records", "face_grid_json", "TEXT NULL"),
    ("health_records", "face_measurements_json", "TEXT NULL"),
    ("health_records", "complexion_label", "VARCHAR(128) NULL"),
    ("health_records", "complexion_hex", "VARCHAR(16) NULL"),
    ("health_records", "complexion_hsv_json", "TEXT NULL"),
    ("health_records", "tongue_grid_json", "TEXT NULL"),
    ("health_records", "tongue_measurements_json", "TEXT NULL"),
    ("health_records", "organ_composite_json", "TEXT NULL"),
    ("health_records", "stomach_score", "INT NOT NULL DEFAULT 5"),
    (
        "catalog_recipes",
        "affiliate_slug",
        "VARCHAR(100) NULL COMMENT '關聯 affiliate_links.slug'",
    ),
    (
        "catalog_recipes",
        "category",
        "VARCHAR(16) NULL DEFAULT '餐點' COMMENT 'picker: 餐點|點心|飲料'",
    ),
    (
        "catalog_foods",
        "affiliate_slug",
        "VARCHAR(100) NULL COMMENT '關聯 affiliate_links.slug'",
    ),
    (
        "affiliate_links",
        "category",
        "VARCHAR(32) NOT NULL DEFAULT 'diet' COMMENT 'carousel bucket: diet | fitness | restaurant | recipe_dest'",
    ),
    ("catalog_deviations", "mst", "INT NULL"),
    ("catalog_deviations", "cct", "DOUBLE NULL"),
    ("catalog_deviations", "brightness_gain", "DOUBLE NULL"),
    ("catalog_deviations", "chart_age_band", "VARCHAR(32) NULL"),
    ("catalog_deviations", "disease_types", "TEXT NULL"),
    ("catalog_deviations", "match_bucket", "VARCHAR(32) NULL"),
    ("catalog_deviations", "peer_n", "INT NULL"),
    ("catalog_deviations", "peer_mean_all", "DOUBLE NULL"),
    ("catalog_deviations", "score_delta", "DOUBLE NULL"),
    ("catalog_deviations", "judgment_face", "VARCHAR(32) NULL"),
    ("catalog_deviations", "judgment_tongue", "VARCHAR(32) NULL"),
    ("catalog_deviations", "judgment_coat", "VARCHAR(32) NULL"),
] + [
    ("health_records", col, "VARCHAR(10) NOT NULL DEFAULT '未定'")
    for col in PATTERN_KEYS
]

COLUMN_RESIZES = [
    ("health_records", "face_color", "VARCHAR(255) NULL"),
    ("health_records", "lip_color", "VARCHAR(255) NULL"),
    ("health_records", "tongue_body_color", "VARCHAR(255) NULL"),
    ("health_records", "tongue_coat_color", "VARCHAR(255) NULL"),
    ("health_records", "complexion_label", "VARCHAR(128) NULL"),
    (
        "catalog_recipes",
        "category",
        "VARCHAR(16) NULL DEFAULT '餐點' COMMENT 'picker: 餐點|點心|飲料'",
    ),
]


def _catalog_schema_sql() -> list[str]:
    from .shared_catalog import CATALOG_SCHEMA_SQL

    return list(CATALOG_SCHEMA_SQL)


def connect(with_db: bool = True, autocommit: bool = True, *, ensure: bool = True):
    if ensure and with_db:
        ensure_schema()
    kwargs = dict(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=autocommit,
        connect_timeout=10,
    )
    if with_db:
        kwargs["database"] = MYSQL_DATABASE
    return pymysql.connect(**kwargs)


def wait_for_mysql(timeout_seconds: int = 90) -> bool:
    deadline = time.time() + timeout_seconds
    last_error = None
    while time.time() < deadline:
        try:
            conn = connect(with_db=True, ensure=False)
            conn.close()
            return True
        except Exception as exc:  # pragma: no cover - boot-time retry
            last_error = exc
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            time.sleep(min(2, remaining))
    logger.error("無法連線 MySQL：%s", last_error)
    return False


def init_schema(timeout_seconds: int = 8) -> bool:
    global _schema_ready
    if _schema_ready:
        return True
    with _schema_lock:
        if _schema_ready:
            return True
        if not wait_for_mysql(timeout_seconds):
            return False
        conn = None
        try:
            conn = connect(with_db=True, ensure=False)
            with conn.cursor() as cur:
                for statement in SCHEMA_SQL + _catalog_schema_sql() + _color_calib_schema_sql():
                    cur.execute(statement)
                for table, column, ddl in EXTRA_COLUMNS:
                    cur.execute(
                        """
                        SELECT COUNT(*) AS c
                        FROM information_schema.COLUMNS
                        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = %s
                        """,
                        (MYSQL_DATABASE, table, column),
                    )
                    if cur.fetchone()["c"] == 0:
                        from .security import assert_allowed_table, assert_safe_identifier

                        safe_table = assert_allowed_table(table)
                        safe_column = assert_safe_identifier(column, kind="column")
                        # ddl is a fixed schema constant from EXTRA_COLUMNS, never user input.
                        cur.execute(
                            "ALTER TABLE `"
                            + safe_table
                            + "` ADD COLUMN `"
                            + safe_column
                            + "` "
                            + ddl
                        )
                for table, column, ddl in COLUMN_RESIZES:
                    from .security import assert_allowed_table, assert_safe_identifier

                    safe_table = assert_allowed_table(table)
                    safe_column = assert_safe_identifier(column, kind="column")
                    cur.execute(
                        "ALTER TABLE `"
                        + safe_table
                        + "` MODIFY COLUMN `"
                        + safe_column
                        + "` "
                        + ddl
                    )
            _schema_ready = True
            logger.info("MySQL schema ready")
            try:
                from .shared_catalog import seed_from_excel_if_empty

                seed_from_excel_if_empty()
            except Exception:
                logger.exception("Excel → MySQL catalog seed failed")
            return True
        except Exception as exc:
            logger.error("初始化 MySQL schema 失敗：%s", exc)
            return False
        finally:
            if conn is not None:
                conn.close()


def ensure_schema() -> bool:
    return init_schema(timeout_seconds=2)


def start_schema_retry_loop() -> None:
    global _retry_started
    if _schema_ready or _retry_started:
        return
    _retry_started = True

    def _loop():
        while not init_schema(timeout_seconds=5):
            time.sleep(5)

    threading.Thread(target=_loop, name="mysql-schema-retry", daemon=True).start()


def ping_mysql() -> bool:
    try:
        init_schema(timeout_seconds=2)
        conn = connect(with_db=True, ensure=False)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                row = cur.fetchone()
            return bool(row and row["ok"] == 1)
        finally:
            conn.close()
    except Exception as exc:
        logger.error("MySQL ping failed: %s", exc)
        return False
