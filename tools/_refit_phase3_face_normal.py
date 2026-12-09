"""Phase 3 F: refit micro-adjust toward FACE_NORMAL_LAB from HIRE-56 verify rounds.

Uses docs/color-temp-verify-log.csv (all 6 PC/phone × kelvin). Tongue included;
chocolate confounder ignored (explicit food-stain exclude only).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    DEFAULT_COEFF_PATH,
    DEFAULT_VERIFY_CSV,
    FACE_NORMAL_LAB_TARGET,
    VERIFY_REFIT_HINT_DE,
    compare_verify_rows,
    fit_micro_adjustments,
    read_log_rows,
    resolve_lab_offset,
)

# Capture pre-refit face offsets for before/after report.
old_path = ROOT / DEFAULT_COEFF_PATH
old_payload = json.loads(old_path.read_text(encoding="utf-8")) if old_path.exists() else {}
before_face = {
    "reference": old_payload.get("reference"),
    "pc_4200_face": (
        ((old_payload.get("devices") or {}).get("pc") or {})
        .get("kelvin_lab_offset", {})
        .get("4200", {})
        .get("face")
    ),
    "pc_modality_face": (
        ((old_payload.get("devices") or {}).get("pc") or {})
        .get("modality_lab_offset", {})
        .get("face")
    ),
    "phone_modality_face": (
        ((old_payload.get("devices") or {}).get("phone") or {})
        .get("modality_lab_offset", {})
        .get("face")
    ),
    "phone_to_pc_face": (old_payload.get("phone_to_pc_modality_offset") or {}).get("face"),
}

verify_rows = [
    dict(r)
    for r in read_log_rows(ROOT / DEFAULT_VERIFY_CSV)
    if str(r.get("batch_id") or "").startswith("verify-")
]
for r in verify_rows:
    r["notes"] = (r.get("notes") or "") + "; tongue included; ignore chocolate confounder"
    bias = r.get("judgment_bias") or ""
    if "food-stained" in bias:
        r["judgment_bias"] = bias.replace("|food-stained-suspect", "").replace(
            "food-stained-suspect", ""
        )

fit = fit_micro_adjustments(rows=verify_rows, write=True)
assert fit.get("status") == "fitted", fit
path = ROOT / DEFAULT_COEFF_PATH
payload = json.loads(path.read_text(encoding="utf-8"))
payload["source"] = "verify_rounds"
payload["chocolate_confounder"] = False
payload["phase"] = "phase3_f_face_normal"
payload["note"] = (
    "Phase 3 F re-fit from docs/color-temp-verify-log.csv (6 PC/phone×kelvin verify rounds). "
    "Face targets locked FACE_NORMAL_LAB (70, 7.5, −8) — not old PC-4200 cold anchor. "
    "Within-camera kelvin centering toward each camera's 4200 Lab; face modality pull to "
    "FACE_NORMAL; tongue/coating keep phone→PC. Chocolate confounder ignored — tongue included."
)
path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

pairs = [
    ("pc", 6500, "verify-pc-6500-record409", None),
    ("phone", 6500, "verify-phone-6500-record410", "verify-pc-6500-record409"),
    ("pc", 4200, "verify-pc-4200-record414", None),
    ("phone", 4200, "verify-phone-4200-record417", "verify-pc-4200-record414"),
    ("pc", 2700, "verify-pc-2700-record422", None),
    ("phone", 2700, "verify-phone-2700-record424", "verify-pc-2700-record422"),
]
all_verify = read_log_rows(ROOT / DEFAULT_VERIFY_CSV)
summary: dict = {
    "phase": "phase3_f",
    "face_normal_target": {
        "L": FACE_NORMAL_LAB_TARGET[0],
        "a_star": FACE_NORMAL_LAB_TARGET[1],
        "b_star": FACE_NORMAL_LAB_TARGET[2],
    },
    "before": before_face,
    "after": {
        "reference": payload.get("reference"),
        "face_to_normal_by_camera": payload.get("face_to_normal_by_camera"),
        "pc_modality_face": (
            ((payload.get("devices") or {}).get("pc") or {})
            .get("modality_lab_offset", {})
            .get("face")
        ),
        "phone_modality_face": (
            ((payload.get("devices") or {}).get("phone") or {})
            .get("modality_lab_offset", {})
            .get("face")
        ),
        "pc_kelvin_face": {
            k: v.get("face")
            for k, v in (
                ((payload.get("devices") or {}).get("pc") or {}).get("kelvin_lab_offset") or {}
            ).items()
        },
        "phone_kelvin_face": {
            k: v.get("face")
            for k, v in (
                ((payload.get("devices") or {}).get("phone") or {}).get("kelvin_lab_offset") or {}
            ).items()
        },
    },
    "rounds": [],
    "e2e_face_labs": [],
    "chocolate_confounder": False,
}

hint = {"face": 0, "tongue": 0, "coating": 0}
total = {"face": 0, "tongue": 0, "coating": 0}

for cam, kelvin, batch, _pc_batch in pairs:
    br = [dict(r) for r in all_verify if r.get("batch_id") == batch]
    for r in br:
        r["notes"] = (r.get("notes") or "") + "; no chocolate confounder"
    cmp_ = compare_verify_rows(
        br, camera_kind=cam, kelvin=kelvin, device_key=br[0].get("device_key") if br else None
    )
    face_cmp = next((c for c in cmp_["comparisons"] if c.get("modality") == "face"), None)
    if face_cmp:
        summary["e2e_face_labs"].append(
            {
                "batch": batch,
                "camera": cam,
                "kelvin": kelvin,
                "raw": face_cmp.get("raw_lab"),
                "offset": face_cmp.get("offset_applied"),
                "adjusted": face_cmp.get("adjusted_lab"),
                "vs_face_normal_raw_dE": (face_cmp.get("vs_reference_raw") or {}).get("delta_e"),
                "vs_face_normal_adj_dE": (face_cmp.get("vs_reference_adjusted") or {}).get(
                    "delta_e"
                ),
            }
        )
    round_out = {
        "batch": batch,
        "camera": cam,
        "kelvin": kelvin,
        "vs_ref_adj_dE": {
            c["modality"]: (c.get("vs_reference_adjusted") or {}).get("delta_e")
            for c in cmp_["comparisons"]
        },
        "refit_hints": cmp_.get("refit_hint_modalities") or [],
        "confounded": [c["modality"] for c in cmp_["comparisons"] if c.get("confounded")],
    }
    summary["rounds"].append(round_out)
    for c in cmp_["comparisons"]:
        mod = c.get("modality")
        if mod not in total:
            continue
        de = (c.get("vs_reference_adjusted") or {}).get("delta_e")
        if de is None:
            continue
        total[mod] += 1
        if float(de) >= VERIFY_REFIT_HINT_DE:
            hint[mod] += 1
    print(
        f"{cam} {kelvin}: adj_dE={round_out['vs_ref_adj_dE']} hints={round_out['refit_hints']}"
    )

# Combined offset samples (kelvin + modality) for narrative.
samples = []
for cam, kelvin in (("pc", 6500), ("pc", 4200), ("pc", 2700), ("phone", 6500), ("phone", 4200), ("phone", 2700)):
    off = resolve_lab_offset(device_key=None, camera_kind=cam, modality="face", cct_k=kelvin)
    samples.append({"camera": cam, "kelvin": kelvin, "combined_face_offset": off})
summary["combined_face_offsets"] = samples
summary["decision"] = {
    "update_micro_adjust": True,
    "updated": True,
    "source": "verify_rounds_face_normal",
    "hint_counts_after_refit": {m: f"{hint[m]}/{total[m]}" for m in total},
    "policy": "Tongue included; no chocolate exclusion; face → FACE_NORMAL_LAB (70, 7.5, −8).",
}

out = ROOT / "docs" / "color-temp-captures" / "phase3-face-normal-refit-summary.json"
out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", out)
print("face_to_normal", json.dumps(payload.get("face_to_normal_by_camera"), ensure_ascii=False, indent=2))
print("combined", json.dumps(samples, ensure_ascii=False, indent=2))
print("coeff", path.resolve())
