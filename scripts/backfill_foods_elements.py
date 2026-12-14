# -*- coding: utf-8 -*-
"""Re-runnable Foods.xls element/nutrient backfill.

Detects rows with blank numeric nutrient columns and/or blank/placeholder 元素表
text, fills them from the local PER100G tables (tools/_fill_nutrients.py), then
syncs blanks into MySQL catalog_foods when the DB is available.

Usage (from repo root):
  python scripts/backfill_foods_elements.py
  python scripts/backfill_foods_elements.py --dry-count

Safe to re-run: never overwrites already-filled numeric cells or real 元素表 text.
See docs/foods-elements-backfill.md
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import _fill_foods_nutrient_blanks as blanks  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-count",
        action="store_true",
        help="Only print blank/placeholder counts; do not write Foods.xls or MySQL",
    )
    args = parser.parse_args(argv)

    if args.dry_count:
        stats = blanks.count_blanks()
        for key, value in stats.items():
            if key == "blank_names" and isinstance(value, list) and len(value) > 30:
                print(f"{key}: {value[:30]} ... (+{len(value) - 30})")
            else:
                print(f"{key}: {value}")
        return 0

    blanks.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
