#!/usr/bin/env python3
"""Batch-translate catalog_recipes long fields into recipe_translations via Qwen.

Content shape (inspected 2026-11-28): plain Traditional Chinese text for
recipe / method / benefit / ban / allergens / nutrient — not HTML, not JSON.
Titles stay on catalog_recipes.name_zh/en/ja/ko (not rewritten here).

Usage:
  python scripts/translate_recipes.py --lang en --limit 20 --dry-run
  python scripts/translate_recipes.py --lang ja --batch-size 10

Requires QWEN_API_KEY or DASHSCOPE_API_KEY. Without a key, runs dry-run only.
Uses DashScope OpenAI-compatible /chat/completions; preferred model
QWEN_MODEL / DASHSCOPE_MODEL or qwen3.7-plus (Free Quota Only ~1M tokens);
on HTTP 403 free exhausted → qwen3.7-flash (keep Free Quota Only on in console);
temperature=0.2; response_format=json_object;
extra_body enable_thinking=False (required); service_tier=flex; timeout 660s.
On HTTP 429: exponential backoff 5–10s then retry. Resume-safe: skips rows
that already have recipe_translations for the lang (NOT EXISTS). Optional
source_hash skips unchanged zh bodies.

Shared helpers live in app.recipe_translate (also used by BackgroundTasks on
POST /api/recipes/create|ensure). Never log API key values.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from app.recipe_translate import (  # noqa: E402
    has_qwen_key,
    qwen_model_name,
    qwen_translate,
    source_hash,
    upsert_translation,
)


def pending_rows(lang: str, limit: int) -> list[dict]:
    from app.db import connect, init_schema
    from app.health_labels import ensure_label_tables

    init_schema()
    ensure_label_tables()
    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.recipe_id, r.name_zh, r.recipe, r.method, r.benefit,
                       r.ban, r.allergens, r.nutrient
                FROM catalog_recipes r
                WHERE NOT EXISTS (
                  SELECT 1 FROM recipe_translations t
                  WHERE t.recipe_id = r.recipe_id AND t.lang = %s
                )
                ORDER BY r.recipe_id
                LIMIT %s
                """,
                (lang, limit),
            )
            return list(cur.fetchall() or [])
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=("en", "ja", "ko"), required=True)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List pending rows without calling Qwen / writing MySQL",
    )
    args = parser.parse_args()

    dry = args.dry_run or not has_qwen_key()
    if not has_qwen_key():
        print("No QWEN_API_KEY / DASHSCOPE_API_KEY — forcing dry-run.")
    else:
        print(f"model={qwen_model_name()} service_tier=flex")

    rows = pending_rows(args.lang, args.limit)
    print(f"pending lang={args.lang} count={len(rows)} dry_run={dry}")
    if not rows:
        return 0

    for row in rows[: min(3, len(rows))]:
        print(
            f"  sample id={row['recipe_id']} name={row.get('name_zh')} "
            f"recipe={str(row.get('recipe') or '')[:60]!r}"
        )

    if dry:
        print("Dry-run complete (no writes).")
        return 0

    ok = 0
    errors = 0
    workers = max(1, min(int(args.workers), 4))
    batch_size = max(1, int(args.batch_size))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            futures = {
                pool.submit(qwen_translate, row, args.lang): row for row in batch
            }
            for fut in as_completed(futures):
                row = futures[fut]
                try:
                    fields = fut.result()
                    digest = source_hash(row)
                    upsert_translation(args.lang, int(row["recipe_id"]), fields, digest)
                    ok += 1
                    print(f"ok recipe_id={row['recipe_id']}")
                except Exception as exc:
                    errors += 1
                    print(f"fail recipe_id={row['recipe_id']}: {exc}")
                    msg = str(exc)
                    # Extra cool-down if the inner retries already exhausted 429s.
                    if "429" in msg:
                        time.sleep(8.0)
            # Brief pause between batches to stay polite on shared quotas.
            time.sleep(1.0 if workers == 1 else 2.0)

    print(f"done ok={ok} errors={errors}")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
