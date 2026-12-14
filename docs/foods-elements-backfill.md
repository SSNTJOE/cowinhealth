# Foods.xls element / nutrient backfill

## Schema

`Foods.xls` sheet 0 columns used for the element table:

| Column | Role |
|--------|------|
| `元素表` | Teaching blurb (vitamins / enzymes / fiber / other) |
| `熱量(大卡)` … `水分(克)` | 14 numeric nutrients per 100 g edible portion |

New ingredient rows created by `recipe_ensure` may land with placeholder `元素表` text (`網路搜尋待補（教學示範）`) and blank numeric columns until backfill runs.

## One-shot / recurring fill

From the repo root:

```powershell
python scripts/backfill_foods_elements.py --dry-count
python scripts/backfill_foods_elements.py
```

What it does:

1. Fills **blank** numeric nutrient cells from `tools/_fill_nutrients.py` `PER100G` / aliases (deterministic local tables; USDA / TW FDA teaching estimates).
2. Replaces **blank or placeholder** `元素表` text by copying a related food, using a small explicit map, or synthesizing from the numeric row.
3. Syncs MySQL `catalog_foods` where `kcal` is NULL and/or `nutrient` is empty/placeholder.

Safe to re-run: existing non-blank numbers and real `元素表` teaching text are left alone.

Underlying implementation: `tools/_fill_foods_nutrient_blanks.py`.

## Optional Windows scheduled task

Register a daily Task Scheduler job (default 03:30 local time):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\register-foods-elements-task.ps1
```

Unregister:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\register-foods-elements-task.ps1 -Unregister
```

Logs append to `logs/foods-elements-backfill.log` (no secrets).

## When new ingredients appear

After recipes or `recipe_ensure` append foods:

1. Re-run `python scripts/backfill_foods_elements.py`, or
2. Let the scheduled task pick them up.

If a name is still unmatched after a run, add a `PER100G` row or alias in `tools/_fill_nutrients.py`, then re-run.

## MySQL-only orphans

`recipe_ensure.append_missing_foods` may insert Foods rows that never appear in
`Foods.xls`. Sync now also runs `fill_mysql_orphan_nulls()` so those rows get
numeric nutrients + synthesized `元素表` from the local tables/aliases (e.g. `米`
→ 粳米, `海苔` → 紫菜). New appends seed nutrients immediately when the table
knows the name.

For recipe `元素` / `nutrient` placeholder text after Foods are complete:

```powershell
python tools/_backfill_recipe_nutrient_text.py
```
