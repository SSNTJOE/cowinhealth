"""Persist latest PC 2700K record and print 6500/4200/2700 summary."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    append_rows,
    ensure_log_files,
    extract_rows_from_report,
    read_log_rows,
    summarize_batches,
)
from app.db import connect  # noqa: E402
from tools._persist_pc_kelvin_batches import DUMP_DIR, enrich, reports_from  # noqa: E402


def pick_2700_record(cur) -> dict | None:
    cur.execute(
        """
        SELECT record_id, record_date, face_color, tongue_body_color, tongue_coat_color,
               complexion_label, complexion_hex, face_grid_json, tongue_grid_json,
               organ_composite_json
        FROM health_records
        WHERE user_id=%s
        ORDER BY record_id DESC
        LIMIT 20
        """,
        ("user_902020",),
    )
    rows = list(cur.fetchall())
    # Prefer newest complete face+tongue not already used as 6500(386) or 4200(390).
    used = {386, 390}
    for row in rows:
        rid = int(row["record_id"])
        if rid in used:
            continue
        if row.get("face_grid_json") and row.get("tongue_grid_json"):
            return row
    for row in rows:
        if row.get("face_grid_json") and row.get("tongue_grid_json"):
            return row
    return rows[0] if rows else None


def persist_one(cur, row: dict, kelvin: int, batch: str, have: set) -> list[dict]:
    rid = int(row["record_id"])
    reports, device, lighting = reports_from(row)
    enrich(cur, reports, rid)
    rows = []
    for rep in reports:
        rows.extend(
            extract_rows_from_report(
                rep,
                camera_kind="pc",
                kelvin_announced=kelvin,
                batch_id=batch,
                source_path=f"health_records:{rid}",
                device_key=device,
                notes=f"announced {kelvin}K PC baseline record_id={rid}",
            )
        )
    filtered = []
    for r in rows:
        key = (r["camera_kind"], str(r["kelvin_announced"]), r["modality"])
        if key in have:
            print("skip existing", key)
            continue
        filtered.append(r)
        have.add(key)
    csv_path, jsonl_path, n = append_rows(filtered)
    DUMP_DIR.mkdir(parents=True, exist_ok=True)
    dump = DUMP_DIR / f"{batch}.json"
    dump.write_text(
        json.dumps(
            {
                "record_id": rid,
                "kelvin": kelvin,
                "camera": "pc",
                "face_color": row.get("face_color"),
                "tongue_body_color": row.get("tongue_body_color"),
                "tongue_coat_color": row.get("tongue_coat_color"),
                "complexion_hex": row.get("complexion_hex"),
                "reports": reports,
                "lighting": lighting,
            },
            ensure_ascii=False,
            default=str,
        ),
        encoding="utf-8",
    )
    print(f"=== {kelvin}K record {rid} appended={n} ===")
    print(f"dump={dump.resolve()}")
    print(f"csv={csv_path.resolve()}")
    print(f"jsonl={jsonl_path.resolve()}")
    for r in filtered or rows:
        print(
            f"  {r['modality']}: {r.get('judgment_label')} "
            f"L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} hex={r.get('rgb_hex')}"
        )
    return filtered or rows


def main() -> None:
    ensure_log_files()
    # Ensure 6500/4200 first.
    from tools._persist_pc_kelvin_batches import main as persist_prior

    persist_prior()

    existing = read_log_rows()
    have = {
        (r.get("camera_kind"), str(r.get("kelvin_announced")), r.get("modality"))
        for r in existing
    }
    conn = connect()
    try:
        with conn.cursor() as cur:
            row = pick_2700_record(cur)
            if not row:
                print("no record for 2700")
                return
            persist_one(cur, row, 2700, f"pc-2700-record{row['record_id']}", have)
    finally:
        conn.close()

    rows = read_log_rows()
    print("\n===== PC three-kelvin summary =====")
    for kelvin in (6500, 4200, 2700):
        print(f"\n-- PC {kelvin}K --")
        subset = [
            r
            for r in rows
            if r.get("camera_kind") == "pc" and str(r.get("kelvin_announced")) == str(kelvin)
        ]
        if not subset:
            print("  MISSING")
            continue
        for r in subset:
            print(
                f"  {r.get('modality')}: {r.get('judgment_label')} | "
                f"Lab L={r.get('L')} a*={r.get('a_star')} b*={r.get('b_star')} | "
                f"RGB {r.get('rgb_hex')} | cct_est={r.get('cct_estimated')} cct_raw={r.get('cct_raw')} | "
                f"src={r.get('source_path')} batch={r.get('batch_id')}"
            )

    # Simple variance notes across face/tongue/coating Lab a*
    print("\n===== variance notes =====")
    by_mod: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("camera_kind") != "pc":
            continue
        by_mod.setdefault(r.get("modality") or "", []).append(r)
    for mod, items in by_mod.items():
        labs = []
        labels = []
        for r in sorted(items, key=lambda x: int(float(x.get("kelvin_announced") or 0)), reverse=True):
            try:
                L = float(r["L"]) if r.get("L") not in (None, "") else None
                a = float(r["a_star"]) if r.get("a_star") not in (None, "") else None
                b = float(r["b_star"]) if r.get("b_star") not in (None, "") else None
            except ValueError:
                L = a = b = None
            labs.append((r.get("kelvin_announced"), L, a, b, r.get("rgb_hex")))
            labels.append((r.get("kelvin_announced"), r.get("judgment_bias") or r.get("judgment_label")))
        print(f"{mod} labels: {labels}")
        print(f"{mod} Lab(L,a*,b*)/hex by K: {labs}")
        as_ = [x[2] for x in labs if x[2] is not None]
        bs_ = [x[3] for x in labs if x[3] is not None]
        Ls = [x[1] for x in labs if x[1] is not None]
        if len(as_) >= 2:
            print(f"  Δa* range={max(as_)-min(as_):.1f}  Δb* range={max(bs_)-min(bs_):.1f}  ΔL range={max(Ls)-min(Ls):.1f}")
        uniq = {str(x[1]) for x in labels}
        print(f"  judgment text unique count={len(uniq)}")

    print("\npaths:")
    print(" csv=", (ROOT / "docs" / "color-temp-calib-log.csv").resolve())
    print(" jsonl=", (ROOT / "docs" / "color-temp-calib-log.jsonl").resolve())
    print(" dumps=", DUMP_DIR.resolve())
    print(" protocol=", (ROOT / "docs" / "color-temp-calib-protocol.md").resolve())
    print("summary", json.dumps(summarize_batches(), ensure_ascii=False))


if __name__ == "__main__":
    main()
