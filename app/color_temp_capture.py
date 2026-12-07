"""Offline color-temperature capture log for face / tongue / coating.

Records announced camera_kind + kelvin with raw judgment outputs (Lab/RGB when
present). Does NOT invent or apply micro-adjustment coefficients — fit_* stubs
only report readiness until enough same-session batches exist.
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


def fit_micro_adjustments(
    rows: list[dict[str, Any]] | None = None,
    csv_path: Path | None = None,
) -> dict[str, Any]:
    """Stub only — never invents coefficients before batches exist.

    Later: same-camera 3-kelvin agreement, then PC vs phone agreement.
    """
    summary = summarize_batches(rows, csv_path)
    ready_same_camera = bool(summary.get("pc_three_kelvins_ready") or summary.get("phone_three_kelvins_ready"))
    ready_cross_device = bool(summary.get("pc_vs_phone_ready"))
    return {
        "status": "waiting_for_batches" if not ready_same_camera else "ready_to_fit_later",
        "coefficients": None,
        "invented": False,
        "ready_same_camera_three_kelvins": ready_same_camera,
        "ready_pc_vs_phone": ready_cross_device,
        "summary": summary,
        "note": (
            "No micro-adjustment coefficients yet. Capture PC 6500/4200/2700 first, "
            "then phone; fit only after comparable batches land in the log."
        ),
    }
