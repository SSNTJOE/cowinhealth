#!/usr/bin/env python3
"""Resume loop for cost-saving pack translate (en+ja+ko per request).

Runs packs until pending≈0 or consecutive failures. Prefer realtime flash;
use --export-jsonl on translate_recipes.py when moving to Batch API.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRANSLATE = ROOT / "scripts" / "translate_recipes.py"
LIMIT = 80
PACK_SIZE = 8
MAX_CONSEC_FAIL = 5
STATE = ROOT / "logs" / "qwen_pack_translate" / "after_id.txt"


def read_after_id() -> int:
    try:
        return int(STATE.read_text(encoding="utf-8").strip() or "0")
    except Exception:
        return 0


def write_after_id(value: int) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(str(int(value)), encoding="utf-8")


def run_status() -> str:
    p = subprocess.run(
        [sys.executable, "-u", str(TRANSLATE), "--status"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    out = (p.stdout or "") + (p.stderr or "")
    print(out, flush=True)
    return out


def parse_status(out: str) -> dict[str, int]:
    data: dict[str, int] = {}
    for line in out.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            try:
                data[k.strip()] = int(v.strip())
            except ValueError:
                pass
    return data


def ensure_pack_cli() -> int | None:
    """Refuse to run if translate_recipes.py is the old required --lang CLI."""
    p = subprocess.run(
        [sys.executable, str(TRANSLATE), "-h"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    help_text = (p.stdout or "") + (p.stderr or "")
    if "--pack-size" in help_text and "--after-id" in help_text:
        return None
    print(
        "Blocked: translate_recipes.py CLI mismatch "
        "(need pack --pack-size/--after-id; got old --lang).",
        flush=True,
    )
    for line in help_text.splitlines()[:4]:
        print(line, flush=True)
    return 4


def main() -> int:
    print("=== pack backfill loop start (Qwen flash) ===", flush=True)
    sys.path.insert(0, str(ROOT))
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from app.recipe_translate import has_qwen_key, qwen_model_name

    if not has_qwen_key():
        print("Blocked: QWEN_API_KEY / DASHSCOPE_API_KEY missing.", flush=True)
        return 3

    mismatch = ensure_pack_cli()
    if mismatch is not None:
        return mismatch

    print(f"model={qwen_model_name()} pack_size={PACK_SIZE}", flush=True)
    consec_fail = 0
    pass_n = 0
    after_id = read_after_id()

    while True:
        pass_n += 1
        print(f"\n=== pass {pass_n} status after_id={after_id} ===", flush=True)
        st = parse_status(run_status())
        total = st.get("total", 0)
        # Done when ja/ko names and bodies cover the catalog
        if (
            total
            and st.get("name_ja", 0) >= total
            and st.get("name_ko", 0) >= total
            and st.get("body_ja", 0) >= total
            and st.get("body_ko", 0) >= total
        ):
            print("All langs filled. Done.", flush=True)
            return 0

        mismatch = ensure_pack_cli()
        if mismatch is not None:
            return mismatch

        cmd = [
            sys.executable,
            "-u",
            str(TRANSLATE),
            "--limit",
            str(LIMIT),
            "--pack-size",
            str(PACK_SIZE),
            "--after-id",
            str(after_id),
            "--checkpoint-every",
            "3",
        ]
        print(f"--- {' '.join(cmd)} ---", flush=True)
        p = subprocess.run(cmd, cwd=str(ROOT), env={**os.environ, "PYTHONUNBUFFERED": "1"})
        # Parse last_id from translate output file is hard; bump via status query of max pending
        # Re-read after_id from a side channel: query next pending min id - 1
        from app.db import connect

        conn = connect(ensure=False)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT MIN(r.recipe_id) AS m FROM catalog_recipes r
                    WHERE (
                      NULLIF(TRIM(r.name_ja),'') IS NULL
                      OR NULLIF(TRIM(r.name_ko),'') IS NULL
                      OR NOT EXISTS (
                        SELECT 1 FROM recipe_translations t
                        WHERE t.recipe_id=r.recipe_id AND t.lang='ja'
                          AND (
                            NULLIF(t.recipe,'') IS NOT NULL
                            OR NULLIF(t.method,'') IS NOT NULL
                            OR NULLIF(t.benefit,'') IS NOT NULL
                          )
                      )
                      OR NOT EXISTS (
                        SELECT 1 FROM recipe_translations t
                        WHERE t.recipe_id=r.recipe_id AND t.lang='ko'
                          AND (
                            NULLIF(t.recipe,'') IS NOT NULL
                            OR NULLIF(t.method,'') IS NOT NULL
                            OR NULLIF(t.benefit,'') IS NOT NULL
                          )
                      )
                    )
                    """
                )
                row = cur.fetchone() or {}
                nxt = row.get("m")
        finally:
            conn.close()

        if p.returncode == 0:
            consec_fail = 0
        else:
            consec_fail += 1
            print(f"translate exit={p.returncode} consec_fail={consec_fail}", flush=True)
            if consec_fail >= MAX_CONSEC_FAIL:
                print("Blocked: too many consecutive failures.", flush=True)
                run_status()
                return 1
            # Network blips (URLError/timeout) need longer backoff than 12s.
            time.sleep(min(120, 12 * consec_fail))

        if nxt is None:
            print("No pending rows left.", flush=True)
            run_status()
            return 0
        # Keep after_id progressing; if stuck on same min id, still retry that id
        new_after = max(0, int(nxt) - 1)
        if new_after == after_id and p.returncode != 0:
            time.sleep(min(60, 10 * consec_fail))
        after_id = new_after
        write_after_id(after_id)
        time.sleep(2)


if __name__ == "__main__":
    raise SystemExit(main())
