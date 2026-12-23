#!/usr/bin/env python3
"""HIRE-141: multi-id 第N、M格 lines must match grid-cell classifier (parity with JS/KT)."""
from __future__ import annotations

import re
import sys

# Same pattern as app.js isGridCellFinding / BodyMap.kt isGridCellFinding.
GRID_CELL_RE = re.compile(r"第\s*\d+(?:\s*[、，,]\s*\d+)*\s*格")

MUST_MATCH = [
    "第9、11格黃褐斑 → 子宮虛熱",
    "第7、9、10、11格黃褐斑 → 子宮虛熱（教學對應雌激素波動，非檢驗數值）",
    "第7、9格兩頰孤立嫩紅 → 肝腎陰虛（教學示範，非中醫診斷）",
    "第10、11格下頜枯白 → 脾腎陽虛",
    "第8格下半左右實熱 → 胃",
    "額頭（第2格）實熱 → 心火",
    "下巴第12格與人中（第8格下）偏暗、發青或發白 → 子宮虛寒",
    "第 5 格上半實熱 → 心",
]

MUST_NOT = [
    "臉：肺實熱、腸胃實熱",
    "舌質：偏紅",
    "子宮虛熱",
    "MST：2",
]


def main() -> int:
    failed = 0
    for s in MUST_MATCH:
        if not GRID_CELL_RE.search(s):
            print(f"FAIL expected match: {s}", file=sys.stderr)
            failed += 1
        else:
            print(f"OK match: {s[:40]}")
    for s in MUST_NOT:
        if GRID_CELL_RE.search(s):
            print(f"FAIL unexpected match: {s}", file=sys.stderr)
            failed += 1
        else:
            print(f"OK no-match: {s}")
    if failed:
        print(f"{failed} FAIL", file=sys.stderr)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
