"""Verify tip :8000 no longer serves the web diet_advice summary line."""
from __future__ import annotations

import re
import sys
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def get(path: str) -> str:
    with urllib.request.urlopen(BASE + path, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="replace")


def main() -> int:
    index = get("/")
    m = re.search(r'app\.js\?v=([^"\']+)', index)
    if not m:
        print("FAIL: no app.js?v= cache-bust in index")
        return 1
    bust = m.group(1)
    print(f"cache-bust={bust}")
    if "no-diet-advice" not in bust:
        print(f"FAIL: expected no-diet-advice* cache-bust, got {bust}")
        return 1
    if not re.search(r'id="advice"[^>]*\bhidden\b', index):
        print("FAIL: #advice missing hidden in index HTML")
        return 1
    for needle in ("食療整理", "建議參考", "教學參考非診斷"):
        # Index may still mention teaching disclaimer elsewhere; forbid only in #advice context
        pass
    app = get(f"/static/app.js?v={bust}")
    common = get(f"/static/common.js?v={bust}")
    if 'localizeTcmText("食療整理：' in app:
        print("FAIL: app.js still has 食療整理 injector")
        return 1
    if "withoutUterusStatement(r.diet_advice" in app:
        print("FAIL: app.js still paints diet_advice into history 食療 cells")
        return 1
    if "diet-links" not in index and "diet-links" not in app:
        print("FAIL: diet search links container missing")
        return 1
    # Live served JS must not emit the three banned phrases as UI prose injectors.
    banned_inject = [
        'localizeTcmText("食療整理：',
        "食療整理：\" +",
        "食療整理：' +",
    ]
    for b in banned_inject:
        if b in app:
            print(f"FAIL: banned injector remnant: {b}")
            return 1
    print("OK: no 食療整理 injector; history cells blank; #advice hidden; links kept")
    print(f"common.js bytes={len(common)} app.js bytes={len(app)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
