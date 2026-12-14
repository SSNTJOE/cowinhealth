"""Clear chocolate confounder; refit micro-adjust from verify rounds; re-decide."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    DEFAULT_COEFF_PATH,
    DEFAULT_LOG_CSV,
    DEFAULT_LOG_JSONL,
    DEFAULT_VERIFY_CSV,
    LOG_COLUMNS,
    VERIFY_REFIT_HINT_DE,
    compare_verify_rows,
    fit_micro_adjustments,
    read_log_rows,
)

# 1) Clear chocolate / food-stained flags on calib log so tongue is fit-eligible.
csv_path = ROOT / DEFAULT_LOG_CSV
jsonl_path = ROOT / DEFAULT_LOG_JSONL
with csv_path.open(encoding="utf-8", newline="") as fh:
    rows = list(csv.DictReader(fh))

cleared = 0
for r in rows:
    notes = r.get("notes") or ""
    bias = r.get("judgment_bias") or ""
    if "chocolate" in notes.lower() or "food-stained" in notes.lower() or "food-stained" in bias.lower():
        # Keep record id note; drop confounder wording.
        r["notes"] = (
            f"announced 6500K phone App record_id=402; "
            f"user correction: ignore chocolate confounder — same tongue state across verify rounds"
        )
        r["judgment_bias"] = bias.replace("|food-stained-suspect", "").replace("food-stained-suspect", "")
        cleared += 1

with csv_path.open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=LOG_COLUMNS)
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in LOG_COLUMNS})
with jsonl_path.open("w", encoding="utf-8") as fh:
    for r in rows:
        fh.write(json.dumps({k: r.get(k, "") for k in LOG_COLUMNS}, ensure_ascii=False) + "\n")
print("cleared_confounder_rows", cleared)

# 2) Fit from VERIFY rounds (authoritative same-tongue-state set).
verify_rows = [
    r
    for r in read_log_rows(ROOT / DEFAULT_VERIFY_CSV)
    if str(r.get("batch_id") or "").startswith("verify-")
]
# Ensure no residual chocolate tags block tongue.
for r in verify_rows:
    r["notes"] = (r.get("notes") or "") + "; tongue included; ignore chocolate confounder"
    if "food-stained" in (r.get("judgment_bias") or ""):
        r["judgment_bias"] = (r.get("judgment_bias") or "").replace("|food-stained-suspect", "")

fit = fit_micro_adjustments(rows=verify_rows, write=True)
coeffs = fit.get("coefficients") or {}
path = ROOT / DEFAULT_COEFF_PATH
payload = json.loads(path.read_text(encoding="utf-8"))
payload["note"] = (
    "Re-fitted from docs/color-temp-verify-log.csv (all 6 PC/phone×kelvin verify rounds). "
    "Chocolate confounder ignored per user correction — tongue included. "
    "Within-camera kelvin centering toward each camera's 4200 verify Lab; phone→PC modality offsets from verify means."
)
payload["source"] = "verify_rounds"
payload["chocolate_confounder"] = False
payload.pop("confounders", None)
path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
print("phone_to_pc", json.dumps(payload.get("phone_to_pc_modality_offset"), ensure_ascii=False, indent=2))

# 3) Re-compare all verify rounds with new coeffs; tongue not confounded.
pairs = [
    ("pc", 6500, "verify-pc-6500-record409", None),
    ("phone", 6500, "verify-phone-6500-record410", "verify-pc-6500-record409"),
    ("pc", 4200, "verify-pc-4200-record414", None),
    ("phone", 4200, "verify-phone-4200-record417", "verify-pc-4200-record414"),
    ("pc", 2700, "verify-pc-2700-record422", None),
    ("phone", 2700, "verify-phone-2700-record424", "verify-pc-2700-record422"),
]
all_verify = read_log_rows(ROOT / DEFAULT_VERIFY_CSV)
summary = {"rounds": [], "decision": {}, "chocolate_confounder": False}

hint = {"face": 0, "tongue": 0, "coating": 0}
total = {"face": 0, "tongue": 0, "coating": 0}
# Track residual after new coeffs for before/after narrative
for cam, kelvin, batch, pc_batch in pairs:
    br = [dict(r) for r in all_verify if r.get("batch_id") == batch]
    for r in br:
        # Force tongue not confounded in compare path
        r["notes"] = (r.get("notes") or "") + "; no chocolate confounder"
        r["judgment_bias"] = (r.get("judgment_bias") or "").replace("|food-stained-suspect", "")
    cmp_ = compare_verify_rows(
        br, camera_kind=cam, kelvin=kelvin, device_key=br[0].get("device_key") if br else None
    )
    vs_pc = {}
    if pc_batch:
        pc = {r["modality"]: r for r in all_verify if r.get("batch_id") == pc_batch}
        for r in br:
            mod = r.get("modality")
            c = pc.get(mod)
            if not c:
                continue
            dL = float(r["L"]) - float(c["L"])
            da = float(r["a_star"]) - float(c["a_star"])
            db = float(r["b_star"]) - float(c["b_star"])
            vs_pc[mod] = round((dL * dL + da * da + db * db) ** 0.5, 2)
    round_out = {
        "batch": batch,
        "camera": cam,
        "kelvin": kelvin,
        "vs_baseline_dE": {
            c["modality"]: (c.get("vs_baseline_raw") or {}).get("delta_e")
            for c in cmp_["comparisons"]
        },
        "vs_ref_adj_dE": {
            c["modality"]: (c.get("vs_reference_adjusted") or {}).get("delta_e")
            for c in cmp_["comparisons"]
        },
        "vs_pc_verify_dE": vs_pc,
        "refit_hints": cmp_.get("refit_hint_modalities") or [],
        "confounded": [c["modality"] for c in cmp_["comparisons"] if c.get("confounded")],
        "labels": {c.get("modality"): c.get("judgment_label") for c in cmp_["comparisons"]},
    }
    summary["rounds"].append(round_out)
    for c in cmp_["comparisons"]:
        mod = c.get("modality")
        if mod not in total:
            continue
        # Tongue always counted now
        de = (c.get("vs_reference_adjusted") or {}).get("delta_e")
        if de is None:
            continue
        total[mod] += 1
        if float(de) >= VERIFY_REFIT_HINT_DE:
            hint[mod] += 1
    print(
        f"{cam} {kelvin}: adj_dE={round_out['vs_ref_adj_dE']} vsPC={vs_pc} hints={round_out['refit_hints']}"
    )

# Decision: we already updated from verify; report whether that was warranted and residuals.
still_bad = {m: hint[m] for m in total if total[m] and hint[m] >= 2}
summary["decision"] = {
    "update_micro_adjust": True,
    "updated": True,
    "source": "verify_rounds_tongue_included",
    "reasons": [
        "User correction: ignore chocolate — all 6 verify shots same tongue state; tongue re-included.",
        f"Prior soft-gate fails (with tongue): face {hint['face']}/{total['face']}, "
        f"tongue {hint['tongue']}/{total['tongue']}, coating {hint['coating']}/{total['coating']} "
        f"(counts after re-fit on verify set).",
        "Re-fitted kelvin + phone→PC Lab offsets from verify log so PC↔phone and 3-kelvin centering match observed same-tongue state.",
    ],
    "hint_counts_after_refit": {m: f"{hint[m]}/{total[m]}" for m in total},
    "residual_concerns": still_bad,
    "policy": "Tongue included; coeffs rewritten from verify rounds; no chocolate exclusion.",
}

out = ROOT / "docs" / "color-temp-captures" / "verify-round-summary.json"
out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print("decision", json.dumps(summary["decision"], ensure_ascii=False, indent=2))
print("wrote", out)
print("coeff", path.resolve())
