"""Monk Skin Tone (MST 1–10) from Lab — silent classify for logging only."""

from __future__ import annotations

from typing import Any

# Official sRGB/HEX + Lab approx (req table). Nearest CIE76 Lab → MST.
MST_LAB: dict[int, dict[str, float | str]] = {
    1: {"hex": "#F6EDE4", "L": 94.2, "a": 1.5, "b": 5.4},
    2: {"hex": "#F3E7DB", "L": 92.3, "a": 2.1, "b": 7.3},
    3: {"hex": "#F7EAD0", "L": 93.1, "a": 0.2, "b": 14.2},
    4: {"hex": "#EADABA", "L": 87.6, "a": 0.5, "b": 17.8},
    5: {"hex": "#D7BD96", "L": 77.9, "a": 3.5, "b": 23.1},
    6: {"hex": "#A07E56", "L": 55.1, "a": 7.8, "b": 26.7},
    7: {"hex": "#825C43", "L": 42.5, "a": 12.3, "b": 20.5},
    8: {"hex": "#604134", "L": 30.7, "a": 11.7, "b": 13.3},
    9: {"hex": "#3A312A", "L": 21.1, "a": 2.7, "b": 6.0},
    10: {"hex": "#292420", "L": 14.6, "a": 1.5, "b": 3.5},
}


def _channels(lab: dict[str, Any] | None) -> tuple[float, float, float] | None:
    if not isinstance(lab, dict):
        return None
    try:
        l_val = lab.get("L")
        a_val = lab.get("a")
        if a_val is None:
            a_val = lab.get("a_star")
        b_val = lab.get("b")
        if b_val is None:
            b_val = lab.get("b_star")
        if l_val is None or a_val is None or b_val is None:
            return None
        return float(l_val), float(a_val), float(b_val)
    except (TypeError, ValueError):
        return None


def lab_delta_e(sample: tuple[float, float, float], ref: tuple[float, float, float]) -> float:
    return (
        (sample[0] - ref[0]) ** 2
        + (sample[1] - ref[1]) ** 2
        + (sample[2] - ref[2]) ** 2
    ) ** 0.5


def classify_mst_lab(lab: dict[str, Any] | None) -> int | None:
    """Nearest official MST Lab (CIE76). Returns 1–10 or None."""
    sample = _channels(lab)
    if sample is None:
        return None
    best_id = None
    best_d = None
    for mst_id, spec in MST_LAB.items():
        ref = (float(spec["L"]), float(spec["a"]), float(spec["b"]))
        dist = lab_delta_e(sample, ref)
        if best_d is None or dist < best_d:
            best_d = dist
            best_id = int(mst_id)
    return best_id


def _coerce_mst(raw: Any) -> int | None:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if 1 <= value <= 10 else None


def mst_from_face_result(result: dict[str, Any] | None) -> int | None:
    """Silent MST from face ROI complexion Lab already on the analyze result."""
    if not isinstance(result, dict):
        return None
    direct = _coerce_mst(result.get("mst"))
    if direct is not None:
        return direct
    health = result.get("organ_health") if isinstance(result.get("organ_health"), dict) else {}
    dm = health.get("day_modalities") if isinstance(health.get("day_modalities"), dict) else {}
    face_block = dm.get("face") if isinstance(dm.get("face"), dict) else {}
    from_dm = _coerce_mst(face_block.get("mst"))
    if from_dm is not None:
        return from_dm
    face_grid = result.get("face_grid") if isinstance(result.get("face_grid"), dict) else {}
    complexion = face_grid.get("complexion") if isinstance(face_grid.get("complexion"), dict) else {}
    lab = complexion.get("lab")
    if not isinstance(lab, dict) and isinstance(face_block.get("lab"), dict):
        lab = face_block.get("lab")
    if not isinstance(lab, dict) and isinstance(result.get("complexion"), dict):
        lab = result["complexion"].get("lab")
    if not isinstance(lab, dict) and isinstance(result.get("complexion_lab"), dict):
        lab = result.get("complexion_lab")
    return classify_mst_lab(lab if isinstance(lab, dict) else None)
