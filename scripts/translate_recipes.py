#!/usr/bin/env python3
"""Cost-saving Qwen pack-translate for catalog recipes (en+ja+ko).

Default mode packs 5–10 recipes per request with a fixed system prompt,
short JSON keys, thinking off, and one response for en/ja/ko.

Fills:
  - catalog_recipes.name_en/ja/ko (overwrites expand placeholders for EN)
  - recipe_translations rows for en/ja/ko long fields

Resume: ORDER BY recipe_id, skip rows that already have ja+ko names and
non-empty translation bodies (unless --force-placeholders for EN stubs).

Usage:
  python scripts/translate_recipes.py --dry-run --limit 20
  python scripts/translate_recipes.py --pack-size 8 --limit 200
  python scripts/translate_recipes.py --export-jsonl logs/qwen-batch.jsonl --limit 500

Legacy single-lang mode:
  python scripts/translate_recipes.py --legacy-lang en --limit 20
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from app.recipe_translate import (  # noqa: E402
    TARGET_LANGS,
    apply_pack_translations,
    export_batch_jsonl,
    has_qwen_key,
    name_en_is_placeholder,
    qwen_model_name,
    qwen_translate,
    qwen_translate_pack,
    source_hash,
    upsert_translation,
)


def pending_pack_rows(limit: int, *, after_id: int = 0) -> list[dict]:
    """Rows needing ja/ko titles, placeholder EN, or missing translation bodies."""
    from app.db import connect, init_schema
    from app.health_labels import ensure_label_tables

    init_schema()
    ensure_label_tables()
    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.recipe_id, r.name_zh, r.name_en, r.name_ja, r.name_ko,
                       r.recipe, r.method, r.benefit, r.ban, r.allergens, r.nutrient
                FROM catalog_recipes r
                WHERE r.recipe_id > %s
                  AND (
                    NULLIF(TRIM(r.name_ja), '') IS NULL
                    OR NULLIF(TRIM(r.name_ko), '') IS NULL
                    OR NULLIF(TRIM(r.name_en), '') IS NULL
                    OR NOT EXISTS (
                      SELECT 1 FROM recipe_translations t
                      WHERE t.recipe_id = r.recipe_id AND t.lang = 'ja'
                        AND (
                          NULLIF(t.recipe,'') IS NOT NULL
                          OR NULLIF(t.method,'') IS NOT NULL
                          OR NULLIF(t.benefit,'') IS NOT NULL
                        )
                    )
                    OR NOT EXISTS (
                      SELECT 1 FROM recipe_translations t
                      WHERE t.recipe_id = r.recipe_id AND t.lang = 'ko'
                        AND (
                          NULLIF(t.recipe,'') IS NOT NULL
                          OR NULLIF(t.method,'') IS NOT NULL
                          OR NULLIF(t.benefit,'') IS NOT NULL
                        )
                    )
                    OR NOT EXISTS (
                      SELECT 1 FROM recipe_translations t
                      WHERE t.recipe_id = r.recipe_id AND t.lang = 'en'
                        AND (
                          NULLIF(t.recipe,'') IS NOT NULL
                          OR NULLIF(t.method,'') IS NOT NULL
                          OR NULLIF(t.benefit,'') IS NOT NULL
                        )
                    )
                  )
                ORDER BY r.recipe_id
                LIMIT %s
                """,
                (int(after_id), int(limit)),
            )
            rows = list(cur.fetchall() or [])
    finally:
        conn.close()
    # Python filter: keep rows that still need work (incl. placeholder EN)
    out = []
    for row in rows:
        need = (
            not str(row.get("name_ja") or "").strip()
            or not str(row.get("name_ko") or "").strip()
            or name_en_is_placeholder(row.get("name_en"))
        )
        # Always include if SQL said missing translation — cheap enough
        out.append(row if need else row)
    return out


def pending_rows_legacy(lang: str, limit: int) -> list[dict]:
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


def count_status() -> dict[str, int]:
    from app.db import connect

    conn = connect(ensure=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS total,
                  SUM(CASE WHEN NULLIF(TRIM(name_ja),'') IS NOT NULL THEN 1 ELSE 0 END) AS name_ja,
                  SUM(CASE WHEN NULLIF(TRIM(name_ko),'') IS NOT NULL THEN 1 ELSE 0 END) AS name_ko,
                  SUM(CASE WHEN NULLIF(TRIM(name_en),'') IS NOT NULL THEN 1 ELSE 0 END) AS name_en
                FROM catalog_recipes
                """
            )
            names = dict(cur.fetchone() or {})
            cur.execute(
                """
                SELECT lang, COUNT(*) AS c FROM recipe_translations
                WHERE NULLIF(recipe,'') IS NOT NULL
                   OR NULLIF(method,'') IS NOT NULL
                   OR NULLIF(benefit,'') IS NOT NULL
                GROUP BY lang
                """
            )
            bodies = {r["lang"]: int(r["c"]) for r in (cur.fetchall() or [])}
    finally:
        conn.close()
    return {
        "total": int(names.get("total") or 0),
        "name_en": int(names.get("name_en") or 0),
        "name_ja": int(names.get("name_ja") or 0),
        "name_ko": int(names.get("name_ko") or 0),
        "body_en": bodies.get("en", 0),
        "body_ja": bodies.get("ja", 0),
        "body_ko": bodies.get("ko", 0),
    }


def run_pack(args: argparse.Namespace) -> int:
    dry = args.dry_run or not has_qwen_key()
    if not has_qwen_key():
        print("No QWEN_API_KEY / DASHSCOPE_API_KEY — forcing dry-run.")
    else:
        print(f"model={qwen_model_name()} pack_size={args.pack_size} service_tier=flex")

    after_id = int(args.after_id or 0)
    rows = pending_pack_rows(args.limit, after_id=after_id)
    print(f"pending_pack count={len(rows)} after_id={after_id} dry_run={dry}")
    if rows:
        print(
            f"  range id={rows[0]['recipe_id']}..{rows[-1]['recipe_id']} "
            f"sample={rows[0].get('name_zh')!r}"
        )
    if not rows:
        return 0

    if args.export_jsonl:
        n = export_batch_jsonl(rows, args.export_jsonl, pack_size=args.pack_size)
        print(f"wrote Batch JSONL lines={n} path={args.export_jsonl}")
        if dry or args.export_jsonl_only:
            return 0

    if dry:
        print("Dry-run complete (no writes).")
        return 0

    pack_size = max(1, min(10, int(args.pack_size)))
    ok_rows = 0
    err_packs = 0
    last_id = after_id
    for i in range(0, len(rows), pack_size):
        chunk = rows[i : i + pack_size]
        try:
            packed = qwen_translate_pack(chunk, retry_solo_on_item_fail=True)
        except Exception as exc:
            err_packs += 1
            print(f"fail pack ids={[r['recipe_id'] for r in chunk]}: {exc}")
            if "429" in str(exc):
                time.sleep(8.0)
            # Advance cursor past chunk so resume can continue; failed stay incomplete
            last_id = int(chunk[-1]["recipe_id"])
            time.sleep(1.5)
            continue
        for row in chunk:
            rid = int(row["recipe_id"])
            lang_map = packed.get(rid)
            if not lang_map:
                print(f"miss recipe_id={rid}")
                continue
            try:
                stats = apply_pack_translations(row, lang_map, overwrite_placeholder_en=True)
                ok_rows += 1
                print(f"ok recipe_id={rid} names={stats['names']} bodies={stats['bodies']}")
            except Exception as exc:
                print(f"fail apply recipe_id={rid}: {exc}")
            last_id = rid
        time.sleep(0.8)
        if args.checkpoint_every and (i // pack_size + 1) % args.checkpoint_every == 0:
            st = count_status()
            print(
                f"checkpoint last_id={last_id} "
                f"name_ja={st['name_ja']} name_ko={st['name_ko']} "
                f"body_ja={st['body_ja']} body_ko={st['body_ko']}"
            )

    print(f"done ok_rows={ok_rows} err_packs={err_packs} last_id={last_id}")
    print(f"resume: --after-id {last_id}")
    st = count_status()
    print(
        f"status total={st['total']} name_en={st['name_en']} "
        f"name_ja={st['name_ja']} name_ko={st['name_ko']} "
        f"body_en={st['body_en']} body_ja={st['body_ja']} body_ko={st['body_ko']}"
    )
    return 0 if err_packs == 0 else 1


def run_legacy(args: argparse.Namespace) -> int:
    lang = args.legacy_lang
    dry = args.dry_run or not has_qwen_key()
    rows = pending_rows_legacy(lang, args.limit)
    print(f"legacy pending lang={lang} count={len(rows)} dry_run={dry}")
    if dry or not rows:
        return 0
    ok = errors = 0
    for row in rows:
        try:
            fields = qwen_translate(row, lang)
            upsert_translation(lang, int(row["recipe_id"]), fields, source_hash(row))
            ok += 1
            print(f"ok recipe_id={row['recipe_id']}")
        except Exception as exc:
            errors += 1
            print(f"fail recipe_id={row['recipe_id']}: {exc}")
    print(f"done ok={ok} errors={errors}")
    return 0 if errors == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--pack-size", type=int, default=8, help="Recipes per API call (1–10)")
    parser.add_argument("--after-id", type=int, default=0, help="Resume: only recipe_id > this")
    parser.add_argument("--checkpoint-every", type=int, default=5, help="Print counts every N packs")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--export-jsonl", metavar="PATH", help="Write Batch API JSONL for packs")
    parser.add_argument(
        "--export-jsonl-only",
        action="store_true",
        help="Only write JSONL (no realtime calls)",
    )
    parser.add_argument(
        "--lang",
        "--legacy-lang",
        dest="legacy_lang",
        choices=("en", "ja", "ko"),
        default=None,
        help="Legacy one-lang-at-a-time mode (--lang alias kept for old callers)",
    )
    parser.add_argument("--status", action="store_true", help="Print fill counts and exit")
    args = parser.parse_args()

    if args.status:
        st = count_status()
        for k, v in st.items():
            print(f"{k}={v}")
        return 0

    if args.legacy_lang:
        return run_legacy(args)
    return run_pack(args)


if __name__ == "__main__":
    raise SystemExit(main())
