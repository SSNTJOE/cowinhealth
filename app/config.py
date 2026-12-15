import os
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 3306
_DEFAULT_USER = "healthing"
_DEFAULT_PASSWORD = "healthing"
_DEFAULT_DATABASE = "healthing"


def _first_env(
    environ: Mapping[str, str],
    *names: str,
    allow_empty: bool = False,
) -> str | None:
    """Return the first set env var among *names* (non-blank unless allow_empty)."""
    for name in names:
        if name not in environ:
            continue
        value = environ.get(name)
        if value is None:
            continue
        if allow_empty or str(value).strip() != "":
            return value
    return None


def _parse_mysql_url(url: str) -> tuple[str, int, str, str, str]:
    """Parse mysql://user:pass@host:port/db (also accepts mysql+pymysql://)."""
    raw = (url or "").strip()
    if raw.startswith("mysql+pymysql://"):
        raw = "mysql://" + raw[len("mysql+pymysql://") :]
    parsed = urlparse(raw)
    if parsed.scheme and parsed.scheme not in ("mysql", "mysql+pymysql"):
        raise ValueError(f"Unsupported MySQL URL scheme: {parsed.scheme!r}")

    host = parsed.hostname or _DEFAULT_HOST
    port = int(parsed.port or _DEFAULT_PORT)
    user = unquote(parsed.username) if parsed.username else _DEFAULT_USER
    if parsed.password is not None:
        password = unquote(parsed.password)
    else:
        password = _DEFAULT_PASSWORD
    database = unquote((parsed.path or "").lstrip("/"))
    if not database:
        database = _DEFAULT_DATABASE
    else:
        database = database.split("/", 1)[0].split("?", 1)[0]
        if not database:
            database = _DEFAULT_DATABASE
    return host, port, user, password, database


def resolve_mysql_settings(
    environ: Mapping[str, str] | None = None,
) -> tuple[str, int, str, str, str]:
    """
    Connection settings priority (Railway-safe):
      1. MYSQL_URL  (mysql://user:pass@host:port/db)
      2. Discrete Railway vars MYSQLHOST / MYSQLPORT / MYSQLUSER / MYSQLPASSWORD / MYSQLDATABASE
         with underscore aliases MYSQL_HOST / MYSQL_PORT / MYSQL_USER / MYSQL_PASSWORD / MYSQL_DATABASE
         (local tip .env keeps working)
      3. Only if none of the above exist → localhost defaults
    """
    env = os.environ if environ is None else environ

    mysql_url = _first_env(env, "MYSQL_URL")
    if mysql_url:
        return _parse_mysql_url(mysql_url)

    host = _first_env(env, "MYSQLHOST", "MYSQL_HOST")
    port_raw = _first_env(env, "MYSQLPORT", "MYSQL_PORT")
    user = _first_env(env, "MYSQLUSER", "MYSQL_USER")
    password = _first_env(env, "MYSQLPASSWORD", "MYSQL_PASSWORD", allow_empty=True)
    database = _first_env(env, "MYSQLDATABASE", "MYSQL_DATABASE")

    if not any(v is not None for v in (host, port_raw, user, password, database)):
        return (
            _DEFAULT_HOST,
            _DEFAULT_PORT,
            _DEFAULT_USER,
            _DEFAULT_PASSWORD,
            _DEFAULT_DATABASE,
        )

    port = _DEFAULT_PORT
    if port_raw is not None:
        port = int(str(port_raw).strip())

    return (
        host or _DEFAULT_HOST,
        port,
        user or _DEFAULT_USER,
        _DEFAULT_PASSWORD if password is None else password,
        database or _DEFAULT_DATABASE,
    )


MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE = resolve_mysql_settings()

SECRET_KEY = os.getenv("SECRET_KEY", "health-ing-dev-secret-change-me")
COOKIE_NAME = "healthing_session"
AFFILIATE_ADMIN_USER = os.getenv("AFFILIATE_ADMIN_USER", "admin")
AFFILIATE_ADMIN_PASSWORD = os.getenv("AFFILIATE_ADMIN_PASSWORD", SECRET_KEY)
