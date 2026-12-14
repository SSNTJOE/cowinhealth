#!/usr/bin/env python3
"""Append / summarize face–tongue color-temp capture rows (no coefficient fitting yet)."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.color_temp_capture import (  # noqa: E402
    DEFAULT_LOG_CSV,
    DEFAULT_LOG_JSONL,
    append_rows,
    ensure_log_files,
    extract_rows_from_report,
    extract_rows_from_session_result,
    fit_micro_adjustments,
    kelvin_label,
    read_log_rows,
    summarize_batches,
)


def _batch_id(raw: str | None) -> str:
    if raw and raw.strip():
        return raw.strip()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"pc-calib-{stamp}-{uuid.uuid4().hex[:6]}"


def cmd_init(args: argparse.Namespace) -> int:
    csv_path, jsonl_path = ensure_log_files(args.csv, args.jsonl)
    print(f"ready csv={csv_path.resolve()}")
    print(f"ready jsonl={jsonl_path.resolve()}")
    return 0


def cmd_append_json(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.json).read_text(encoding="utf-8"))
    batch = _batch_id(args.batch_id)
    rows = extract_rows_from_session_result(
        payload,
        camera_kind=args.camera,
        kelvin_announced=args.kelvin,
        batch_id=batch,
        source_path=str(Path(args.json).resolve()),
        notes=args.notes or "",
    )
    if not rows and isinstance(payload, dict) and payload.get("shot_type"):
        rows = extract_rows_from_report(
            payload,
            camera_kind=args.camera,
            kelvin_announced=args.kelvin,
            batch_id=batch,
            source_path=str(Path(args.json).resolve()),
            notes=args.notes or "",
        )
    csv_path, jsonl_path, n = append_rows(rows, csv_path=args.csv, jsonl_path=args.jsonl)
    print(f"appended {n} rows batch={batch} kelvin={args.kelvin}({kelvin_label(args.kelvin)}) camera={args.camera}")
    print(f"csv={csv_path.resolve()}")
    print(f"jsonl={jsonl_path.resolve()}")
    for row in rows:
        print(
            f"  {row.get('modality')}: {row.get('judgment_label') or row.get('judgment_bias')} "
            f"L={row.get('L')} a*={row.get('a_star')} b*={row.get('b_star')} hex={row.get('rgb_hex')}"
        )
    return 0 if n else 1


def cmd_append_images(args: argparse.Namespace) -> int:
    from app.analysis import inspect_image

    batch = _batch_id(args.batch_id)
    pairs: list[tuple[str, Path]] = []
    if args.face:
        pairs.append(("face", Path(args.face)))
    if args.tongue:
        pairs.append(("tongue", Path(args.tongue)))
    if not pairs:
        print("need --face and/or --tongue image path", file=sys.stderr)
        return 2
    rows = []
    for shot, path in pairs:
        report = inspect_image(path.read_bytes(), shot, color_temperature_k="auto")
        rows.extend(
            extract_rows_from_report(
                report,
                camera_kind=args.camera,
                kelvin_announced=args.kelvin,
                batch_id=batch,
                source_path=str(path.resolve()),
                notes=args.notes or "",
            )
        )
        out_dir = Path(args.dump_dir) if args.dump_dir else ROOT / "docs" / "color-temp-captures"
        out_dir.mkdir(parents=True, exist_ok=True)
        dump = out_dir / f"{batch}_{shot}_{args.kelvin}.json"
        dump.write_text(json.dumps(report, ensure_ascii=False, default=str), encoding="utf-8")
        print(f"dumped {dump}")
    csv_path, jsonl_path, n = append_rows(rows, csv_path=args.csv, jsonl_path=args.jsonl)
    print(f"appended {n} rows batch={batch} kelvin={args.kelvin}({kelvin_label(args.kelvin)}) camera={args.camera}")
    print(f"csv={csv_path.resolve()}")
    print(f"jsonl={jsonl_path.resolve()}")
    for row in rows:
        print(
            f"  {row.get('modality')}: {row.get('judgment_label') or row.get('judgment_bias')} "
            f"L={row.get('L')} a*={row.get('a_star')} b*={row.get('b_star')} hex={row.get('rgb_hex')}"
        )
    return 0 if n else 1


def cmd_from_db(args: argparse.Namespace) -> int:
    """Pull latest face/tongue health_records (+ optional color_calib_samples) into the log."""
    from app.db import connect

    batch = _batch_id(args.batch_id)
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT record_id, user_id, record_date, face_color, lip_color,
                       tongue_body_color, tongue_coat_color,
                       complexion_label, complexion_hex, complexion_hsv_json,
                       face_grid_json, tongue_grid_json, organ_composite_json
                FROM health_records
                ORDER BY record_id DESC
                LIMIT %s
                """,
                (int(args.limit),),
            )
            records = list(cur.fetchall())
            samples_by_record: dict[int, list[dict]] = {}
            try:
                cur.execute(
                    """
                    SELECT sample_id, record_id, device_key, modality, captured_at,
                           cct_raw, cct_used, L, a_star, b_star, h, s, v,
                           class_label, delta_e, features_json
                    FROM color_calib_samples
                    WHERE modality IN ('face','tongue')
                    ORDER BY sample_id DESC
                    LIMIT 40
                    """
                )
                for sample in cur.fetchall() or []:
                    rid = sample.get("record_id")
                    if rid is None:
                        continue
                    samples_by_record.setdefault(int(rid), []).append(sample)
            except Exception as exc:  # noqa: BLE001
                print(f"color_calib_samples skip: {exc}")
    finally:
        conn.close()

    if not records:
        print("no health_records found", file=sys.stderr)
        return 1

    def _loads(raw):
        if not raw:
            return None
        if isinstance(raw, dict):
            return raw
        try:
            return json.loads(raw)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None

    def _device_of(row: dict) -> str:
        organ = _loads(row.get("organ_composite_json")) or {}
        lighting = organ.get("lighting") if isinstance(organ, dict) else {}
        key = ""
        if isinstance(organ, dict):
            key = str(organ.get("device_key") or (lighting or {}).get("device_key") or "")
        if not key:
            for sample in samples_by_record.get(int(row.get("record_id") or 0), []):
                if sample.get("device_key"):
                    key = str(sample.get("device_key"))
                    break
        return key

    def _looks_phone(device_key: str) -> bool:
        lower = (device_key or "").lower()
        return lower.startswith("android:") or "android" in lower or lower.startswith("okhttp")

    def _looks_pc(device_key: str) -> bool:
        lower = (device_key or "").lower()
        return any(tok in lower for tok in ("chrome:", "firefox:", "edge:", "safari:", ":windows", ":mac", ":linux"))

    # Prefer newest complete face/tongue row matching camera_kind device hint.
    chosen = None
    ranked: list[dict] = []
    for row in records:
        if not (
            row.get("face_color")
            or row.get("tongue_body_color")
            or row.get("face_grid_json")
            or row.get("tongue_grid_json")
        ):
            continue
        device = _device_of(row)
        score = 0
        if args.camera == "phone":
            if _looks_phone(device):
                score += 10
            if _looks_pc(device):
                score -= 5
        elif args.camera == "pc":
            if _looks_pc(device):
                score += 10
            if _looks_phone(device):
                score -= 5
        ranked.append({**row, "_device_hint": device, "_score": score})
    ranked.sort(key=lambda r: (int(r.get("_score") or 0), int(r.get("record_id") or 0)), reverse=True)
    if ranked:
        chosen = ranked[0]
        if args.camera == "phone" and int(chosen.get("_score") or 0) < 10:
            print(
                "warn: no android device_key row yet; refusing to tag chrome/PC as phone. "
                "Shoot on phone then re-run from-db.",
                file=sys.stderr,
            )
            return 2
    if chosen is None:
        chosen = records[0]

    face_grid = _loads(chosen.get("face_grid_json"))
    tongue_grid = _loads(chosen.get("tongue_grid_json"))
    organ = _loads(chosen.get("organ_composite_json")) or {}
    lighting = organ.get("lighting") if isinstance(organ, dict) else {}
    device_key = str(chosen.get("_device_hint") or "")
    if isinstance(organ, dict) and not device_key:
        device_key = str(organ.get("device_key") or (lighting or {}).get("device_key") or "")

    reports: list[dict] = []
    if face_grid:
        reports.append(
            {
                "shot_type": "face",
                "face_grid": face_grid,
                "region_colors": {"face_color": chosen.get("face_color")},
                "color_label": chosen.get("complexion_label") or chosen.get("face_color"),
                "dominant_color": chosen.get("complexion_hex"),
                "color_temperature_k": (lighting or {}).get("color_temperature_k"),
                "cct_raw": None,
                "brightness": (lighting or {}).get("brightness"),
                "brightness_raw": None,
            }
        )
    if tongue_grid:
        reports.append(
            {
                "shot_type": "tongue",
                "tongue_grid": tongue_grid,
                "region_colors": {
                    "tongue_body_color": chosen.get("tongue_body_color"),
                    "tongue_coat_color": chosen.get("tongue_coat_color"),
                },
                "color_label": None,
                "color_temperature_k": (lighting or {}).get("color_temperature_k"),
                "cct_raw": None,
                "brightness": (lighting or {}).get("brightness"),
                "brightness_raw": None,
            }
        )

    # Enrich Lab from color_calib_samples when grids lack it.
    for sample in samples_by_record.get(int(chosen["record_id"]), []):
        mod = (sample.get("modality") or "").lower()
        for report in reports:
            if report["shot_type"] != mod:
                continue
            if report.get("cct_raw") is None and sample.get("cct_raw") is not None:
                report["cct_raw"] = sample.get("cct_raw")
            if report.get("color_temperature_k") is None:
                report["color_temperature_k"] = sample.get("cct_used")
            if not device_key:
                device_key = str(sample.get("device_key") or "")
            if mod == "face":
                grid = report.setdefault("face_grid", {})
                complexion = grid.setdefault("complexion", {})
                if not complexion.get("lab") and sample.get("L") is not None:
                    complexion["lab"] = {
                        "L": sample.get("L"),
                        "a_star": sample.get("a_star"),
                        "b_star": sample.get("b_star"),
                    }
                if not complexion.get("hex") and chosen.get("complexion_hex"):
                    complexion["hex"] = chosen.get("complexion_hex")
                if not complexion.get("bias"):
                    complexion["bias"] = sample.get("class_label") or chosen.get("face_color")
            if mod == "tongue":
                grid = report.setdefault("tongue_grid", {})
                body = grid.setdefault("body", {})
                if not body.get("lab") and sample.get("L") is not None:
                    body["lab"] = {
                        "L": sample.get("L"),
                        "a_star": sample.get("a_star"),
                        "b_star": sample.get("b_star"),
                    }

    rows = []
    for report in reports:
        rows.extend(
            extract_rows_from_report(
                report,
                camera_kind=args.camera,
                kelvin_announced=args.kelvin,
                batch_id=batch,
                source_path=f"health_records:{chosen.get('record_id')}",
                device_key=device_key,
                notes=args.notes or f"from_db record_id={chosen.get('record_id')}",
            )
        )

    dump_dir = Path(args.dump_dir) if args.dump_dir else ROOT / "docs" / "color-temp-captures"
    dump_dir.mkdir(parents=True, exist_ok=True)
    dump = dump_dir / f"{batch}_record_{chosen.get('record_id')}_{args.kelvin}.json"
    dump.write_text(
        json.dumps(
            {
                "record": {
                    k: chosen.get(k)
                    for k in (
                        "record_id",
                        "user_id",
                        "record_date",
                        "face_color",
                        "tongue_body_color",
                        "tongue_coat_color",
                        "complexion_label",
                        "complexion_hex",
                    )
                },
                "reports": reports,
                "organ_lighting": lighting,
            },
            ensure_ascii=False,
            default=str,
        ),
        encoding="utf-8",
    )
    csv_path, jsonl_path, n = append_rows(rows, csv_path=args.csv, jsonl_path=args.jsonl)
    print(f"record_id={chosen.get('record_id')} date={chosen.get('record_date')}")
    print(f"appended {n} rows batch={batch} kelvin={args.kelvin}({kelvin_label(args.kelvin)}) camera={args.camera}")
    print(f"csv={csv_path.resolve()}")
    print(f"jsonl={jsonl_path.resolve()}")
    print(f"dump={dump.resolve()}")
    for row in rows:
        print(
            f"  {row.get('modality')}: {row.get('judgment_label') or row.get('judgment_bias')} "
            f"L={row.get('L')} a*={row.get('a_star')} b*={row.get('b_star')} hex={row.get('rgb_hex')} "
            f"coat_ratio={row.get('coating_ratio')}"
        )
    return 0 if n else 1


def cmd_summary(args: argparse.Namespace) -> int:
    summary = summarize_batches(csv_path=args.csv)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    fit = fit_micro_adjustments(csv_path=args.csv)
    print(json.dumps({k: fit[k] for k in ("status", "coefficients", "invented", "note")}, ensure_ascii=False, indent=2))
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    rows = read_log_rows(args.csv)
    for row in rows[-int(args.limit) :]:
        print(
            f"{row.get('captured_at')} {row.get('camera_kind')} {row.get('kelvin_announced')}K "
            f"{row.get('modality')}: {row.get('judgment_label')} L={row.get('L')} a*={row.get('a_star')} "
            f"b*={row.get('b_star')} hex={row.get('rgb_hex')}"
        )
    print(f"total={len(rows)} csv={Path(args.csv or DEFAULT_LOG_CSV).resolve()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", default=str(DEFAULT_LOG_CSV))
    p.add_argument("--jsonl", default=str(DEFAULT_LOG_JSONL))
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="Create empty comparison CSV/JSONL")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("append-json", help="Append from saved analyze/inspect JSON")
    s.add_argument("--camera", choices=("pc", "phone"), required=True)
    s.add_argument("--kelvin", type=int, required=True)
    s.add_argument("--json", required=True)
    s.add_argument("--batch-id")
    s.add_argument("--notes", default="")
    s.set_defaults(func=cmd_append_json)

    s = sub.add_parser("append-images", help="Run inspect_image on face/tongue files and append")
    s.add_argument("--camera", choices=("pc", "phone"), required=True)
    s.add_argument("--kelvin", type=int, required=True)
    s.add_argument("--face")
    s.add_argument("--tongue")
    s.add_argument("--batch-id")
    s.add_argument("--notes", default="")
    s.add_argument("--dump-dir")
    s.set_defaults(func=cmd_append_images)

    s = sub.add_parser("from-db", help="Pull latest health_records face/tongue into comparison log")
    s.add_argument("--camera", choices=("pc", "phone"), required=True)
    s.add_argument("--kelvin", type=int, required=True)
    s.add_argument("--batch-id")
    s.add_argument("--notes", default="")
    s.add_argument("--limit", default=8)
    s.add_argument("--dump-dir")
    s.set_defaults(func=cmd_from_db)

    s = sub.add_parser("summary", help="Show batch readiness (no coeffs invented)")
    s.set_defaults(func=cmd_summary)

    s = sub.add_parser("list", help="Print recent log rows")
    s.add_argument("--limit", default=20)
    s.set_defaults(func=cmd_list)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
