"""Fit micro-adjust coeffs from capture log and print PC vs phone summary."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import fit_micro_adjustments  # noqa: E402
from tools._pc_vs_phone_compare import main as compare_main  # noqa: E402


def main() -> int:
    result = fit_micro_adjustments(write=True)
    print(json.dumps({k: result.get(k) for k in ("status", "invented", "coeff_path", "note", "summary")}, ensure_ascii=False, indent=2))
    coeffs = (result.get("coefficients") or {}).get("phone_to_pc_modality_offset") or {}
    print("phone_to_pc_modality_offset", json.dumps(coeffs, ensure_ascii=False, indent=2))
    devices = (result.get("coefficients") or {}).get("devices") or {}
    for key, entry in devices.items():
        if key in ("pc", "phone"):
            continue
        print(f"device {key} kelvin_lab_offset keys={list((entry.get('kelvin_lab_offset') or {}).keys())}")
    print("\n--- compare after fit file written ---")
    compare_main()
    return 0 if result.get("status") == "fitted" else 1


if __name__ == "__main__":
    raise SystemExit(main())
