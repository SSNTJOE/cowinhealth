# -*- coding: utf-8 -*-
"""Unit: missing-row race helper + update_recipe no-op path stays silent."""
from __future__ import annotations


def main() -> None:
    from app.recipe_ensure import _is_missing_recipe_row_error

    assert _is_missing_recipe_row_error(RuntimeError("找不到要更新的食譜列：123"))
    assert _is_missing_recipe_row_error(
        RuntimeError("MySQL recipe write failed; 找不到要更新的食譜列：9")
    )
    assert not _is_missing_recipe_row_error(RuntimeError("另一筆食譜正在建立中，請稍後再試"))
    assert not _is_missing_recipe_row_error(RuntimeError("沒有可更新的食譜欄位"))
    assert not _is_missing_recipe_row_error(ValueError("請輸入食譜名稱"))
    print("silent-recipe-race ok")


if __name__ == "__main__":
    main()
