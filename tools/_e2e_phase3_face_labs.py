"""E2E: apply Phase 3 face offsets to HIRE-56 verify Labs → nearest class."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.analysis import (  # noqa: E402
    FACE_NORMAL_LAB,
    delta_e_ref_health_score,
    lab_cie76,
    nearest_face_class,
)
from app.color_temp_capture import read_log_rows, resolve_lab_offset  # noqa: E402

samples = [
    ("pc", 6500, "verify-pc-6500-record409"),
    ("phone", 6500, "verify-phone-6500-record410"),
    ("pc", 4200, "verify-pc-4200-record414"),
    ("phone", 4200, "verify-phone-4200-record417"),
    ("pc", 2700, "verify-pc-2700-record422"),
    ("phone", 2700, "verify-phone-2700-record424"),
]
rows = read_log_rows(ROOT / "docs" / "color-temp-verify-log.csv")
out = []
print("FACE_NORMAL", FACE_NORMAL_LAB)
for cam, kelvin, batch in samples:
    face = next(r for r in rows if r.get("batch_id") == batch and r.get("modality") == "face")
    raw = {
        "L": float(face["L"]),
        "a_star": float(face["a_star"]),
        "b_star": float(face["b_star"]),
    }
    off = resolve_lab_offset(
        device_key=face.get("device_key"),
        camera_kind=cam,
        modality="face",
        cct_k=kelvin,
    )
    adj = {
        "L": raw["L"] + off["L"],
        "a_star": raw["a_star"] + off["a_star"],
        "b_star": raw["b_star"] + off["b_star"],
    }
    cls = nearest_face_class(adj)
    de = lab_cie76(adj, FACE_NORMAL_LAB)
    health = delta_e_ref_health_score(de)
    row = {
        "camera": cam,
        "kelvin": kelvin,
        "batch": batch,
        "raw": {k: round(v, 2) for k, v in raw.items()},
        "offset": {k: round(float(v), 2) for k, v in off.items()},
        "adjusted": {k: round(v, 2) for k, v in adj.items()},
        "nearest_class": cls["id"],
        "api_pattern": cls.get("api_pattern"),
        "delta_e": round(de, 2),
        "health": health,
    }
    out.append(row)
    print(
        f"{cam} {kelvin}: adj=({row['adjusted']['L']},{row['adjusted']['a_star']},{row['adjusted']['b_star']}) "
        f"class={cls['id']} dE={de:.2f} health={health}"
    )

path = ROOT / "docs" / "color-temp-captures" / "phase3-e2e-face-labs.json"
path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", path)
