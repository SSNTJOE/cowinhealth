"""Flag phone-6500 tongue as chocolate confounder; re-fit preferring face/coating."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    DEFAULT_LOG_CSV,
    DEFAULT_LOG_JSONL,
    LOG_COLUMNS,
    fit_micro_adjustments,
    summarize_batches,
)

NOTE = (
    "announced 6500K phone App record_id=402; "
    "chocolate confounder — tongue may be food-stained; "
    "prefer face/coating for compare/re-fit; "
    "Lab b*=-10.5 purple/cold not brown — flagged by user report"
)

csv_path = ROOT / DEFAULT_LOG_CSV
jsonl_path = ROOT / DEFAULT_LOG_JSONL

with csv_path.open("r", encoding="utf-8", newline="") as fh:
    rows = list(csv.DictReader(fh))

updated = 0
for r in rows:
    if r.get("camera_kind") != "phone" or str(r.get("kelvin_announced")) != "6500":
        continue
    if r.get("modality") == "tongue":
        r["notes"] = NOTE
        r["judgment_bias"] = (r.get("judgment_bias") or "") + (
            "" if "food-stained" in (r.get("judgment_bias") or "") else "|food-stained-suspect"
        )
        updated += 1
    else:
        base = r.get("notes") or ""
        tag = "chocolate session: prefer this modality over tongue"
        if tag not in base:
            r["notes"] = (base + "; " if base else "") + tag
            updated += 1

with csv_path.open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=LOG_COLUMNS)
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in LOG_COLUMNS})

with jsonl_path.open("w", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps({k: r.get(k, "") for k in LOG_COLUMNS}, ensure_ascii=False) + "\n")

dump = ROOT / "docs" / "color-temp-captures" / "phone-6500-record402.json"
if dump.exists():
    data = json.loads(dump.read_text(encoding="utf-8"))
    data["confounders"] = {
        "tongue": {
            "type": "food_stain_suspect",
            "cause": "chocolate before shoot",
            "lab_note": "L=43.9 a*=16.9 b*=-10.5 — purple/cold, not brown; still treat as confounder",
            "fit_policy": "exclude tongue rows with food-stained/chocolate notes from micro-adjust fit; prefer face+coating",
        }
    }
    dump.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

# Fit excluding food-stained / chocolate tongue rows
fit_rows = []
for r in rows:
    notes = (r.get("notes") or "").lower()
    bias = (r.get("judgment_bias") or "").lower()
    if r.get("modality") == "tongue" and (
        "food-stained" in notes
        or "food-stained" in bias
        or "chocolate" in notes
    ):
        print("exclude_from_fit", r.get("camera_kind"), r.get("kelvin_announced"), r.get("modality"), r.get("L"))
        continue
    fit_rows.append(r)

result = fit_micro_adjustments(rows=fit_rows, write=True)
coeffs = result.get("coefficients") or {}
# Annotate payload note
path = ROOT / "docs" / "color-temp-micro-adjust.json"
payload = json.loads(path.read_text(encoding="utf-8"))
payload["confounders"] = {
    "phone_6500_tongue": {
        "record_id": 402,
        "reason": "user ate chocolate before shoot",
        "lab": {"L": 43.9, "a_star": 16.9, "b_star": -10.5},
        "brown_lab": False,
        "policy": "excluded from fit; prefer face+coating",
    }
}
payload["note"] = (
    (payload.get("note") or "")
    + " Phone-6500 tongue excluded (chocolate food-stain confounder); face+coating used for cross-device."
)
path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

print("annotated_rows", updated)
print("summary", json.dumps(summarize_batches(rows), ensure_ascii=False))
print(
    "phone_to_pc",
    json.dumps(payload.get("phone_to_pc_modality_offset"), ensure_ascii=False, indent=2),
)
print("phone_kelvin_offsets_android", json.dumps(
    (payload.get("devices") or {}).get("android:vivo-V2514", {}).get("kelvin_lab_offset"),
    ensure_ascii=False,
    indent=2,
)[:2000])
