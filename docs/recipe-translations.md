# Recipe translations (en/ja/ko)

Titles stay horizontal on `catalog_recipes.name_zh/en/ja/ko`.
Long plain-text fields (`recipe` / `method` / `benefit` / `ban` / `allergens` / `nutrient`) live in vertical `recipe_translations` with PK `(recipe_id, lang)`.
Detail/list APIs: `COALESCE(NULLIF(tr.col,''), zh baseline)`.

## Schema

- SQL: `sql/recipe_translations.sql`
- Ensured at runtime by `ensure_label_tables()` / shared catalog bootstrap

## Qwen backfill

```powershell
cd C:\Tube\Health-ing
# Put key only in local .env (gitignored) — never commit
# QWEN_API_KEY=...          # or DASHSCOPE_API_KEY=...
# Optional: QWEN_MODEL=qwen3.7-flash   # default hardcode; plus only if you override
# Optional: QWEN_API_BASE=https://dashscope-intl.aliyuncs.com/compatible-mode/v1
#   China region: https://dashscope.aliyuncs.com/compatible-mode/v1

python scripts/translate_recipes.py --lang en --limit 20 --dry-run
python scripts/translate_recipes.py --lang en --batch-size 10 --limit 200
python scripts/translate_recipes.py --lang ja --batch-size 10 --limit 200
python scripts/translate_recipes.py --lang ko --batch-size 10 --limit 200
```

- OpenAI-compatible `POST …/chat/completions` + `Authorization: Bearer`
- Model: `QWEN_MODEL` / `DASHSCOPE_MODEL` or **`qwen3.7-flash`** (default)
- If env overrides to plus and HTTP 403 (free exhausted): sticky fail over to **`qwen3.7-flash`** — leave Free Quota Only **enabled** in console
- `temperature=0.2`, `response_format=json_object`
- `service_tier=flex` (0.8× on supporting gateways); request timeout 660s
- On HTTP 429: exponential backoff 5–10s then retry
- `enable_thinking=false` (required for non-streaming Qwen3 on DashScope; always sent)
- Resume-safe: `NOT EXISTS` on `(recipe_id, lang)`
- BackgroundTasks on `POST /api/recipes/create|ensure` also fill empty langs when key present

## Blocker (without key)

If `QWEN_API_KEY` / `DASHSCOPE_API_KEY` is missing: create/ensure still succeed; batch script forces dry-run; `recipe_translations` stays empty → en/ja/ko detail bodies fall back to zh + `body_still_zh` note. Titles still follow `name_*`.
