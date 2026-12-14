# Recipe translations (en/ja/ko)

Titles stay horizontal on `catalog_recipes.name_zh/en/ja/ko`.
Long plain-text fields (`recipe` / `method` / `benefit` / `ban` / `allergens` / `nutrient`) live in vertical `recipe_translations` with PK `(recipe_id, lang)`.
Detail/list APIs: `COALESCE(NULLIF(tr.col,''), zh baseline)`.

## Schema

- SQL: `sql/recipe_translations.sql`
- Ensured at runtime by `ensure_label_tables()` / shared catalog bootstrap

## Cost-saving Qwen pack (HIRE-95)

Realtime path (preferred while free quota / flex pricing helps):

```powershell
cd C:\Tube\Health-ing-recipe-grid   # tip with .env
# QWEN_API_KEY=...   QWEN_MODEL=qwen3.7-flash

python scripts/translate_recipes.py --status
python scripts/translate_recipes.py --dry-run --limit 16
python scripts/translate_recipes.py --pack-size 8 --limit 80
# Resume from last id:
python scripts/translate_recipes.py --after-id 12345 --pack-size 8 --limit 80
# Continual loop:
python scripts/_backfill_loop.py
```

Rules implemented in `app/recipe_translate.py`:

1. **Fixed identical `SYSTEM_PROMPT`** as `role=system` every call (DashScope prefix cache)
2. **Pack 5–10 recipes** per request; short keys `id/t/r/m/b/x/a/n`; remap in Python
3. **One call → en + ja + ko**
4. **`enable_thinking=false`** + **`thinking_budget=0`**
5. Realtime `chat/completions` + `service_tier=flex` first
6. **Resume** by `recipe_id` (`--after-id`) + **per-item solo retry** when a pack item is missing/bad

Also fills `name_en` when it looks like an expand placeholder (`generic …`, cuisine prefixes, etc.).

### Optional Batch API (after free quota)

Export JSONL (does not submit):

```powershell
python scripts/translate_recipes.py --export-jsonl logs/qwen-batch.jsonl --export-jsonl-only --limit 2000 --pack-size 8
```

Upload/process via DashScope Batch (OpenAI-compatible batch) console/API, then apply results offline. Keep ensure/create on realtime BackgroundTasks.

## Legacy one-lang mode

```powershell
python scripts/translate_recipes.py --legacy-lang en --limit 20 --dry-run
```

## Blocker (without key)

If `QWEN_API_KEY` / `DASHSCOPE_API_KEY` is missing: create/ensure still succeed; pack script forces dry-run; bodies fall back to zh. Titles still follow `name_*`.
