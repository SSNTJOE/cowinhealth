#!/usr/bin/env python3
"""HIRE-147: oily-shine display is condition-only (no score, threshold, or clue)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw

from app.stool_urine import (
    OILY_SHINE_CONDITION,
    analyze_stool_image,
    rewrite_oily_shine_finding,
    sanitize_oily_shine_findings,
    steatorrhea_score_v1,
)

FORBIDDEN = (
    "Steatorrhea Score",
    "帶油光教學",
    "油光線索",
    "表面高光比",
    "油光／淡脂線索",
    "門檻0.48",
    "門檻 0.48",
)


def _oily_pale(size: int = 160) -> Image.Image:
    img = Image.new("RGB", (size, size), (235, 210, 95))
    d = ImageDraw.Draw(img)
    d.ellipse([18, 22, 142, 128], fill=(240, 215, 100))
    d.ellipse([30, 35, 130, 115], fill=(245, 220, 110))
    for cx, cy, r in [
        (50, 48, 5),
        (72, 42, 6),
        (98, 50, 4),
        (60, 68, 4),
        (88, 70, 5),
        (110, 80, 4),
        (55, 90, 3),
        (95, 95, 4),
        (75, 58, 3),
    ]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 254, 250))
    px = img.load()
    for y in range(size):
        for x in range(size):
            if (x - 80) ** 2 + (y - 80) ** 2 > 58**2:
                base = 190 if y < 75 else 145
                ripple = ((x * 7 + y * 13) % 19) - 9
                v = max(0, min(255, base + ripple * 4))
                px[x, y] = (min(255, v + 8), min(255, v + 2), max(0, v - 30))
    for cx, cy in [(12, 28), (148, 22), (15, 95), (145, 100), (30, 15), (128, 18), (20, 50)]:
        d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(255, 255, 253))
    return img


def _assert_no_forbidden(lines: list[str], label: str) -> None:
    blob = "\n".join(lines)
    for token in FORBIDDEN:
        if token in blob:
            raise AssertionError(f"{label}: still contains {token!r}\n{blob}")
    if "油光" in blob and ("門檻" in blob or "Score" in blob):
        raise AssertionError(f"{label}: oily-shine score/threshold still visible\n{blob}")


def main() -> int:
    old_score = (
        "帶油光教學（Steatorrhea Score v1≈0.62，門檻0.48）："
        "胰臟、膽囊、小腸；脂肪消化不良／膽汁不足可能；教學示範，非診斷"
    )
    old_clue = (
        "油光線索（教學）：表面高光比≈4.2%；淡脂 Lab 匹配≈0.81；"
        "水面紋理≈0.33；浮水分裂≈0.21（教學示範，非診斷）"
    )
    rewritten = rewrite_oily_shine_finding(old_score)
    if rewritten != OILY_SHINE_CONDITION:
        raise AssertionError(f"score line rewrite failed: {rewritten!r}")
    if rewrite_oily_shine_finding(old_clue) is not None:
        raise AssertionError("clue line should be dropped")
    kept = "大便色觀察：淡黃色／帶油光 → 臟腑聯想 胰臟／膽囊／小腸"
    if rewrite_oily_shine_finding(kept) != kept:
        raise AssertionError("plain condition/class line must stay")

    cleaned = sanitize_oily_shine_findings([old_score, old_clue, kept, OILY_SHINE_CONDITION])
    _assert_no_forbidden(cleaned, "sanitize")
    if OILY_SHINE_CONDITION not in cleaned:
        raise AssertionError("condition line missing after sanitize")
    if kept not in cleaned:
        raise AssertionError("class observation line missing after sanitize")

    oily = analyze_stool_image(_oily_pale(), color_temperature_k=5500)
    klass = oily["stool"]["class"]
    steat = oily["stool"]["steatorrhea"]
    findings = list(oily.get("findings") or [])
    print("class", klass.get("id"), klass.get("label"))
    print("score kept internally", steat.get("score"), "threshold", steat.get("threshold"), "triggered", steat.get("triggered"))
    print("findings:")
    for line in findings:
        print(" -", line)
    if klass.get("id") != "pale_oily":
        raise AssertionError("scoring changed: oily pale sample no longer pale_oily")
    if not steat.get("triggered"):
        raise AssertionError("scoring changed: steatorrhea no longer triggered")
    if steat.get("threshold") != 0.48:
        raise AssertionError("scoring threshold mutated")
    _assert_no_forbidden(findings, "analyze_stool_image")
    if not any("帶油光" in line or "外觀帶油光" in line for line in findings):
        raise AssertionError("condition statement missing from findings")
    # Score math still available on the payload; only display wording changed.
    recomputed = steatorrhea_score_v1(_oily_pale(), 70.0, 2.0, 30.0)
    if "score" not in recomputed or "threshold" not in recomputed:
        raise AssertionError("internal score payload missing")

    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
