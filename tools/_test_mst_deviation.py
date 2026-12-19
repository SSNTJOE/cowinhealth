#!/usr/bin/env python3
"""Smoke tests for MST classify + deviation chart aggregates."""
from __future__ import annotations

from app.deviation import (
    MATCH_BAD,
    MATCH_OK,
    aggregate_mst_chart_counts,
    chart_age_band,
    chart_disease_types,
    classify_match_bucket,
)
from app.mst import MST_LAB, classify_mst_lab, mst_from_face_result


def main() -> None:
    for i, spec in MST_LAB.items():
        got = classify_mst_lab({"L": spec["L"], "a": spec["a"], "b": spec["b"]})
        assert got == i, (i, got)
        # Stored /api/records rows carry face_grid (not live analyze mst); hydrate must work.
        from_grid = mst_from_face_result(
            {"face_grid": {"complexion": {"lab": {"L": spec["L"], "a": spec["a"], "b": spec["b"]}}}}
        )
        assert from_grid == i, (i, from_grid)

    mid = classify_mst_lab({"L": 66.5, "a": 5.65, "b": 24.9})
    print("mid5-6", mid)

    assert chart_age_band(9) is None
    assert chart_age_band(10) == "青少年"
    assert chart_age_band(19) == "青少年"
    assert chart_age_band(20) == "成年人"
    assert chart_age_band(64) == "成年人"
    assert chart_age_band(65) == "老年"

    diseases = chart_disease_types(
        {"conditions_json": '["糖尿病","高血壓","服用抗凝血劑"]'}
    )
    assert diseases == ["糖尿病", "高血壓"], diseases

    row = {
        "mst": 5,
        "gender": "男",
        "chart_age_band": "成年人",
        "cct": 4200,
        "brightness_gain": 1.0,
        "disease_types": "高血壓",
        "mean_all": 6.0,
        "judgment_face": "健康",
        "judgment_tongue": "健康",
        "judgment_coat": "健康",
    }
    peers = [
        {**row, "mean_all": 6.2, "cct": 4300, "brightness_gain": 1.05},
        {**row, "mean_all": 5.8, "cct": 4100, "brightness_gain": 0.95},
    ]
    m = classify_match_bucket(row, peers)
    print("match", m)
    assert m["match_bucket"] == MATCH_OK

    bad_row = {**row, "mean_all": 2.0, "judgment_face": "實熱"}
    m2 = classify_match_bucket(bad_row, peers)
    print("mismatch", m2)
    assert m2["match_bucket"] == MATCH_BAD

    agg = aggregate_mst_chart_counts(
        [
            {**row, "match_bucket": MATCH_OK},
            {**row, "match_bucket": MATCH_OK, "disease_types": "糖尿病,高血壓"},
            {**row, "match_bucket": MATCH_BAD, "gender": "女", "disease_types": "肝病"},
            {**row, "match_bucket": MATCH_OK, "disease_types": ""},
            {**row, "match_bucket": "樣本不足", "disease_types": "高血壓"},
        ]
    )
    print(agg["mst"]["5"])
    assert agg["mst"]["5"][MATCH_OK]["男·成年人·高血壓"] == 2
    assert agg["mst"]["5"][MATCH_OK]["男·成年人·糖尿病"] == 1
    assert agg["mst"]["5"][MATCH_OK]["男·成年人·無特殊疾病"] == 1
    assert agg["mst"]["5"]["樣本不足"]["男·成年人·高血壓"] == 1
    print("ALL UNIT OK")


if __name__ == "__main__":
    main()
