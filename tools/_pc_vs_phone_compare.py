"""Read-only PC vs phone comparison from the capture log. No coefficients / no algo changes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.color_temp_capture import read_log_rows, summarize_batches  # noqa: E402


def _f(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main() -> int:
    rows = read_log_rows()
    summary = summarize_batches()
    print("summary", json.dumps(summary, ensure_ascii=False))
    by: dict[tuple[str, str, str], dict] = {}
    for r in rows:
        key = (str(r.get("camera_kind")), str(r.get("kelvin_announced")), str(r.get("modality")))
        by[key] = r

    print("\n=== face / tongue / coating by camera × kelvin ===")
    for modality in ("face", "tongue", "coating"):
        print(f"\n-- {modality} --")
        for kelvin in ("6500", "4200", "2700"):
            pc = by.get(("pc", kelvin, modality))
            phone = by.get(("phone", kelvin, modality))
            def fmt(row):
                if not row:
                    return "MISSING"
                return (
                    f"{row.get('judgment_bias') or row.get('judgment_label')} "
                    f"L={row.get('L')} a*={row.get('a_star')} b*={row.get('b_star')} "
                    f"hex={row.get('rgb_hex')} src={row.get('source_path')}"
                )
            print(f"  {kelvin}K PC:    {fmt(pc)}")
            print(f"  {kelvin}K phone: {fmt(phone)}")
            if pc and phone:
                dL = None
                da = None
                db = None
                if _f(pc.get("L")) is not None and _f(phone.get("L")) is not None:
                    dL = _f(phone.get("L")) - _f(pc.get("L"))
                if _f(pc.get("a_star")) is not None and _f(phone.get("a_star")) is not None:
                    da = _f(phone.get("a_star")) - _f(pc.get("a_star"))
                if _f(pc.get("b_star")) is not None and _f(phone.get("b_star")) is not None:
                    db = _f(phone.get("b_star")) - _f(pc.get("b_star"))
                same = (pc.get("judgment_bias") or "") == (phone.get("judgment_bias") or "")
                print(
                    f"  Δ(phone-pc): dL={None if dL is None else round(dL,1)} "
                    f"da*={None if da is None else round(da,1)} "
                    f"db*={None if db is None else round(db,1)} "
                    f"bias_match={same}"
                )
    print(
        "\nnote: comparison only — fit_micro_adjustments still invents no coefficients "
        "until phone trio is user-confirmed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
