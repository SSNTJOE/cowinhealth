#!/usr/bin/env python3
r"""One-shot: copy local Docker MySQL `healthing` → Railway MySQL.

Source (default): 127.0.0.1:3306 / database from tip `.env` (MYSQL_*).
Target: MYSQL_PUBLIC_URL in the environment (Railway *public* proxy URL).

  # 1) Stop batch writers (translate loop, etc.)
  # 2) Set Railway PUBLIC URL only (do not commit secrets):
  #    Host must be reachable from the laptop (e.g. *.proxy.rlwy.net).
  #    mysql.railway.internal will NOT work from a PC.
  $env:MYSQL_PUBLIC_URL = "mysql://USER:PASS@HOST:PORT/railway"
  # 3) Dry-run, then migrate:
  .\.venv\Scripts\python.exe -u scripts\_migrate_docker_mysql_to_railway.py --dry-run
  .\.venv\Scripts\python.exe -u scripts\_migrate_docker_mysql_to_railway.py --execute
  # 4) Point tip `.env` MYSQL_* at Railway, restart uvicorn, smoke-test
  # 5) DELETE this script after verify

Does not edit `.env`. Does not start/stop processes.
Never prints passwords (URL host/user only, password redacted).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import pymysql
from pymysql.cursors import DictCursor

ROOT = Path(__file__).resolve().parents[1]
BATCH = 200


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ROOT / ".env")


def _scrub(url: str) -> str:
    """Hide password in printed URLs."""
    try:
        p = urlparse(url)
        if not p.hostname:
            return "(invalid-url)"
        auth = p.username or ""
        if auth:
            auth = f"{auth}:***@"
        port = f":{p.port}" if p.port else ""
        path = p.path or ""
        return f"{p.scheme}://{auth}{p.hostname}{port}{path}"
    except Exception:
        return "(url)"


def parse_mysql_url(url: str) -> dict[str, Any]:
    raw = (url or "").strip()
    if not raw:
        raise ValueError("MYSQL_PUBLIC_URL is empty")
    if raw.startswith("mysql+pymysql://"):
        raw = "mysql://" + raw[len("mysql+pymysql://") :]
    p = urlparse(raw)
    if p.scheme not in ("mysql", "mysql2"):
        raise ValueError(f"MYSQL_PUBLIC_URL scheme must be mysql:// (got {p.scheme!r})")
    if not p.hostname or not p.username:
        raise ValueError("MYSQL_PUBLIC_URL needs user and host")
    database = (p.path or "").lstrip("/") or None
    if not database:
        raise ValueError("MYSQL_PUBLIC_URL needs a database path (e.g. /railway)")
    host = p.hostname or ""
    if host.endswith(".railway.internal") or host == "mysql.railway.internal":
        raise ValueError(
            "Host looks like Railway private DNS (*.railway.internal). "
            "That only works inside Railway. From a laptop set MYSQL_PUBLIC_URL "
            "to the public proxy host (usually *.proxy.rlwy.net)."
        )
    return {
        "host": host,
        "port": int(p.port or 3306),
        "user": unquote(p.username),
        "password": unquote(p.password or ""),
        "database": database,
    }


def connect_kwargs_local() -> dict[str, Any]:
    return {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "healthing"),
        "password": os.getenv("MYSQL_PASSWORD", "healthing"),
        "database": os.getenv("MYSQL_DATABASE", "healthing"),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 15,
    }


def connect_kwargs_url(url: str, *, use_ssl: bool) -> dict[str, Any]:
    cfg = parse_mysql_url(url)
    kw: dict[str, Any] = {
        **cfg,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 30,
        "read_timeout": 600,
        "write_timeout": 600,
    }
    if use_ssl:
        # Railway public TCP typically expects TLS; empty dict enables SSL.
        kw["ssl"] = {}
    return kw


def open_conn(label: str, kwargs: dict[str, Any]):
    safe = {k: ("***" if k == "password" else v) for k, v in kwargs.items() if k != "ssl"}
    print(f"connect {label}: host={safe.get('host')} port={safe.get('port')} "
          f"db={safe.get('database')} user={safe.get('user')}", flush=True)
    return pymysql.connect(**kwargs)


def list_base_tables(conn) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
        rows = cur.fetchall() or []
    # Column name is Tables_in_<db>
    names: list[str] = []
    for r in rows:
        for k, v in r.items():
            if k.lower().startswith("tables_in_"):
                names.append(str(v))
                break
    return sorted(names)


def row_count(conn, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS c FROM `{table}`")
        row = cur.fetchone() or {}
        return int(row.get("c") or 0)


def show_create(conn, table: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE TABLE `{table}`")
        row = cur.fetchone() or {}
    ddl = row.get("Create Table") or row.get("Create Table".lower())
    if not ddl:
        # pymysql may return key 'Create Table'
        for k, v in row.items():
            if "create" in k.lower():
                ddl = v
                break
    if not ddl:
        raise RuntimeError(f"SHOW CREATE TABLE failed for {table}: {row!r}")
    return str(ddl)


def column_names(conn, table: str) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        rows = cur.fetchall() or []
    return [str(r["Field"]) for r in rows]


def copy_table(src, dst, table: str, *, dry_run: bool) -> tuple[int, int]:
    src_n = row_count(src, table)
    ddl = show_create(src, table)
    cols = column_names(src, table)
    col_sql = ", ".join(f"`{c}`" for c in cols)
    placeholders = ", ".join(["%s"] * len(cols))
    insert_sql = f"INSERT INTO `{table}` ({col_sql}) VALUES ({placeholders})"

    print(f"  {table}: src_rows={src_n} cols={len(cols)}", flush=True)
    if dry_run:
        return src_n, -1

    with dst.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS `{table}`")
        cur.execute(ddl)

    if src_n == 0:
        dst.commit()
        return 0, 0

    copied = 0
    with src.cursor() as scur:
        scur.execute(f"SELECT {col_sql} FROM `{table}`")
        while True:
            batch = scur.fetchmany(BATCH)
            if not batch:
                break
            values = [tuple(row[c] for c in cols) for row in batch]
            with dst.cursor() as dcur:
                dcur.executemany(insert_sql, values)
            dst.commit()
            copied += len(values)
            if copied == len(values) or copied % (BATCH * 5) == 0 or copied >= src_n:
                print(f"    … {copied}/{src_n}", flush=True)

    dst_n = row_count(dst, table)
    if dst_n != src_n:
        raise RuntimeError(f"{table}: row count mismatch src={src_n} dst={dst_n}")
    return src_n, dst_n


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Connect both ends, list tables/counts, do not write",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Destructive: DROP+CREATE each table on Railway and copy all rows",
    )
    parser.add_argument(
        "--no-ssl",
        action="store_true",
        help="Disable SSL to Railway (default: SSL on)",
    )
    parser.add_argument(
        "--url",
        default="",
        help="Override MYSQL_PUBLIC_URL (prefer env; avoid shell history)",
    )
    args = parser.parse_args()
    if args.dry_run == args.execute:
        print("Choose exactly one of --dry-run or --execute.", flush=True)
        return 2

    _load_dotenv()
    url = (args.url or os.getenv("MYSQL_PUBLIC_URL") or "").strip()
    if not url:
        print(
            "Set MYSQL_PUBLIC_URL to the Railway public MySQL URL "
            "(mysql://user:pass@host:port/db), or pass --url.",
            flush=True,
        )
        return 2

    print("=== Docker MySQL → Railway one-shot ===", flush=True)
    print(f"target URL: {_scrub(url)}", flush=True)
    print(f"mode: {'DRY-RUN' if args.dry_run else 'EXECUTE (destructive)'}", flush=True)

    src = open_conn("local", connect_kwargs_local())
    try:
        dst = open_conn(
            "railway",
            connect_kwargs_url(url, use_ssl=not args.no_ssl),
        )
    except Exception as exc:
        src.close()
        print(f"Railway connect failed: {type(exc).__name__}: {exc}", flush=True)
        print("Tip: check MYSQL_PUBLIC_URL / allow SSL (default) / --no-ssl if needed.", flush=True)
        return 1

    t0 = time.time()
    try:
        tables = list_base_tables(src)
        if not tables:
            print("No base tables in local database.", flush=True)
            return 1
        print(f"local tables ({len(tables)}): {', '.join(tables)}", flush=True)

        print("\n-- preflight counts --", flush=True)
        src_counts: dict[str, int] = {}
        for t in tables:
            n = row_count(src, t)
            src_counts[t] = n
            dst_n = -1
            try:
                # table may not exist yet on Railway
                with dst.cursor() as cur:
                    cur.execute(
                        "SELECT COUNT(*) AS c FROM information_schema.tables "
                        "WHERE table_schema=DATABASE() AND table_name=%s",
                        (t,),
                    )
                    exists = int((cur.fetchone() or {}).get("c") or 0)
                dst_n = row_count(dst, t) if exists else -1
            except Exception:
                dst_n = -1
            print(f"  {t}: local={n} railway={dst_n if dst_n >= 0 else '(missing)'}", flush=True)

        if args.dry_run:
            print("\nDry-run OK. Re-run with --execute to copy.", flush=True)
            print("After success: update tip .env MYSQL_* → Railway, restart uvicorn, DELETE this script.", flush=True)
            return 0

        print("\n-- copy (FOREIGN_KEY_CHECKS=0) --", flush=True)
        with dst.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
            cur.execute("SET NAMES utf8mb4")
        dst.commit()

        results: list[tuple[str, int, int]] = []
        for t in tables:
            s_n, d_n = copy_table(src, dst, t, dry_run=False)
            results.append((t, s_n, d_n))

        with dst.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
        dst.commit()

        print("\n-- verify --", flush=True)
        bad = 0
        for t, s_n, d_n in results:
            now = row_count(dst, t)
            ok = now == s_n
            if not ok:
                bad += 1
            print(f"  {t}: local={s_n} railway={now} {'OK' if ok else 'MISMATCH'}", flush=True)

        elapsed = time.time() - t0
        if bad:
            print(f"\nFAILED: {bad} table(s) mismatched after {elapsed:.1f}s.", flush=True)
            return 1

        print(f"\nSUCCESS in {elapsed:.1f}s. All {len(tables)} tables match.", flush=True)
        print("Next: point tip .env MYSQL_* at Railway, restart tip uvicorn, smoke /api/health.", flush=True)
        print("Then DELETE scripts/_migrate_docker_mysql_to_railway.py", flush=True)
        return 0
    finally:
        try:
            src.close()
        except Exception:
            pass
        try:
            dst.close()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
