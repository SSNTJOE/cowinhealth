"""Offline color-temperature capture log for face / tongue / coating.

Records announced camera_kind + kelvin with raw judgment outputs (Lab/RGB when
present). Once PC+phone 3-kelvin batches exist, fit_micro_adjustments() writes
docs/color-temp-micro-adjust.json (fitted Lab offsets, not invented a priori).
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Announced lamp CCT labels (user-facing); analysis still uses auto CCT estimate.
KELVIN_LABELS = {
    6500: "冷白",
    4200: "日光",
    2700: "暖白",
}
CAMERA_KINDS = ("pc", "phone")
MODALITIES = ("face", "tongue", "coating")

DEFAULT_LOG_CSV = Path("docs") / "color-temp-calib-log.csv"
DEFAULT_LOG_JSONL = Path("docs") / "color-temp-calib-log.jsonl"

LOG_COLUMNS: tuple[str, ...] = (
    "captured_at",
    "batch_id",
    "camera_kind",
    "kelvin_announced",
    "kelvin_label",
    "modality",
    "judgment_label",
    "judgment_bias",
    "judgment_meaning",
    "L",
    "a_star",
    "b_star",
    "rgb_hex",
    "r",
    "g",
    "b",
    "cct_estimated",
    "cct_raw",
    "brightness",
    "brightness_raw",
    "coating_ratio",
    "delta_e",
    "device_key",
    "source_path",
    "notes",
)


def kelvin_label(kelvin: int | float | str) -> str:
    try:
        k = int(round(float(kelvin)))
    except (TypeError, ValueError):
        return ""
    return KELVIN_LABELS.get(k, "")


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _hex_to_rgb(hex_color: str | None) -> tuple[int | None, int | None, int | None]:
    text = (hex_color or "").strip().lstrip("#")
    if len(text) != 6:
        return None, None, None
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        return None, None, None


def empty_row(**overrides: Any) -> dict[str, Any]:
    row = {key: "" for key in LOG_COLUMNS}
    row.update(overrides)
    return row


def ensure_log_files(csv_path: Path | None = None, jsonl_path: Path | None = None) -> tuple[Path, Path]:
    csv_path = Path(csv_path or DEFAULT_LOG_CSV)
    jsonl_path = Path(jsonl_path or DEFAULT_LOG_JSONL)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        with csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=LOG_COLUMNS)
            writer.writeheader()
    if not jsonl_path.exists():
        jsonl_path.write_text("", encoding="utf-8")
    return csv_path, jsonl_path


def append_rows(
    rows: list[dict[str, Any]],
    *,
    csv_path: Path | None = None,
    jsonl_path: Path | None = None,
) -> tuple[Path, Path, int]:
    csv_path, jsonl_path = ensure_log_files(csv_path, jsonl_path)
    if not rows:
        return csv_path, jsonl_path, 0
    normalized: list[dict[str, Any]] = []
    for raw in rows:
        row = empty_row()
        for key in LOG_COLUMNS:
            if key in raw and raw[key] is not None:
                row[key] = raw[key]
        normalized.append(row)
    with csv_path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=LOG_COLUMNS, extrasaction="ignore")
        for row in normalized:
            writer.writerow({k: "" if row.get(k) is None else row.get(k) for k in LOG_COLUMNS})
    with jsonl_path.open("a", encoding="utf-8") as fh:
        for row in normalized:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return csv_path, jsonl_path, len(normalized)


def extract_rows_from_report(
    report: dict[str, Any],
    *,
    camera_kind: str,
    kelvin_announced: int,
    batch_id: str,
    source_path: str = "",
    device_key: str = "",
    notes: str = "",
    captured_at: str | None = None,
) -> list[dict[str, Any]]:
    """Pull comparable face / tongue-body / coating rows from one inspect_image report."""
    kind = (camera_kind or "").strip().lower()
    if kind not in CAMERA_KINDS:
        raise ValueError(f"camera_kind must be pc|phone, got {camera_kind!r}")
    kelvin = int(round(float(kelvin_announced)))
    stamp = captured_at or datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    shot = (report.get("shot_type") or "").strip().lower()
    base = {
        "captured_at": stamp,
        "batch_id": batch_id,
        "camera_kind": kind,
        "kelvin_announced": kelvin,
        "kelvin_label": kelvin_label(kelvin),
        "cct_estimated": report.get("color_temperature_k"),
        "cct_raw": report.get("cct_raw"),
        "brightness": report.get("brightness"),
        "brightness_raw": report.get("brightness_raw"),
        "device_key": device_key or (report.get("lighting_calib") or {}).get("device_key") or "",
        "source_path": source_path,
        "notes": notes,
    }
    rows: list[dict[str, Any]] = []

    if shot == "face":
        complexion = ((report.get("face_grid") or {}).get("complexion") or {})
        lab = complexion.get("lab") or {}
        hex_color = complexion.get("hex") or report.get("dominant_color")
        r, g, b = _hex_to_rgb(hex_color if isinstance(hex_color, str) else None)
        health = ((report.get("face_grid") or {}).get("color_health") or {})
        blocks = health.get("blocks") or []
        delta_e = None
        if blocks:
            delta_e = _num(blocks[0].get("delta_e"))
        region = report.get("region_colors") or {}
        rows.append(
            empty_row(
                **base,
                modality="face",
                judgment_label=region.get("face_color")
                or complexion.get("interpretation")
                or report.get("color_label")
                or "",
                judgment_bias=complexion.get("bias") or "",
                judgment_meaning=complexion.get("meaning") or complexion.get("interpretation") or "",
                L=lab.get("L"),
                a_star=lab.get("a_star") if "a_star" in lab else lab.get("a"),
                b_star=lab.get("b_star") if "b_star" in lab else lab.get("b"),
                rgb_hex=hex_color or "",
                r=r,
                g=g,
                b=b,
                delta_e=delta_e,
            )
        )
        return rows

    if shot == "tongue":
        grid = report.get("tongue_grid") or {}
        body = grid.get("body") or {}
        coating = grid.get("coating") or {}
        region = report.get("region_colors") or {}

        body_lab = body.get("lab") or {}
        body_hex = body.get("hex") or report.get("dominant_color")
        br, bg, bb = _hex_to_rgb(body_hex if isinstance(body_hex, str) else None)
        rows.append(
            empty_row(
                **base,
                modality="tongue",
                judgment_label=region.get("tongue_body_color")
                or (f"{body.get('bias')}／{body.get('meaning')}" if body.get("bias") else "")
                or "",
                judgment_bias=body.get("bias") or "",
                judgment_meaning=body.get("meaning") or "",
                L=body_lab.get("L"),
                a_star=body_lab.get("a_star") if "a_star" in body_lab else body_lab.get("a"),
                b_star=body_lab.get("b_star") if "b_star" in body_lab else body_lab.get("b"),
                rgb_hex=body_hex or "",
                r=br,
                g=bg,
                b=bb,
                delta_e=_num(body.get("delta_e") or body.get("body_delta_e")),
            )
        )

        coat_lab = coating.get("lab") or {}
        coat_hex = coating.get("hex")
        cr, cg, cb = _hex_to_rgb(coat_hex if isinstance(coat_hex, str) else None)
        coat_ratio = coating.get("coating_ratio")
        if coat_ratio is None:
            coat_ratio = (grid.get("surface") or {}).get("coating_ratio")
        rows.append(
            empty_row(
                **base,
                modality="coating",
                judgment_label=region.get("tongue_coat_color")
                or (f"{coating.get('bias')}／{coating.get('meaning')}" if coating.get("bias") else "")
                or coating.get("interpretation")
                or "",
                judgment_bias=coating.get("bias") or "",
                judgment_meaning=coating.get("meaning") or coating.get("interpretation") or "",
                L=coat_lab.get("L"),
                a_star=coat_lab.get("a_star") if "a_star" in coat_lab else coat_lab.get("a"),
                b_star=coat_lab.get("b_star") if "b_star" in coat_lab else coat_lab.get("b"),
                rgb_hex=coat_hex or "",
                r=cr,
                g=cg,
                b=cb,
                coating_ratio=coat_ratio,
                delta_e=_num(coating.get("delta_e")),
            )
        )
        return rows

    raise ValueError(f"unsupported shot_type for capture log: {shot!r}")


def extract_rows_from_session_result(
    result: dict[str, Any],
    *,
    camera_kind: str,
    kelvin_announced: int,
    batch_id: str,
    source_path: str = "",
    notes: str = "",
) -> list[dict[str, Any]]:
    """Accept /api/analyze JSON or a list of calib_reports / color reports."""
    reports = result.get("calib_reports")
    if not isinstance(reports, list) or not reports:
        # Single inspect_image payload
        if result.get("shot_type"):
            reports = [result]
        else:
            reports = []
            for key in ("face_report", "tongue_report"):
                block = result.get(key)
                if isinstance(block, dict) and block.get("shot_type"):
                    reports.append(block)
    rows: list[dict[str, Any]] = []
    device_key = str(result.get("device_key") or "")
    for report in reports:
        if not isinstance(report, dict):
            continue
        shot = (report.get("shot_type") or "").strip().lower()
        if shot not in {"face", "tongue"}:
            continue
        rows.extend(
            extract_rows_from_report(
                report,
                camera_kind=camera_kind,
                kelvin_announced=kelvin_announced,
                batch_id=batch_id,
                source_path=source_path,
                device_key=device_key,
                notes=notes,
            )
        )
    return rows


def read_log_rows(csv_path: Path | None = None) -> list[dict[str, str]]:
    csv_path = Path(csv_path or DEFAULT_LOG_CSV)
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def summarize_batches(rows: list[dict[str, Any]] | None = None, csv_path: Path | None = None) -> dict[str, Any]:
    rows = list(rows if rows is not None else read_log_rows(csv_path))
    by_cam: dict[str, set[int]] = {}
    by_batch: dict[str, set[int]] = {}
    modalities: set[str] = set()
    for row in rows:
        cam = str(row.get("camera_kind") or "")
        try:
            kelvin = int(round(float(row.get("kelvin_announced"))))
        except (TypeError, ValueError):
            continue
        by_cam.setdefault(cam, set()).add(kelvin)
        batch = str(row.get("batch_id") or "")
        by_batch.setdefault(batch, set()).add(kelvin)
        modalities.add(str(row.get("modality") or ""))
    pc_ready = {6500, 4200, 2700}.issubset(by_cam.get("pc") or set())
    phone_ready = {6500, 4200, 2700}.issubset(by_cam.get("phone") or set())
    return {
        "row_count": len(rows),
        "cameras": {k: sorted(v) for k, v in by_cam.items()},
        "batches": {k: sorted(v) for k, v in by_batch.items()},
        "modalities": sorted(m for m in modalities if m),
        "pc_three_kelvins_ready": pc_ready,
        "phone_three_kelvins_ready": phone_ready,
        "pc_vs_phone_ready": pc_ready and phone_ready,
    }


DEFAULT_COEFF_PATH = Path("docs") / "color-temp-micro-adjust.json"
MAX_LAB_OFFSET = {"L": 25.0, "a_star": 12.0, "b_star": 12.0}

# Locked Phase 1+2 camera-gamut face normal (not the old PC-4200 cold anchor).
# Micro-adjust face offsets pull every PC/phone×kelvin shoot toward this Lab.
FACE_NORMAL_LAB_TARGET: tuple[float, float, float] = (70.0, 7.5, -8.0)


def _float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clamp_offset(offset: dict[str, float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for key, cap in MAX_LAB_OFFSET.items():
        raw = float(offset.get(key) or 0.0)
        out[key] = max(-cap, min(cap, raw))
    return out


def _lab_tuple(row: dict[str, Any]) -> tuple[float, float, float] | None:
    L = _float_or_none(row.get("L"))
    a = _float_or_none(row.get("a_star"))
    b = _float_or_none(row.get("b_star"))
    if L is None or a is None or b is None:
        return None
    return L, a, b


def _mean_lab(points: list[tuple[float, float, float]]) -> dict[str, float] | None:
    if not points:
        return None
    n = float(len(points))
    return {
        "L": sum(p[0] for p in points) / n,
        "a_star": sum(p[1] for p in points) / n,
        "b_star": sum(p[2] for p in points) / n,
    }


def _drop_lab_outliers(
    points: list[tuple[float, float, float]],
) -> list[tuple[float, float, float]]:
    """Drop gross L outliers (e.g. same-day tongue carry mixed into a phone face-only shot)."""
    if len(points) < 3:
        return points
    ls = sorted(p[0] for p in points)
    mid = ls[len(ls) // 2]
    kept = [p for p in points if abs(p[0] - mid) <= 15.0]
    return kept or points


def nearest_kelvin_bin(cct: float | int | None) -> int:
    if cct is None:
        return 4200
    value = float(cct)
    return min((2700, 4200, 6500), key=lambda k: abs(k - value))


def fit_micro_adjustments(
    rows: list[dict[str, Any]] | None = None,
    csv_path: Path | None = None,
    coeff_path: Path | None = None,
    write: bool = True,
) -> dict[str, Any]:
    """Fit Lab micro-offsets from capture log once PC+phone 3-kelvin batches exist.

    1) Within each camera: pull each kelvin toward that camera's 4200K (or mean) Lab.
    2) Face modality: pull each camera's 4200 (or mean) face Lab toward locked
       FACE_NORMAL_LAB_TARGET (70, 7.5, −8) — not the old PC-4200 cold anchor.
    3) Tongue/coating: pull phone modality means toward PC means (unchanged).
    Chocolate / food-stain: tongue excluded only on explicit food-stain flags;
    "ignore chocolate" / "tongue included" keeps tongue in the fit (HIRE-56 policy).
    Coefficients are fitted from logged samples — not invented a priori.
    """
    rows = list(rows if rows is not None else read_log_rows(csv_path))
    summary = summarize_batches(rows, csv_path)
    ready_same_camera = bool(summary.get("pc_three_kelvins_ready") or summary.get("phone_three_kelvins_ready"))
    ready_cross_device = bool(summary.get("pc_vs_phone_ready"))
    if not ready_cross_device:
        return {
            "status": "waiting_for_batches" if not ready_same_camera else "ready_to_fit_later",
            "coefficients": None,
            "invented": False,
            "ready_same_camera_three_kelvins": ready_same_camera,
            "ready_pc_vs_phone": ready_cross_device,
            "summary": summary,
            "note": (
                "Waiting for PC+phone 6500/4200/2700 rows before fitting micro-adjustments."
            ),
        }

    # index: camera -> modality -> kelvin -> lab
    indexed: dict[str, dict[str, dict[int, tuple[float, float, float]]]] = {}
    device_by_camera: dict[str, str] = {}
    excluded_confounders: list[dict[str, Any]] = []
    for row in rows:
        cam = str(row.get("camera_kind") or "")
        mod = str(row.get("modality") or "")
        if cam not in CAMERA_KINDS or mod not in MODALITIES:
            continue
        notes_l = f"{row.get('notes') or ''} {row.get('judgment_bias') or ''}".lower()
        # Explicit food-stain exclude only — do not match negation like "no chocolate confounder".
        food_stain_exclude = (
            "food-stained" in notes_l
            or "food_stain" in notes_l
            or "food-stained-suspect" in notes_l
        ) and ("ignore chocolate" not in notes_l and "no chocolate" not in notes_l and "tongue included" not in notes_l)
        if mod == "tongue" and food_stain_exclude:
            excluded_confounders.append(
                {
                    "camera_kind": cam,
                    "kelvin": row.get("kelvin_announced"),
                    "modality": mod,
                    "reason": "food_stain_confounder",
                    "L": row.get("L"),
                    "a_star": row.get("a_star"),
                    "b_star": row.get("b_star"),
                }
            )
            continue
        try:
            kelvin = int(round(float(row.get("kelvin_announced"))))
        except (TypeError, ValueError):
            continue
        lab = _lab_tuple(row)
        if lab is None:
            continue
        indexed.setdefault(cam, {}).setdefault(mod, {})[kelvin] = lab
        if row.get("device_key") and cam not in device_by_camera:
            device_by_camera[cam] = str(row.get("device_key"))

    face_target = {
        "L": FACE_NORMAL_LAB_TARGET[0],
        "a_star": FACE_NORMAL_LAB_TARGET[1],
        "b_star": FACE_NORMAL_LAB_TARGET[2],
    }

    devices: dict[str, Any] = {}
    camera_face_ref: dict[str, dict[str, float]] = {}
    for cam, by_mod in indexed.items():
        device_key = device_by_camera.get(cam) or cam
        kelvin_lab_offset: dict[str, dict[str, dict[str, float]]] = {}
        for mod, by_k in by_mod.items():
            ref = by_k.get(4200) or _mean_lab(list(by_k.values()))
            if ref is None:
                continue
            if isinstance(ref, tuple):
                ref_lab = {"L": ref[0], "a_star": ref[1], "b_star": ref[2]}
            else:
                ref_lab = ref
            if mod == "face":
                camera_face_ref[cam] = dict(ref_lab)
            for kelvin, lab in by_k.items():
                offset = _clamp_offset(
                    {
                        "L": ref_lab["L"] - lab[0],
                        "a_star": ref_lab["a_star"] - lab[1],
                        "b_star": ref_lab["b_star"] - lab[2],
                    }
                )
                kelvin_lab_offset.setdefault(str(kelvin), {})[mod] = offset
        # Face → locked FACE_NORMAL; tongue/coating modality offsets filled below for phone.
        modality_lab_offset: dict[str, dict[str, float]] = {}
        face_ref = camera_face_ref.get(cam)
        if face_ref:
            modality_lab_offset["face"] = _clamp_offset(
                {
                    "L": face_target["L"] - face_ref["L"],
                    "a_star": face_target["a_star"] - face_ref["a_star"],
                    "b_star": face_target["b_star"] - face_ref["b_star"],
                }
            )
        entry: dict[str, Any] = {
            "camera_kind": cam,
            "kelvin_lab_offset": kelvin_lab_offset,
            "modality_lab_offset": modality_lab_offset,
        }
        devices[device_key] = entry
        # Also alias by camera_kind for lookup fallback.
        devices.setdefault(cam, entry)

    # Tongue/coating cross-camera: phone → PC mean Lab (face already absolute → FACE_NORMAL).
    phone_to_pc: dict[str, dict[str, float]] = {}
    for mod in MODALITIES:
        pc_points = list(((indexed.get("pc") or {}).get(mod) or {}).values())
        phone_points = list(((indexed.get("phone") or {}).get(mod) or {}).values())
        phone_points = _drop_lab_outliers(phone_points)
        pc_mean = _mean_lab(pc_points)
        phone_mean = _mean_lab(phone_points)
        if not pc_mean or not phone_mean:
            continue
        if mod == "face":
            # Report phone→PC face delta for diagnostics; runtime uses FACE_NORMAL pull.
            phone_to_pc[mod] = _clamp_offset(
                {
                    "L": pc_mean["L"] - phone_mean["L"],
                    "a_star": pc_mean["a_star"] - phone_mean["a_star"],
                    "b_star": pc_mean["b_star"] - phone_mean["b_star"],
                }
            )
            continue
        phone_to_pc[mod] = _clamp_offset(
            {
                "L": pc_mean["L"] - phone_mean["L"],
                "a_star": pc_mean["a_star"] - phone_mean["a_star"],
                "b_star": pc_mean["b_star"] - phone_mean["b_star"],
            }
        )
    for key, entry in list(devices.items()):
        if entry.get("camera_kind") == "phone" or key == "phone" or str(key).startswith("android:"):
            mod_off = dict(entry.get("modality_lab_offset") or {})
            for mod in ("tongue", "coating"):
                if mod in phone_to_pc:
                    mod_off[mod] = phone_to_pc[mod]
            entry["modality_lab_offset"] = mod_off

    payload = {
        "version": 2,
        "fitted_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "reference": {
            "kind": "face_normal_lab",
            "L": face_target["L"],
            "a_star": face_target["a_star"],
            "b_star": face_target["b_star"],
            "note": "Phase 3 F: face micro-adjust targets locked FACE_NORMAL_LAB, not PC-4200 cold anchor",
        },
        "devices": devices,
        "phone_to_pc_modality_offset": phone_to_pc,
        "face_to_normal_by_camera": {
            cam: _clamp_offset(
                {
                    "L": face_target["L"] - ref["L"],
                    "a_star": face_target["a_star"] - ref["a_star"],
                    "b_star": face_target["b_star"] - ref["b_star"],
                }
            )
            for cam, ref in camera_face_ref.items()
        },
        "summary": summary,
        "invented": False,
        "excluded_confounders": excluded_confounders,
        "chocolate_confounder": False,
        "note": (
            "Fitted toward FACE_NORMAL_LAB (70, 7.5, −8): within-camera kelvin centering "
            "toward each camera's 4200 Lab, plus face modality pull to locked face normal; "
            "tongue/coating keep phone→PC modality offsets. "
            "Chocolate confounder ignored — tongue included unless explicit food-stain flag."
            + (
                " Skipped explicit food-stained tongue rows."
                if excluded_confounders
                else ""
            )
        ),
    }
    path = Path(coeff_path or DEFAULT_COEFF_PATH)
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        payload["coeff_path"] = str(path.resolve())
    return {
        "status": "fitted",
        "coefficients": payload,
        "invented": False,
        "ready_same_camera_three_kelvins": True,
        "ready_pc_vs_phone": True,
        "summary": summary,
        "coeff_path": str(path.resolve()) if write else None,
        "note": payload["note"],
    }


def load_micro_adjust(coeff_path: Path | None = None) -> dict[str, Any]:
    path = Path(coeff_path or DEFAULT_COEFF_PATH)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def resolve_lab_offset(
    *,
    device_key: str | None,
    camera_kind: str | None,
    modality: str,
    cct_k: float | int | None = None,
    coeff_path: Path | None = None,
) -> dict[str, float]:
    """Combine phone→PC modality offset + within-camera kelvin centering."""
    data = load_micro_adjust(coeff_path)
    devices = data.get("devices") if isinstance(data.get("devices"), dict) else {}
    entry = None
    for key in (device_key or "", camera_kind or ""):
        if key and key in devices and isinstance(devices[key], dict):
            entry = devices[key]
            break
    if entry is None and camera_kind == "phone":
        # Any android device entry.
        for key, value in devices.items():
            if str(key).startswith("android:") and isinstance(value, dict):
                entry = value
                break
    if not isinstance(entry, dict):
        # Fallback global phone→PC table.
        phone_to_pc = data.get("phone_to_pc_modality_offset") or {}
        raw = phone_to_pc.get(modality) if isinstance(phone_to_pc, dict) else None
        return _clamp_offset(raw or {})

    total = {"L": 0.0, "a_star": 0.0, "b_star": 0.0}
    mod_off = (entry.get("modality_lab_offset") or {}).get(modality) or {}
    for key in total:
        total[key] += float(mod_off.get(key) or 0.0)
    kelvin = nearest_kelvin_bin(cct_k)
    kelvin_off = ((entry.get("kelvin_lab_offset") or {}).get(str(kelvin)) or {}).get(modality) or {}
    for key in total:
        total[key] += float(kelvin_off.get(key) or 0.0)
    return _clamp_offset(total)


def apply_lab_offset_to_stats(
    stats: dict[str, Any] | None,
    offset: dict[str, float] | None,
) -> dict[str, Any]:
    """Return a shallow-copied stats dict with L/a*/b* nudged by fitted offsets."""
    if not isinstance(stats, dict) or not offset:
        return stats or {}
    if not any(float(offset.get(k) or 0.0) for k in ("L", "a_star", "b_star")):
        return stats
    out = dict(stats)
    if "L" in out and out["L"] is not None:
        out["L"] = float(out["L"]) + float(offset.get("L") or 0.0)
    if "a_star" in out and out["a_star"] is not None:
        out["a_star"] = float(out["a_star"]) + float(offset.get("a_star") or 0.0)
    if "b_star" in out and out["b_star"] is not None:
        out["b_star"] = float(out["b_star"]) + float(offset.get("b_star") or 0.0)
    # Compact-lab aliases used in some blobs.
    if "a" in out and out["a"] is not None and "a_star" in offset:
        out["a"] = float(out["a"]) + float(offset.get("a_star") or 0.0)
    if "b" in out and out["b"] is not None and "b_star" in offset:
        out["b"] = float(out["b"]) + float(offset.get("b_star") or 0.0)
    out["_micro_lab_offset"] = {
        "L": float(offset.get("L") or 0.0),
        "a_star": float(offset.get("a_star") or 0.0),
        "b_star": float(offset.get("b_star") or 0.0),
    }
    return out


DEFAULT_VERIFY_CSV = Path("docs") / "color-temp-verify-log.csv"
DEFAULT_VERIFY_JSONL = Path("docs") / "color-temp-verify-log.jsonl"
# Soft gate only — report "consider refit" above this; never auto-write coeffs.
VERIFY_REFIT_HINT_DE = 8.0


def _delta_lab(
    measured: tuple[float, float, float],
    reference: tuple[float, float, float],
) -> dict[str, float]:
    dL = measured[0] - reference[0]
    da = measured[1] - reference[1]
    db = measured[2] - reference[2]
    return {
        "dL": round(dL, 2),
        "da_star": round(da, 2),
        "db_star": round(db, 2),
        "delta_e": round((dL * dL + da * da + db * db) ** 0.5, 2),
    }


def baseline_lab_for(
    camera_kind: str,
    kelvin: int,
    modality: str,
    *,
    csv_path: Path | None = None,
) -> dict[str, Any] | None:
    """First non-verify calib row for camera+kelvin+modality (fit baseline)."""
    for row in read_log_rows(csv_path):
        batch = str(row.get("batch_id") or "")
        if batch.startswith("verify-"):
            continue
        if row.get("camera_kind") != camera_kind:
            continue
        if str(row.get("kelvin_announced")) != str(kelvin):
            continue
        if row.get("modality") != modality:
            continue
        lab = _lab_tuple(row)
        if lab is None:
            continue
        return {
            "row": row,
            "lab": {"L": lab[0], "a_star": lab[1], "b_star": lab[2]},
            "batch_id": batch,
            "judgment_label": row.get("judgment_label"),
            "rgb_hex": row.get("rgb_hex"),
            "notes": row.get("notes"),
        }
    return None


def reference_lab_for_modality(
    modality: str,
    *,
    csv_path: Path | None = None,
) -> tuple[float, float, float] | None:
    """Reference Lab for verify ΔE (face → FACE_NORMAL; tongue/coating → PC 4200)."""
    if modality == "face":
        return FACE_NORMAL_LAB_TARGET
    base = baseline_lab_for("pc", 4200, modality, csv_path=csv_path)
    if not base:
        # Fall back to verify PC-4200 row when calib baseline is absent.
        for row in read_log_rows(Path("docs") / "color-temp-verify-log.csv"):
            if (
                row.get("camera_kind") == "pc"
                and str(row.get("kelvin_announced")) == "4200"
                and row.get("modality") == modality
            ):
                lab = _lab_tuple(row)
                if lab is not None:
                    return lab
        return None
    lab = base["lab"]
    return float(lab["L"]), float(lab["a_star"]), float(lab["b_star"])


def compare_verify_rows(
    rows: list[dict[str, Any]],
    *,
    camera_kind: str,
    kelvin: int,
    device_key: str | None = None,
    coeff_path: Path | None = None,
    calib_csv: Path | None = None,
    refit_hint_de: float = VERIFY_REFIT_HINT_DE,
) -> dict[str, Any]:
    """Compare a verify round to baseline + micro-adjust expectations.

    Does not write new coefficients. Sets `refit_suggested` when adjusted ΔE vs
    face FACE_NORMAL (or tongue/coating PC-4200) exceeds `refit_hint_de` on
    non-confounded modalities.
    """
    comparisons: list[dict[str, Any]] = []
    hint_mods: list[str] = []
    for row in rows:
        mod = str(row.get("modality") or "")
        if mod not in MODALITIES:
            continue
        lab = _lab_tuple(row)
        if lab is None:
            comparisons.append({"modality": mod, "status": "missing_lab"})
            continue
        notes_l = f"{row.get('notes') or ''} {row.get('judgment_bias') or ''}".lower()
        # User correction: verify rounds ignore chocolate; only explicit food-stain flags count.
        confounded = mod == "tongue" and (
            ("food-stained" in notes_l or "food_stain" in notes_l)
            and "ignore chocolate" not in notes_l
            and "no chocolate" not in notes_l
            and "tongue included" not in notes_l
        )
        baseline = baseline_lab_for(camera_kind, kelvin, mod, csv_path=calib_csv)

        offset = resolve_lab_offset(
            device_key=device_key or str(row.get("device_key") or "") or None,
            camera_kind=camera_kind,
            modality=mod,
            cct_k=kelvin,
            coeff_path=coeff_path,
        )
        adjusted = (
            lab[0] + float(offset.get("L") or 0.0),
            lab[1] + float(offset.get("a_star") or 0.0),
            lab[2] + float(offset.get("b_star") or 0.0),
        )
        ref = reference_lab_for_modality(mod, csv_path=calib_csv)
        vs_baseline = None
        if baseline and baseline.get("lab"):
            b = baseline["lab"]
            vs_baseline = _delta_lab(lab, (b["L"], b["a_star"], b["b_star"]))
        vs_ref_raw = _delta_lab(lab, ref) if ref else None
        vs_ref_adj = _delta_lab(adjusted, ref) if ref else None
        suggest = bool(
            vs_ref_adj
            and not confounded
            and float(vs_ref_adj["delta_e"]) >= float(refit_hint_de)
        )
        if suggest:
            hint_mods.append(mod)
        ref_label = "face_normal_lab" if mod == "face" else "pc_4200"
        comparisons.append(
            {
                "modality": mod,
                "judgment_label": row.get("judgment_label"),
                "rgb_hex": row.get("rgb_hex"),
                "raw_lab": {"L": lab[0], "a_star": lab[1], "b_star": lab[2]},
                "offset_applied": offset,
                "adjusted_lab": {
                    "L": round(adjusted[0], 2),
                    "a_star": round(adjusted[1], 2),
                    "b_star": round(adjusted[2], 2),
                },
                "baseline": {
                    "batch_id": (baseline or {}).get("batch_id"),
                    "judgment_label": (baseline or {}).get("judgment_label"),
                    "lab": (baseline or {}).get("lab"),
                },
                "reference": (
                    {"kind": ref_label, "L": ref[0], "a_star": ref[1], "b_star": ref[2]}
                    if ref
                    else None
                ),
                # Backward-compatible alias used by older verify summaries.
                "reference_pc_4200": (
                    {"L": ref[0], "a_star": ref[1], "b_star": ref[2]} if ref else None
                ),
                "vs_baseline_raw": vs_baseline,
                "vs_reference_raw": vs_ref_raw,
                "vs_reference_adjusted": vs_ref_adj,
                "confounded": confounded,
                "refit_hint": suggest,
            }
        )

    return {
        "camera_kind": camera_kind,
        "kelvin": kelvin,
        "device_key": device_key,
        "comparisons": comparisons,
        "refit_suggested": bool(hint_mods),
        "refit_hint_modalities": hint_mods,
        "refit_hint_delta_e": refit_hint_de,
        "note": (
            "No new coefficients written. "
            + (
                f"Adjusted ΔE≥{refit_hint_de} on {', '.join(hint_mods)} — consider refit only if repeated."
                if hint_mods
                else "Within soft gate vs FACE_NORMAL (face) / PC-4200 (tongue·coating) after micro-adjust."
            )
        ),
    }
