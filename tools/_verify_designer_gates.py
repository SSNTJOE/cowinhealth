#!/usr/bin/env python3
"""Smoke-assert HIRE-108 designer gates (tip web + App). Run before serving tip / APK build."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def ok(msg: str) -> None:
    print(f"PASS: {msg}")


def normalize_email(raw: str | None) -> str:
    email = (raw or "").strip().lower()
    if not email or email == "null" or "@" not in email:
        return ""
    return email


def can_show_designer(has_token: bool, email: str | None) -> bool:
    return bool(has_token) and normalize_email(email) == "cowin.parts@gmail.com"


def can_show_pulse(is_debug: bool, has_token: bool, email: str | None) -> bool:
    return bool(is_debug) and can_show_designer(has_token, email)


def assert_email_matrix() -> None:
    cases = [
        (False, "cowin.parts@gmail.com", False),
        (True, "cowin.parts@gmail.com", True),
        (True, "COWIN.PARTS@GMAIL.COM", True),
        (True, "  cowin.parts@gmail.com  ", True),
        (True, "ssnt.joe@gmail.com", False),
        (True, "SSNT.JOE@gmail.com", False),
        (True, "", False),
        (True, None, False),
        (True, "null", False),
        (False, "ssnt.joe@gmail.com", False),
    ]
    for token, email, expect in cases:
        got = can_show_designer(token, email)
        if got != expect:
            fail(f"canShowDesignerUi({token!r}, {email!r}) -> {got}, want {expect}")
    # Release always hides pulse even for designer.
    if can_show_pulse(False, True, "cowin.parts@gmail.com"):
        fail("release build must hide pulse for designer")
    if not can_show_pulse(True, True, "cowin.parts@gmail.com"):
        fail("debug+designer must show pulse")
    if can_show_pulse(True, True, "ssnt.joe@gmail.com"):
        fail("debug+ssnt.joe must hide pulse")
    ok("email matrix (ssnt.joe hide / cowin.parts show; release pulse hide)")


def assert_tip_web() -> None:
    index = (ROOT / "app/static/index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "app/static/app.js").read_text(encoding="utf-8")
    css = (ROOT / "app/static/styles.css").read_text(encoding="utf-8")
    if 'DESIGNER_EMAIL = "cowin.parts@gmail.com"' not in app_js:
        fail("app.js missing DESIGNER_EMAIL")
    if "function applyDesignerDetailFolds" not in app_js:
        fail("app.js missing applyDesignerDetailFolds")
    if "localizeTcmText(\"食療整理：" in app_js:
        fail("app.js still injects diet summary line")
    if "designer-gates" not in index:
        fail("index.html cache-bust missing designer-gates")
    for cap in (
        "teaching-disclaimer-judgments",
        "teaching-disclaimer-organ-scores",
        "teaching-disclaimer-organ-trend",
        "teaching-disclaimer-meal-trends",
    ):
        if f'id="{cap}"' not in index:
            fail(f"index.html missing teaching disclaimer #{cap}")
        if not re.search(
            rf'id="{cap}"[^>]*data-i18n="teachingDisclaimer"',
            index,
        ):
            fail(f"#{cap} must use data-i18n=teachingDisclaimer")
    common = (ROOT / "app/static/common.js").read_text(encoding="utf-8")
    if '"teachingDisclaimer"' not in common:
        fail("common.js missing teachingDisclaimer i18n key")
    for fid in (
        "face-detail-fold",
        "tongue-detail-fold",
        "findings-detail-fold",
        "organ-score-detail-fold",
        "backup-detail-fold",
        "face-grid-wrap",
        "tongue-grid-wrap",
    ):
        if not re.search(rf'id="{fid}"[^>]*\bhidden\b', index):
            fail(f"#{fid} must start hidden")
    if "is-designer-details" not in index or "is-designer-details" not in css:
        fail("CSS lock body.is-designer-details missing")
    if not re.search(
        r"__healthingUser\s*=\s*Object\.assign[\s\S]{0,80}email:\s*loginEmail",
        app_js,
    ):
        fail("login must set email immediately")
    if not re.search(
        r"logout-btn[\s\S]{0,400}__healthingUser\s*=\s*\{\}[\s\S]{0,80}applyDesignerDetailFolds",
        app_js,
    ):
        fail("logout must clear email + re-apply folds")
    ok("tip web gates + diet-hide + account-switch hooks")


def assert_app() -> None:
    access = (
        ROOT / "android/app/src/main/java/com/tube/healthing/DesignerAccess.kt"
    ).read_text(encoding="utf-8")
    main = (
        ROOT / "android/app/src/main/java/com/tube/healthing/MainActivity.kt"
    ).read_text(encoding="utf-8")
    layout = (
        ROOT / "android/app/src/main/res/layout/activity_main.xml"
    ).read_text(encoding="utf-8")
    gradle = (ROOT / "android/app/build.gradle.kts").read_text(encoding="utf-8")
    if "cowin.parts@gmail.com" not in access:
        fail("DesignerAccess missing DESIGNER_EMAIL")
    if "canShowPulseUi" not in access:
        fail("DesignerAccess missing canShowPulseUi")
    # Comments/KDoc may mention BuildConfig.DEBUG; forbid executable use.
    code_lines = [
        ln
        for ln in access.splitlines()
        if ln.strip() and not ln.lstrip().startswith(("*", "/", "//"))
    ]
    if any("BuildConfig.DEBUG" in ln for ln in code_lines):
        fail("DesignerAccess must not read BuildConfig.DEBUG")
    for needle in (
        "DesignerAccess.canShowDesignerUi",
        "DesignerAccess.canShowPulseUi",
        "clearLoggedInEmail",
        "refreshDesignerOnlyUi",
        "rememberLoggedInEmail",
    ):
        if needle not in main:
            fail(f"MainActivity missing {needle}")
    if not re.search(
        r"canShowPulseMeasure\(\)[\s\S]{0,160}DesignerAccess\.canShowPulseUi\(\s*BuildConfig\.DEBUG",
        main,
    ):
        fail("canShowPulseMeasure must call canShowPulseUi(BuildConfig.DEBUG, …)")
    for vid in ("openPulse", "faceDetailToggle", "tongueDetailToggle"):
        if not re.search(
            rf'android:id="@\+id/{vid}"[\s\S]*?android:visibility="gone"',
            layout,
        ):
            fail(f"{vid} must start visibility=gone")
    if "assertDesignerGates" not in gradle:
        fail("build.gradle.kts missing assertDesignerGates")
    ver = re.search(r'versionName\s*=\s*"([^"]+)"', gradle)
    if not ver:
        fail("build.gradle.kts missing versionName")
    # Keep help captions hidden (HIRE-110); teaching disclaimer captions are separate.
    for hid in ("appSub", "serverNote"):
        if not re.search(
            rf'android:id="@\+id/{hid}"[\s\S]*?android:visibility="gone"',
            layout,
        ):
            fail(f"{hid} must stay visibility=gone")
    for cap in (
        "teachingDisclaimerJudgments",
        "teachingDisclaimerOrganScores",
        "teachingDisclaimerOrganTrend",
        "teachingDisclaimerMealTrends",
    ):
        if f'android:id="@+id/{cap}"' not in layout:
            fail(f"layout missing teaching disclaimer @{cap}")
    if "teachingDisclaimer" not in main:
        fail("MainActivity must wire teachingDisclaimer captions")
    # APK bump for this teaching-disclaimer ship (skip 1.21 affiliate; ship as 1.22).
    if ver.group(1) < "1.22":
        fail(f"APK version should be >= 1.22 after teaching disclaimer (got {ver.group(1)})")
    ok("App DesignerAccess + MainActivity + layout + gradle assert")


def main() -> None:
    assert_email_matrix()
    assert_tip_web()
    assert_app()
    print("ALL PASS")


if __name__ == "__main__":
    main()
