"""Print phone verify Lab deltas vs PC verify for same kelvin."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.color_temp_capture import read_log_rows, DEFAULT_VERIFY_CSV  # noqa: E402

kelvin = int(sys.argv[1]) if len(sys.argv) > 1 else 4200
phone_batch = sys.argv[2] if len(sys.argv) > 2 else "verify-phone-4200-record417"
pc_batch = sys.argv[3] if len(sys.argv) > 3 else "verify-pc-4200-record414"

rows = read_log_rows(ROOT / DEFAULT_VERIFY_CSV)
phone = {r["modality"]: r for r in rows if r.get("batch_id") == phone_batch}
pc = {r["modality"]: r for r in rows if r.get("batch_id") == pc_batch}
for mod in ("face", "tongue", "coating"):
    p = phone.get(mod)
    c = pc.get(mod)
    if not p or not c:
        print(mod, "missing")
        continue
    dL = float(p["L"]) - float(c["L"])
    da = float(p["a_star"]) - float(c["a_star"])
    db = float(p["b_star"]) - float(c["b_star"])
    dE = (dL * dL + da * da + db * db) ** 0.5
    print(
        f"{mod}: phone={p.get('judgment_label')} L{p['L']}/{p['a_star']}/{p['b_star']} "
        f"pc={c.get('judgment_label')} L{c['L']}/{c['a_star']}/{c['b_star']} "
        f"Δ(phone-pc)=({dL:+.1f},{da:+.1f},{db:+.1f}) dE={dE:.2f}"
    )
