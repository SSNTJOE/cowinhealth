"""Full verify-round summary + micro-adjust update decision."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.color_temp_capture import (  # noqa: E402
    DEFAULT_VERIFY_CSV,
    VERIFY_REFIT_HINT_DE,
    compare_verify_rows,
    read_log_rows,
)

rows = read_log_rows(ROOT / DEFAULT_VERIFY_CSV)
batches = sorted({r.get("batch_id") for r in rows if str(r.get("batch_id") or "").startswith("verify-")})

pairs = [
    ("pc", 6500, "verify-pc-6500-record409", None),
    ("phone", 6500, "verify-phone-6500-record410", "verify-pc-6500-record409"),
    ("pc", 4200, "verify-pc-4200-record414", None),
    ("phone", 4200, "verify-phone-4200-record417", "verify-pc-4200-record414"),
    ("pc", 2700, "verify-pc-2700-record422", None),
    ("phone", 2700, "verify-phone-2700-record424", "verify-pc-2700-record422"),
]

summary = {"rounds": [], "decision": {}}
hint_face = 0
hint_coat = 0
hint_tongue = 0
n_face = 0
n_coat = 0
n_tongue = 0

for cam, kelvin, batch, pc_batch in pairs:
    br = [r for r in rows if r.get("batch_id") == batch]
    if not br:
        summary["rounds"].append({"batch": batch, "status": "missing"})
        continue
    device = br[0].get("device_key")
    cmp_ = compare_verify_rows(br, camera_kind=cam, kelvin=kelvin, device_key=device)
    vs_pc = {}
    if pc_batch:
        pc = {r["modality"]: r for r in rows if r.get("batch_id") == pc_batch}
        for r in br:
            mod = r.get("modality")
            c = pc.get(mod)
            if not c:
                continue
            dL = float(r["L"]) - float(c["L"])
            da = float(r["a_star"]) - float(c["a_star"])
            db = float(r["b_star"]) - float(c["b_star"])
            vs_pc[mod] = {
                "dL": round(dL, 2),
                "da": round(da, 2),
                "db": round(db, 2),
                "dE": round((dL * dL + da * da + db * db) ** 0.5, 2),
                "pc_label": c.get("judgment_label"),
            }
    round_out = {
        "batch": batch,
        "camera": cam,
        "kelvin": kelvin,
        "labels": {r.get("modality"): r.get("judgment_label") for r in br},
        "labs": {
            r.get("modality"): {
                "L": float(r["L"]),
                "a_star": float(r["a_star"]),
                "b_star": float(r["b_star"]),
                "hex": r.get("rgb_hex"),
            }
            for r in br
        },
        "vs_baseline_dE": {
            c["modality"]: (c.get("vs_baseline_raw") or {}).get("delta_e")
            for c in cmp_["comparisons"]
            if c.get("modality")
        },
        "vs_ref_adj_dE": {
            c["modality"]: (c.get("vs_reference_adjusted") or {}).get("delta_e")
            for c in cmp_["comparisons"]
            if c.get("modality")
        },
        "vs_pc_verify_dE": {m: v["dE"] for m, v in vs_pc.items()},
        "vs_pc_verify": vs_pc,
        "refit_hints": cmp_.get("refit_hint_modalities") or [],
        "confounded": [
            c["modality"] for c in cmp_["comparisons"] if c.get("confounded")
        ],
    }
    summary["rounds"].append(round_out)
    for c in cmp_["comparisons"]:
        mod = c.get("modality")
        if c.get("confounded"):
            continue
        de = (c.get("vs_reference_adjusted") or {}).get("delta_e")
        if de is None:
            continue
        if mod == "face":
            n_face += 1
            if float(de) >= VERIFY_REFIT_HINT_DE:
                hint_face += 1
        elif mod == "coating":
            n_coat += 1
            if float(de) >= VERIFY_REFIT_HINT_DE:
                hint_coat += 1
        elif mod == "tongue":
            n_tongue += 1
            if float(de) >= VERIFY_REFIT_HINT_DE:
                hint_tongue += 1

# Decision: update only if face OR coating show repeated same-direction failure across ≥2 kelvins
# without being explainable as one-off warm-lamp session noise. Prefer no update if only tongue.
update = False
reasons = []
if n_face and hint_face >= 2:
    update = True
    reasons.append(f"face adj→PC4200 ΔE≥{VERIFY_REFIT_HINT_DE} on {hint_face}/{n_face} non-confounded rounds")
if n_coat and hint_coat >= 2:
    update = True
    reasons.append(f"coating adj→PC4200 ΔE≥{VERIFY_REFIT_HINT_DE} on {hint_coat}/{n_coat} rounds")
if n_tongue and hint_tongue >= 2:
    reasons.append(
        f"tongue often high ({hint_tongue}/{n_tongue}) but treat cautiously (stain/framing); alone not enough"
    )

# Special: if only 2700 face/coat diverge hard while 4200 face OK, prefer session-specific note over global refit
face_4200 = next(
    (
        r
        for r in summary["rounds"]
        if r.get("camera") == "pc" and r.get("kelvin") == 4200
    ),
    None,
)
face_ok_4200 = False
if face_4200:
    de = (face_4200.get("vs_ref_adj_dE") or {}).get("face")
    face_ok_4200 = de is not None and float(de) < VERIFY_REFIT_HINT_DE

phone_face_4200 = next(
    (
        r
        for r in summary["rounds"]
        if r.get("camera") == "phone" and r.get("kelvin") == 4200
    ),
    None,
)
phone_face_ok = False
if phone_face_4200:
    de = (phone_face_4200.get("vs_ref_adj_dE") or {}).get("face")
    phone_face_ok = de is not None and float(de) < VERIFY_REFIT_HINT_DE

if face_ok_4200 and phone_face_ok and update:
    # Downgrade: reference CCT face is OK — likely 2700 session warm cast / tongue framing, not global coeff failure
    update = False
    reasons.append(
        "DOWNGRADE: PC+phone face at 4200 within soft gate → keep current coeffs; 2700 divergences look session/lighting-specific"
    )

summary["decision"] = {
    "update_micro_adjust": update,
    "reasons": reasons,
    "hint_counts": {
        "face": f"{hint_face}/{n_face}",
        "coating": f"{hint_coat}/{n_coat}",
        "tongue": f"{hint_tongue}/{n_tongue}",
    },
    "policy": (
        "Update coeffs only when face/coating repeatedly fail adj→PC4200 across kelvins; "
        "do not rewrite from a single warm 2700 session or confounded tongue."
    ),
}

out = ROOT / "docs" / "color-temp-captures" / "verify-round-summary.json"
out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary["decision"], ensure_ascii=False, indent=2))
print("---rounds---")
for r in summary["rounds"]:
    if r.get("status") == "missing":
        print("MISSING", r.get("batch"))
        continue
    print(
        f"{r['camera']} {r['kelvin']}: face_dE_base={(r.get('vs_baseline_dE') or {}).get('face')} "
        f"face_adj={(r.get('vs_ref_adj_dE') or {}).get('face')} "
        f"coat_adj={(r.get('vs_ref_adj_dE') or {}).get('coating')} "
        f"tongue_adj={(r.get('vs_ref_adj_dE') or {}).get('tongue')} "
        f"vsPC={r.get('vs_pc_verify_dE')} hints={r.get('refit_hints')} conf={r.get('confounded')}"
    )
print("wrote", out)
