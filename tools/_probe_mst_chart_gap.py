"""Probe why MST charts see too few usable rows."""
from __future__ import annotations

from app.db import connect
from app.deviation import PEER_MIN_N, aggregate_mst_chart_counts
from app.shared_catalog import fetch_mst_deviation_rows


def main() -> None:
    print("PEER_MIN_N", PEER_MIN_N)
    rows = fetch_mst_deviation_rows()
    print("fetch_mst_deviation_rows", len(rows))
    for r in rows[:20]:
        print(r)
    payload = aggregate_mst_chart_counts(rows)
    print("totals", payload.get("totals"))
    for mst in range(1, 11):
        block = payload["mst"][str(mst)]
        ok = block.get("符合") or {}
        bad = block.get("不符合") or {}
        if ok or bad:
            print("mst", mst, "ok", ok, "bad", bad)

    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, recorded_at, mst, match_bucket, peer_n,
                       chart_age_band, gender, disease_types, mean_all, cct
                FROM catalog_deviations
                WHERE recorded_at >= %s
                ORDER BY recorded_at
                """,
                ("2026-12-18",),
            )
            print("--- deviations since 12-18 ---")
            for r in cur.fetchall():
                print(dict(r))
            cur.execute(
                """
                SELECT COUNT(*) AS c FROM health_records
                WHERE record_date >= %s
                  AND face_grid_json IS NOT NULL AND face_grid_json <> ''
                """,
                ("2026-12-18",),
            )
            print("face grids since 18", cur.fetchone())
            cur.execute(
                """
                SELECT COUNT(*) AS c FROM catalog_deviations
                WHERE mst IS NULL
                  AND recorded_at >= %s
                """,
                ("2026-12-01",),
            )
            print("null mst since Dec 1", cur.fetchone())
    finally:
        conn.close()


if __name__ == "__main__":
    main()
