"""One-shot: backfill MST on legacy deviation rows + reclassify match buckets."""
from __future__ import annotations

from app.deviation import (
    backfill_mst_from_health_records,
    fetch_mst_chart_payload,
    reclassify_mst_match_buckets,
)


def main() -> None:
    n = backfill_mst_from_health_records(limit=300)
    print("backfill", n)
    m = reclassify_mst_match_buckets(limit=300)
    print("reclassify", m)
    payload = fetch_mst_chart_payload()
    print("totals", payload.get("totals"))
    for mst in range(1, 11):
        block = payload["mst"][str(mst)]
        ok = block.get("符合") or {}
        bad = block.get("不符合") or {}
        sparse = block.get("樣本不足") or {}
        if ok or bad or sparse:
            print(f"MST{mst}", "ok", ok, "bad", bad, "sparse", sparse)


if __name__ == "__main__":
    main()
