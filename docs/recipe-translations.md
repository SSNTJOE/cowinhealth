# Recipe translations (en/ja/ko)

Titles stay horizontal on `catalog_recipes.name_zh/en/ja/ko`.
Long plain-text fields (`recipe` / `method` / `benefit` / `ban` / `allergens` / `nutrient`) live in vertical `recipe_translations` with PK `(recipe_id, lang)`.
Detail/list APIs: `COALESCE(NULLIF(tr.col,''), zh baseline)`.

## Schema

- SQL: `sql/recipe_translations.sql`
- Ensured at runtime by `ensure_label_tables()` / shared catalog bootstrap

## Gemini backfill

```powershell
cd C:\Tube\Health-ing
# Put key only in local .env (gitignored) — never commit
# GEMINI_API_KEY=...
# Optional: GEMINI_MODEL=gemini-flash-latest   # default in code
# Practical when flash-latest is overloaded: GEMINI_MODEL=gemini-flash-lite-latest

python scripts/translate_recipes.py --lang en --limit 20 --dry-run
python scripts/translate_recipes.py --lang en --batch-size 10 --limit 200
python scripts/translate_recipes.py --lang ja --batch-size 10 --limit 200
python scripts/translate_recipes.py --lang ko --batch-size 10 --limit 200
```

- REST `generateContent` + header `X-goog-api-key` (official curl shape)
- Preferred model: `GEMINI_MODEL` or `gemini-flash-latest`
- Automatic fallbacks: `gemini-2.5-flash` → `gemini-flash-lite-latest` → `gemini-3.5-flash-lite` (503/404/timeout)
- Resume-safe: `NOT EXISTS` on `(recipe_id, lang)`
- BackgroundTasks on `POST /api/recipes/create|ensure` also fill empty langs when key present

## Blocker (without key)

If `GEMINI_API_KEY` / `GOOGLE_API_KEY` is missing: create/ensure still succeed; batch script forces dry-run; `recipe_translations` stays empty → en/ja/ko detail bodies fall back to zh + `body_still_zh` note. Titles still follow `name_*`.
