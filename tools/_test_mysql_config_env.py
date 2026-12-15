"""Smoke tests for app.config MySQL env priority (no live DB, no secrets printed)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import resolve_mysql_settings  # noqa: E402


def _assert_eq(label: str, got, want) -> None:
    if got != want:
        raise AssertionError(f"{label}: got {got!r} want {want!r}")


def main() -> int:
    # 1) No env → localhost defaults
    host, port, user, password, database = resolve_mysql_settings({})
    _assert_eq("default host", host, "127.0.0.1")
    _assert_eq("default port", port, 3306)
    _assert_eq("default user", user, "healthing")
    _assert_eq("default password set", bool(password), True)
    _assert_eq("default db", database, "healthing")

    # 2) Tip-style underscore aliases still work
    host, port, user, password, database = resolve_mysql_settings(
        {
            "MYSQL_HOST": "tip.example",
            "MYSQL_PORT": "3307",
            "MYSQL_USER": "tip_user",
            "MYSQL_PASSWORD": "tip_pass",
            "MYSQL_DATABASE": "tip_db",
        }
    )
    _assert_eq("alias host", host, "tip.example")
    _assert_eq("alias port", port, 3307)
    _assert_eq("alias user", user, "tip_user")
    _assert_eq("alias password set", bool(password), True)
    _assert_eq("alias db", database, "tip_db")

    # 3) Railway-style discrete vars (no underscores)
    host, port, user, password, database = resolve_mysql_settings(
        {
            "MYSQLHOST": "railway.internal",
            "MYSQLPORT": "3306",
            "MYSQLUSER": "root",
            "MYSQLPASSWORD": "rail_pass",
            "MYSQLDATABASE": "railway",
        }
    )
    _assert_eq("railway host", host, "railway.internal")
    _assert_eq("railway user", user, "root")
    _assert_eq("railway db", database, "railway")

    # 4) Railway names win over underscore aliases when both set
    host, port, user, password, database = resolve_mysql_settings(
        {
            "MYSQLHOST": "prefer-railway",
            "MYSQL_HOST": "prefer-underscore",
            "MYSQLUSER": "ru",
            "MYSQL_USER": "uu",
        }
    )
    _assert_eq("railway over alias host", host, "prefer-railway")
    _assert_eq("railway over alias user", user, "ru")

    # 5) MYSQL_URL wins over discrete vars
    host, port, user, password, database = resolve_mysql_settings(
        {
            "MYSQL_URL": "mysql://url_user:url%40pass@url.host:3308/url_db",
            "MYSQLHOST": "should-not-use",
            "MYSQL_HOST": "also-not",
        }
    )
    _assert_eq("url host", host, "url.host")
    _assert_eq("url port", port, 3308)
    _assert_eq("url user", user, "url_user")
    _assert_eq("url password decoded", password, "url@pass")
    _assert_eq("url db", database, "url_db")

    # 6) mysql+pymysql URL form
    host, port, user, password, database = resolve_mysql_settings(
        {"MYSQL_URL": "mysql+pymysql://u:p@h:3310/d"}
    )
    _assert_eq("pymysql host", host, "h")
    _assert_eq("pymysql port", port, 3310)
    _assert_eq("pymysql user", user, "u")
    _assert_eq("pymysql db", database, "d")

    print("ok: mysql env priority")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
