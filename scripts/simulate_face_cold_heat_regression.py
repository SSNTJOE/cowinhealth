"""Offline face cold/heat redistribution after centroid retarget.

Reads last ~80 health_records.face_grid_json rows via app DB config.
Skips eye cells 4/6 (sclera mask lives in production path).
Supports iterative tuning rules:
  - cold-family target 20–35%; if >45% nudge FACE_NORMAL a* 7.5→6.0
  - if heat-family >35%, raise heat class a* by +1.5
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import MYSQL_DATABASE, MYSQL_HOST, MYSQL_PASSWORD, MYSQL_PORT, MYSQL_USER  # noqa: E402
from app.db import connect  # noqa: E402

FACE_NORMAL_LAB = (70.0, 7.5, -8.0)
FACE_CLASSES = {
    "normal": ((70.0, 7.5, -8.0), "健康"),
    "excess_heat": ((62.0, 16.5, -5.0), "實證熱證"),
    "vacuity_heat": ((71.0, 13.5, -9.0), "虛證熱證"),
    "excess_cold": ((56.0, 2.0, -15.0), "實證寒證"),
    "vacuity_cold": ((78.0, 2.5, -11.0), "虛證寒證"),
    "damp_heat": ((63.0, 13.0, 2.0), "濕熱證"),
    "phlegm_damp": ((64.0, 6.0, 1.0), "寒濕證"),
}

LIP_NORMAL_LAB = (55.0, 18.0, -3.0)
LIP_CLASSES = {
    "lip_normal": ((55.0, 18.0, -3.0), "健康"),
    "lip_excess_heat": ((46.0, 26.5, -1.0), "實證熱證"),
    "lip_vacuity_heat": ((56.0, 24.5, -4.0), "虛證熱證"),
    "lip_vacuity_cold": ((63.0, 10.5, -5.0), "虛證寒證"),
    "lip_excess_cold": ((45.0, 11.0, -10.0), "實證寒證"),
}

COLD_PATTERNS = {"實證寒證", "虛證寒證", "寒濕證"}
HEAT_PATTERNS = {"實證熱證", "虛證熱證", "濕熱證"}
HEALTHY_PATTERNS = {"健康", "待觀察"}
ORGAN_PATTERN_COLS = [
    "heart_pattern",
    "liver_pattern",
    "spleen_pattern",
    "lung_pattern",
    "kidney_pattern",
    "gallbladder_pattern",
    "large_intestine_pattern",
    "small_intestine_pattern",
    "stomach_pattern",
]


def cie76(lab1, lab2) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(lab1, lab2)))


def new_delta_e_health_score(delta_e: float) -> float:
    if delta_e <= 6.5:
        return round(10 - (delta_e / 6.5) * 2, 1)
    if delta_e <= 12.0:
        return round(7 - ((delta_e - 6.5) / 5.5) * 2, 1)
    return max(1.0, round(4 - ((delta_e - 12.0) / 10.0) * 3, 1))


def classify_cell(lab, classes, ref_normal):
    de_normal = cie76(lab, ref_normal)
    score = new_delta_e_health_score(de_normal)
    if score >= 8.0:
        return "健康", score, de_normal, "normal"
    best_id, (centroid, pattern) = min(
        classes.items(), key=lambda item: cie76(lab, item[1][0])
    )
    if 5.0 <= score < 8.0 and best_id not in ("normal", "lip_normal"):
        return "待觀察", score, de_normal, best_id
    return pattern, score, de_normal, best_id


def extract_lab(cell_dict) -> tuple[float, float, float] | None:
    lab = cell_dict.get("lab")
    if isinstance(lab, dict):
        L = lab.get("L")
        a = lab.get("a", lab.get("a_star"))
        b = lab.get("b", lab.get("b_star"))
        if L is None or a is None or b is None:
            return None
        return (float(L), float(a), float(b))
    if isinstance(lab, (list, tuple)) and len(lab) >= 3:
        return (float(lab[0]), float(lab[1]), float(lab[2]))
    if all(k in cell_dict for k in ("L", "a", "b")):
        return (float(cell_dict["L"]), float(cell_dict["a"]), float(cell_dict["b"]))
    return None


def family_shares(counter: Counter) -> dict[str, float]:
    total = sum(counter.values()) or 1
    cold = sum(counter[k] for k in COLD_PATTERNS)
    heat = sum(counter[k] for k in HEAT_PATTERNS)
    healthy = sum(counter[k] for k in HEALTHY_PATTERNS)
    other = total - cold - heat - healthy
    return {
        "total": total,
        "cold_pct": 100.0 * cold / total,
        "heat_pct": 100.0 * heat / total,
        "healthy_pct": 100.0 * healthy / total,
        "other_pct": 100.0 * other / total,
        "cold": cold,
        "heat": heat,
        "healthy": healthy,
    }


def print_counter(title: str, counter: Counter) -> dict[str, float]:
    shares = family_shares(counter)
    print(f"\n=== {title} (n={shares['total']}) ===")
    for k, v in counter.most_common():
        pct = 100.0 * v / shares["total"] if shares["total"] else 0
        print(f"  {k:<10} : {v:>4} ({pct:5.1f}%)")
    print(
        f"  >> cold={shares['cold_pct']:.1f}% heat={shares['heat_pct']:.1f}% "
        f"healthy/watch={shares['healthy_pct']:.1f}% other={shares['other_pct']:.1f}%"
    )
    return shares


def load_rows(limit: int = 80):
    conn = connect()
    cur = conn.cursor()
    cols = ", ".join(["record_id", "face_grid_json", *ORGAN_PATTERN_COLS])
    cur.execute(
        f"""
        SELECT {cols}
        FROM health_records
        WHERE face_grid_json IS NOT NULL AND face_grid_json <> ''
        ORDER BY record_id DESC
        LIMIT %s
        """,
        (limit,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return rows


def simulate(rows, face_normal, face_classes, lip_normal, lip_classes):
    face_counter: Counter = Counter()
    lip_counter: Counter = Counter()
    organ_counter: Counter = Counter()
    before_organ: Counter = Counter()

    for row in rows:
        for col in ORGAN_PATTERN_COLS:
            before_organ[str(row.get(col) or "未定")] += 1
        try:
            grid = json.loads(row["face_grid_json"])
        except Exception:
            continue
        cells = grid.get("cells") if isinstance(grid, dict) else None
        if not isinstance(cells, list):
            continue
        # Worst face pattern per organ from reclassified cells (approx Phase-1).
        organ_best: dict[str, tuple[float, str]] = {}
        for cell in cells:
            if not isinstance(cell, dict):
                continue
            cell_id = int(cell.get("id") or 0)
            if cell_id in (4, 6):
                continue
            lab = extract_lab(cell)
            if not lab:
                continue
            is_lip = cell_id == 12
            pattern, score, _de, _cid = classify_cell(
                lab,
                lip_classes if is_lip else face_classes,
                lip_normal if is_lip else face_normal,
            )
            if is_lip:
                lip_counter[pattern] += 1
            else:
                face_counter[pattern] += 1
            organs = cell.get("organs")
            # Prefer English targets if present via color_health later; map from api organs string poorly.
            # Use stored color_health block organs when present on face blocks is hard offline;
            # approximate via cell targets from layout names is noisy. Prefer color_health after.
            api = cell.get("api_pattern")
            # Collect organs from face_blocks equivalent: use cell organs zh list via targets field absent.
            # Fall back: attach pattern to organs listed in color_health after full pass.
            _ = api
            for organ in cell.get("organ_keys") or []:
                prev = organ_best.get(organ)
                if prev is None or score < prev[0]:
                    organ_best[organ] = (score, pattern)

        # Prefer color_health organ map structure if we can rebuild from cells' api organs.
        ch = (grid.get("color_health") or {}).get("organ_patterns") or {}
        # Re-score using cell health: take each organ's current mapping cell via blocks.
        blocks = (grid.get("color_health") or {}).get("blocks") or []
        if blocks:
            for block in blocks:
                lab = None
                # blocks don't store lab; match by label face-{id}
                label = str(block.get("label") or "")
                cell_id = None
                if label.startswith("face-"):
                    tail = label.split("-")[1]
                    if tail.isdigit():
                        cell_id = int(tail)
                if cell_id in (4, 6):
                    continue
                matched = next((c for c in cells if c.get("id") == cell_id), None) if cell_id else None
                if matched is None and cell_id == 12:
                    matched = next((c for c in cells if c.get("id") == 12), None)
                if matched is None:
                    # zone blocks: face-8-* — use first matching split? skip complex zones for organ tally
                    continue
                lab = extract_lab(matched)
                if not lab:
                    continue
                is_lip = cell_id == 12
                pattern, score, _de, _cid = classify_cell(
                    lab,
                    lip_classes if is_lip else face_classes,
                    lip_normal if is_lip else face_normal,
                )
                for organ in block.get("organs") or []:
                    prev = organ_best.get(organ)
                    if prev is None or score < prev[0]:
                        organ_best[organ] = (score, pattern)
        elif ch:
            # No blocks: keep before labels as baseline only.
            pass

        for _organ, (_score, pattern) in organ_best.items():
            organ_counter[pattern] += 1

    return before_organ, face_counter, lip_counter, organ_counter


def apply_tuning(face_normal, face_classes, cold_pct, heat_pct):
    """Return (face_normal, face_classes, notes) after one tuning step."""
    notes = []
    fn = list(face_normal)
    fc = copy.deepcopy(face_classes)
    changed = False
    if cold_pct > 45.0 and abs(fn[1] - 7.5) < 1e-6:
        fn[1] = 6.0
        # Keep normal centroid in classes in sync.
        pat = fc["normal"][1]
        fc["normal"] = ((fn[0], fn[1], fn[2]), pat)
        notes.append("nudge FACE_NORMAL a*: 7.5 → 6.0 (cold>45%)")
        changed = True
    if heat_pct > 35.0:
        for key in ("excess_heat", "vacuity_heat"):
            cent, pat = fc[key]
            fc[key] = ((cent[0], cent[1] + 1.5, cent[2]), pat)
        notes.append("raise heat class a* by +1.5 (heat>35%)")
        changed = True
    return tuple(fn), fc, notes, changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=80)
    parser.add_argument("--max-iters", type=int, default=4)
    args = parser.parse_args()

    print(
        f"DB {MYSQL_USER}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE} "
        f"(password={'set' if MYSQL_PASSWORD else 'EMPTY'})"
    )
    rows = load_rows(args.limit)
    print(f"Loaded {len(rows)} face_grid records")

    face_normal = FACE_NORMAL_LAB
    face_classes = copy.deepcopy(FACE_CLASSES)
    lip_normal = LIP_NORMAL_LAB
    lip_classes = copy.deepcopy(LIP_CLASSES)

    history = []
    for it in range(1, args.max_iters + 1):
        before_organ, face_counter, lip_counter, organ_counter = simulate(
            rows, face_normal, face_classes, lip_normal, lip_classes
        )
        if it == 1:
            print_counter("BEFORE stored organ *_pattern", before_organ)
        face_shares = print_counter(
            f"ITER {it} face cells (skip 4/6) normal={face_normal}", face_counter
        )
        print_counter(f"ITER {it} lips (cell 12)", lip_counter)
        organ_shares = print_counter(f"ITER {it} organ-from-blocks (approx)", organ_counter)
        history.append(
            {
                "iter": it,
                "face_normal": face_normal,
                "face_cold_pct": face_shares["cold_pct"],
                "face_heat_pct": face_shares["heat_pct"],
                "face_healthy_pct": face_shares["healthy_pct"],
                "organ_cold_pct": organ_shares["cold_pct"],
                "organ_heat_pct": organ_shares["heat_pct"],
                "organ_healthy_pct": organ_shares["healthy_pct"],
                "face_classes_heat_a": {
                    k: face_classes[k][0][1] for k in ("excess_heat", "vacuity_heat")
                },
            }
        )
        cold_pct = face_shares["cold_pct"]
        heat_pct = face_shares["heat_pct"]
        in_band = 20.0 <= cold_pct <= 35.0
        heat_ok = heat_pct <= 35.0
        if in_band and heat_ok:
            print(f"\nStable at iter {it}: cold in 20–35% and heat ≤35%.")
            break
        if cold_pct < 20.0 and heat_ok:
            print(
                f"\nCold {cold_pct:.1f}% is under 20–35% target but >45% nudge does not apply; "
                "keeping locked FACE_NORMAL (no upward a* lever)."
            )
            break
        face_normal, face_classes, notes, changed = apply_tuning(
            face_normal, face_classes, cold_pct, heat_pct
        )
        if not changed:
            print("\nNo further tuning levers (rules exhausted).")
            break
        print("Tuning:", "; ".join(notes))

    print("\n=== ITERATION SUMMARY ===")
    for h in history:
        print(
            f"iter{h['iter']}: normal={h['face_normal']} "
            f"face cold/heat/healthy={h['face_cold_pct']:.1f}/{h['face_heat_pct']:.1f}/{h['face_healthy_pct']:.1f}% "
            f"organ cold/heat/healthy={h['organ_cold_pct']:.1f}/{h['organ_heat_pct']:.1f}/{h['organ_healthy_pct']:.1f}% "
            f"heat_a*={h['face_classes_heat_a']}"
        )
    final = history[-1]
    print(
        "\nRECOMMENDED_LOCK "
        f"FACE_NORMAL_LAB={final['face_normal']} "
        f"excess_heat_a={face_classes['excess_heat'][0][1]} "
        f"vacuity_heat_a={face_classes['vacuity_heat'][0][1]}"
    )


if __name__ == "__main__":
    main()
