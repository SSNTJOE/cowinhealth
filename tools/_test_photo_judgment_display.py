#!/usr/bin/env python3
"""Photo judgments: website keeps #findings only; App matches that list."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    html = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
    css = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
    js = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
    main_kt = (ROOT / "android/app/src/main/java/com/tube/healthing/MainActivity.kt").read_text(
        encoding="utf-8"
    )
    body_kt = (ROOT / "android/app/src/main/java/com/tube/healthing/BodyMap.kt").read_text(
        encoding="utf-8"
    )
    judge_kt = (ROOT / "android/app/src/main/java/com/tube/healthing/StoolUrineJudge.kt").read_text(
        encoding="utf-8"
    )
    failed = 0

    def req(ok: bool, msg: str) -> None:
        nonlocal failed
        if not ok:
            print(f"FAIL {msg}")
            failed += 1
        else:
            print(f"OK {msg}")

    req("#circle-result { display: none !important; }" in html, "inline hide circle-result")
    req(".circle-result {\n  display: none !important;\n}" in css, "css hide circle-result")
    req("Photo judgments live only in #findings" in js, "web panel no longer paints judgments")
    req('id="findings"' in html, "website findings list kept")
    req("fun photoJudgmentLines(" in body_kt, "App photoJudgmentLines")
    req("photoJudgmentLines(summaryJson" in main_kt, "App session list uses shared photo lines")
    req("fun briefCircleLine(" in judge_kt, "App stool/urine line matches website briefCircleLine")
    req("油光／淡脂線索" not in judge_kt.split("fun briefCircleLine")[0], "no oily clue in status builder")
    req("camera-privacy-note" in html, "photo privacy caption kept")
    req("DESIGNER_EMAIL" in js, "designer gates kept")
    if failed:
        print(f"{failed} FAIL")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
