# -*- coding: utf-8 -*-
"""Fill blank Foods.xls element/nutrient columns, then sync into MySQL catalog_foods.

Fills:
  1) The 14 numeric nutrient columns (熱量…水分) from tools/_fill_nutrients PER100G.
  2) Blank or placeholder 元素表 text (empty / 待補 / 網路搜尋…) by copying a related
     food's text, using an explicit map, or synthesizing from PER100G.

Does not overwrite non-blank numeric cells or real 元素表 teaching text.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import _fill_nutrients as fill  # noqa: E402

FOODS_PATH = ROOT / "Foods.xls"
HEADERS = fill.HEADERS
PLACEHOLDER_MARKERS = ("待補", "網路搜尋")

# Prefer copying 元素表 from a canonical sheet row (same teaching tone).
ELEMENT_COPY_FROM: dict[str, str] = {
    "白菜": "大白菜",
    "薑": "生薑",
    "雞腿": "雞肉",
    "白飯": "粳米",
}

# Explicit teaching blurbs when no good copy source exists / needs food-specific wording.
EXPLICIT_ELEMENT: dict[str, str] = {
    "椰漿": (
        "vitamins manganese present copper present iron present, "
        "enzymes none significant, fiber moderate 2.2g, "
        "other medium-chain fat potassium protein 2.3g per 100g"
    ),
    "白飯": (
        "vitamins B1 low after cooking B3 present, "
        "enzymes none significant, fiber low 0.4g, "
        "other cooked starch protein 2.4g water high"
    ),
}


def _is_blank_cell(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _save_xls_atomic(wb, path: Path, retries: int = 8, delay_sec: float = 1.5) -> None:
    """Save workbook then replace path; retry briefly if Excel/WPS holds a lock."""
    import shutil
    import time

    tmp = Path(str(path) + f".tmp-{os.getpid()}")
    filled = Path(str(path) + ".filled")
    wb.save(str(tmp))
    shutil.copy2(tmp, filled)
    last_err: Exception | None = None
    for _attempt in range(retries):
        try:
            os.replace(str(tmp), str(path))
            return
        except PermissionError as exc:
            last_err = exc
            time.sleep(delay_sec)
    # Leave .filled for manual swap; surface the lock clearly.
    raise PermissionError(
        f"Could not replace {path} (locked). Filled copy kept at {filled}"
    ) from last_err


def _is_placeholder_element(value) -> bool:
    text = str(value or "").strip()
    if not text:
        return True
    return any(marker in text for marker in PLACEHOLDER_MARKERS)


def _row_nutrients_blank(sheet, row: int, start: int) -> bool:
    for offset in range(len(HEADERS)):
        col = start + offset
        if col >= sheet.ncols:
            return True
        if not _is_blank_cell(sheet.cell_value(row, col)):
            return False
    return True


def _fiber_label(fiber: float) -> str:
    if fiber <= 0:
        return "none"
    if fiber < 1.5:
        return f"low {fiber:g}g"
    if fiber < 5:
        return f"moderate {fiber:g}g"
    return f"high {fiber:g}g"


def synthesize_element_text(nums: list[float]) -> str:
    """Teaching-style 元素表 blurb from per-100g numeric columns."""
    (
        kcal,
        fiber,
        _ca,
        _fe,
        _zn,
        _iodine,
        _se,
        vit_b,
        vit_c,
        vit_d,
        carb,
        protein,
        fat,
        water,
    ) = nums
    vit_bits: list[str] = []
    if vit_b and vit_b > 0:
        vit_bits.append(f"B {vit_b * 1000:g}mg")
    if vit_c and vit_c > 0:
        vit_bits.append(f"C {vit_c * 1000:g}mg")
    if vit_d and vit_d > 0:
        vit_bits.append(f"D {vit_d * 1_000_000:g}ug")
    vitamins = " ".join(vit_bits) if vit_bits else "low"
    other_bits = [
        f"kcal {kcal:g}",
        f"protein {protein:g}g",
        f"fat {fat:g}g",
        f"carb {carb:g}g",
        f"water {water:g}g per 100g",
    ]
    return (
        f"vitamins {vitamins}, enzymes none significant, "
        f"fiber {_fiber_label(fiber)}, other {' '.join(other_bits)}"
    )


def _build_element_index(sheet, zh_col: int, elem_col: int | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if elem_col is None:
        return out
    for row in range(1, sheet.nrows):
        name = str(sheet.cell_value(row, zh_col)).strip()
        text = str(sheet.cell_value(row, elem_col) or "").strip()
        if name and text and not _is_placeholder_element(text):
            out[name] = text
    return out


def resolve_element_text(
    name: str,
    element_index: dict[str, str],
    nums: list[float] | None,
) -> str | None:
    if name in EXPLICIT_ELEMENT:
        return EXPLICIT_ELEMENT[name]
    copy_from = ELEMENT_COPY_FROM.get(name)
    if copy_from and copy_from in element_index:
        # Prefer food-specific override when copy source is a different form
        # (e.g. 白飯 vs dry 粳米) — already handled by EXPLICIT_ELEMENT.
        if name not in EXPLICIT_ELEMENT:
            return element_index[copy_from]
    if name in element_index:
        return element_index[name]
    mapped = fill.ALIASES.get(name)
    if mapped and mapped in element_index:
        return element_index[mapped]
    if mapped and mapped in EXPLICIT_ELEMENT:
        return EXPLICIT_ELEMENT[mapped]
    if nums is not None:
        return synthesize_element_text(nums)
    return None


def fill_xls_blanks() -> dict:
    fill.ensure_deps()
    import xlrd
    import xlwt

    rb = xlrd.open_workbook(str(FOODS_PATH))
    sheet = rb.sheet_by_index(0)
    headers = fill.existing_headers(sheet)
    start = fill.nutrient_start(headers)
    zh_col = headers.index("食材中文") if "食材中文" in headers else 0
    elem_col = headers.index("元素表") if "元素表" in headers else None
    element_index = _build_element_index(sheet, zh_col, elem_col)

    try:
        from xlutils.copy import copy as xl_copy

        rb_fmt = xlrd.open_workbook(str(FOODS_PATH), formatting_info=True)
        sheet = rb_fmt.sheet_by_index(0)
        wb = xl_copy(rb_fmt)
        dest = wb.get_sheet(0)
        used = "xlutils"
        for offset, header in enumerate(HEADERS):
            dest.write(0, start + offset, header)
    except Exception:
        wb = xlwt.Workbook(encoding="utf-8")
        dest = wb.add_sheet(sheet.name or "Foods")
        used = "xlwt"
        width = max(sheet.ncols, start + len(HEADERS))
        for col in range(width):
            dest.col(col).width = 256 * 18
        for col in range(sheet.ncols):
            dest.write(0, col, sheet.cell_value(0, col))
        for offset, header in enumerate(HEADERS):
            dest.write(0, start + offset, header)
        for row in range(1, sheet.nrows):
            for col in range(sheet.ncols):
                if start <= col < start + len(HEADERS):
                    continue
                value = fill.cell_write_value(sheet, row, col)
                if value is not None:
                    dest.write(row, col, value)
            if not _row_nutrients_blank(sheet, row, start):
                for offset in range(len(HEADERS)):
                    col = start + offset
                    if col < sheet.ncols:
                        value = fill.cell_write_value(sheet, row, col)
                        if value is not None:
                            dest.write(row, col, value)

    already = 0
    filled = 0
    unmatched = 0
    element_filled = 0
    element_already = 0
    element_unmatched = 0

    for row in range(1, sheet.nrows):
        name = str(sheet.cell_value(row, zh_col)).strip()
        nums = None
        if _row_nutrients_blank(sheet, row, start):
            nums = fill.foods_nutrients(name)
            if nums is None:
                unmatched += 1
            else:
                filled += 1
                for offset, value in enumerate(nums):
                    dest.write(row, start + offset, value)
        else:
            already += 1
            nums = fill.foods_nutrients(name)
            if nums is None:
                # Keep existing sheet numbers; synthesize may still need a lookup miss.
                nums = []
                for offset in range(len(HEADERS)):
                    col = start + offset
                    raw = sheet.cell_value(row, col) if col < sheet.ncols else ""
                    try:
                        nums.append(float(raw) if not _is_blank_cell(raw) else 0.0)
                    except (TypeError, ValueError):
                        nums.append(0.0)

        if elem_col is None:
            continue
        current = sheet.cell_value(row, elem_col)
        if not _is_placeholder_element(current):
            element_already += 1
            continue
        text = resolve_element_text(
            name,
            element_index,
            nums if nums and len(nums) == len(HEADERS) else fill.foods_nutrients(name),
        )
        if not text:
            element_unmatched += 1
            continue
        dest.write(row, elem_col, text)
        element_filled += 1
        element_index[name] = text

    _save_xls_atomic(wb, FOODS_PATH)
    return {
        "total_rows": sheet.nrows - 1,
        "numeric_already_filled": already,
        "numeric_newly_filled": filled,
        "numeric_unmatched_blank": unmatched,
        "element_already_filled": element_already,
        "element_newly_filled": element_filled,
        "element_unmatched": element_unmatched,
        "dict_size": len(fill.PER100G),
        "writer": used,
    }


def fill_mysql_orphan_nulls() -> dict:
    """Fill catalog_foods rows with NULL kcal / placeholder 元素 using local PER100G tables.

    Covers MySQL-only orphans that never landed in Foods.xls (e.g. ensure-appended 米/海苔).
    """
    from app.db import connect
    from app.shared_catalog import NUTRIENT_FIELDS, invalidate_foods_mysql_cache

    set_clause = ", ".join(f"{field}=%s" for field, _ in NUTRIENT_FIELDS)
    sql_numeric = (
        f"UPDATE catalog_foods SET {set_clause}, nutrient=%s "
        "WHERE name_zh=%s AND kcal IS NULL"
    )
    sql_element_only = (
        "UPDATE catalog_foods SET nutrient=%s "
        "WHERE name_zh=%s AND ("
        "nutrient IS NULL OR nutrient='' OR nutrient LIKE %s OR nutrient LIKE %s"
        ")"
    )

    numeric_updates = 0
    element_updates = 0
    unmatched = 0

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name_zh, kcal, nutrient FROM catalog_foods "
                "WHERE kcal IS NULL OR nutrient IS NULL OR nutrient='' "
                "OR nutrient LIKE %s OR nutrient LIKE %s",
                ("%待補%", "%網路搜尋%"),
            )
            rows = list(cur.fetchall() or [])
            for row in rows:
                name_zh = str((row or {}).get("name_zh") or "").strip()
                if not name_zh:
                    continue
                nums = fill.foods_nutrients(name_zh)
                if nums is None:
                    unmatched += 1
                    continue
                element = synthesize_element_text(nums)
                if row.get("kcal") is None:
                    cur.execute(sql_numeric, (*nums, element, name_zh))
                    if cur.rowcount and cur.rowcount > 0:
                        numeric_updates += int(cur.rowcount)
                elif _is_placeholder_element(row.get("nutrient")):
                    cur.execute(
                        sql_element_only,
                        (element, name_zh, "%待補%", "%網路搜尋%"),
                    )
                    if cur.rowcount and cur.rowcount > 0:
                        element_updates += int(cur.rowcount)
        conn.commit()
    finally:
        conn.close()

    invalidate_foods_mysql_cache()
    return {
        "orphan_numeric_updated": numeric_updates,
        "orphan_element_updated": element_updates,
        "orphan_unmatched": unmatched,
    }


def sync_mysql_blanks() -> dict:
    """Push Foods.xls nutrient numbers + 元素表 into catalog_foods blanks/placeholders."""
    import xlrd
    from app.db import connect
    from app.shared_catalog import NUTRIENT_FIELDS, _cell_number, _xls_cell, invalidate_foods_mysql_cache

    sheet = xlrd.open_workbook(str(FOODS_PATH)).sheet_by_index(0)
    headers = [str(sheet.cell_value(0, c)).strip() for c in range(sheet.ncols)]
    index = {name: i for i, name in enumerate(headers)}

    numeric_updates = 0
    element_updates = 0
    skipped_no_match = 0
    skipped_already = 0
    skipped_blank_xls = 0

    set_clause = ", ".join(f"{field}=%s" for field, _ in NUTRIENT_FIELDS)
    sql_numeric = (
        f"UPDATE catalog_foods SET {set_clause} "
        "WHERE name_zh=%s AND kcal IS NULL"
    )
    sql_element = (
        "UPDATE catalog_foods SET nutrient=%s "
        "WHERE name_zh=%s AND ("
        "nutrient IS NULL OR nutrient='' OR nutrient LIKE %s OR nutrient LIKE %s"
        ")"
    )

    conn = connect()
    try:
        with conn.cursor() as cur:
            for r in range(1, sheet.nrows):
                name_zh = (
                    str(_xls_cell(sheet, r, index["食材中文"])).strip()
                    if "食材中文" in index
                    else ""
                )
                if not name_zh:
                    continue

                nutrient_vals = []
                blank = True
                for field, header in NUTRIENT_FIELDS:
                    col = index.get(header)
                    val = None if col is None else _cell_number(_xls_cell(sheet, r, col))
                    nutrient_vals.append(val)
                    if val is not None:
                        blank = False
                if blank:
                    skipped_blank_xls += 1
                else:
                    cur.execute(sql_numeric, (*nutrient_vals, name_zh))
                    if cur.rowcount and cur.rowcount > 0:
                        numeric_updates += cur.rowcount
                    else:
                        cur.execute(
                            "SELECT kcal FROM catalog_foods WHERE name_zh=%s LIMIT 1",
                            (name_zh,),
                        )
                        row = cur.fetchone()
                        if not row:
                            skipped_no_match += 1
                        elif row.get("kcal") is not None:
                            skipped_already += 1
                        else:
                            skipped_no_match += 1

                elem_col = index.get("元素表")
                if elem_col is not None:
                    elem_text = str(_xls_cell(sheet, r, elem_col) or "").strip()
                    if elem_text and not _is_placeholder_element(elem_text):
                        cur.execute(
                            sql_element,
                            (elem_text, name_zh, "%待補%", "%網路搜尋%"),
                        )
                        if cur.rowcount and cur.rowcount > 0:
                            element_updates += cur.rowcount
        conn.commit()
    finally:
        conn.close()

    orphan_stats = fill_mysql_orphan_nulls()

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS c FROM catalog_foods")
            total = int((cur.fetchone() or {}).get("c") or 0)
            cur.execute("SELECT COUNT(*) AS c FROM catalog_foods WHERE kcal IS NULL")
            null_kcal = int((cur.fetchone() or {}).get("c") or 0)
            cur.execute("SELECT COUNT(*) AS c FROM catalog_foods WHERE kcal IS NOT NULL")
            with_kcal = int((cur.fetchone() or {}).get("c") or 0)
            cur.execute(
                "SELECT COUNT(*) AS c FROM catalog_foods WHERE "
                "nutrient IS NULL OR nutrient='' OR nutrient LIKE %s OR nutrient LIKE %s",
                ("%待補%", "%網路搜尋%"),
            )
            null_or_placeholder_element = int((cur.fetchone() or {}).get("c") or 0)
    finally:
        conn.close()

    invalidate_foods_mysql_cache()
    return {
        "mysql_numeric_updated": numeric_updates,
        "mysql_element_updated": element_updates,
        "mysql_skipped_already": skipped_already,
        "mysql_skipped_no_match": skipped_no_match,
        "mysql_skipped_blank_xls": skipped_blank_xls,
        "mysql_total": total,
        "mysql_with_kcal": with_kcal,
        "mysql_null_kcal": null_kcal,
        "mysql_null_or_placeholder_element": null_or_placeholder_element,
        **orphan_stats,
    }


def count_blanks() -> dict:
    """Read-only blank/placeholder counts for Foods.xls (+ MySQL when available)."""
    fill.ensure_deps()
    import xlrd

    sheet = xlrd.open_workbook(str(FOODS_PATH)).sheet_by_index(0)
    headers = fill.existing_headers(sheet)
    start = fill.nutrient_start(headers)
    zh_col = headers.index("食材中文") if "食材中文" in headers else 0
    elem_col = headers.index("元素表") if "元素表" in headers else None

    numeric_blank = 0
    element_blank = 0
    blank_names: list[str] = []
    for row in range(1, sheet.nrows):
        name = str(sheet.cell_value(row, zh_col)).strip()
        num_blank = _row_nutrients_blank(sheet, row, start)
        elem_blank = elem_col is not None and _is_placeholder_element(
            sheet.cell_value(row, elem_col)
        )
        if num_blank:
            numeric_blank += 1
        if elem_blank:
            element_blank += 1
        if num_blank or elem_blank:
            blank_names.append(name)

    out = {
        "total_rows": sheet.nrows - 1,
        "numeric_blank_rows": numeric_blank,
        "element_blank_or_placeholder_rows": element_blank,
        "blank_names": blank_names,
    }
    try:
        from app.db import connect

        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS c FROM catalog_foods WHERE kcal IS NULL")
                out["mysql_null_kcal"] = int((cur.fetchone() or {}).get("c") or 0)
                cur.execute(
                    "SELECT COUNT(*) AS c FROM catalog_foods WHERE "
                    "nutrient IS NULL OR nutrient='' OR nutrient LIKE %s OR nutrient LIKE %s",
                    ("%待補%", "%網路搜尋%"),
                )
                out["mysql_null_or_placeholder_element"] = int(
                    (cur.fetchone() or {}).get("c") or 0
                )
        finally:
            conn.close()
    except Exception as exc:
        out["mysql_error"] = type(exc).__name__
    return out


def main() -> None:
    print("=== before ===")
    before = count_blanks()
    for k, v in before.items():
        if k == "blank_names" and isinstance(v, list) and len(v) > 20:
            print(f"{k}: {v[:20]} ... (+{len(v) - 20})")
        else:
            print(f"{k}: {v}")
    print("=== fill Foods.xls blanks ===")
    xls_stats = fill_xls_blanks()
    for k, v in xls_stats.items():
        print(f"xls {k}: {v}")
    print("=== sync MySQL blanks ===")
    try:
        db_stats = sync_mysql_blanks()
        for k, v in db_stats.items():
            print(f"db {k}: {v}")
    except Exception as exc:
        print(f"db sync skipped: {type(exc).__name__}: {exc}")
    print("=== after ===")
    after = count_blanks()
    for k, v in after.items():
        if k == "blank_names" and isinstance(v, list) and len(v) > 20:
            print(f"{k}: {v[:20]} ... (+{len(v) - 20})")
        else:
            print(f"{k}: {v}")


if __name__ == "__main__":
    main()
