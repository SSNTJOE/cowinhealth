"""Dual-modality organ hit drops composite; ORGAN_SCORE_BIAS is off."""
from __future__ import annotations

from app.analysis import (
    DUAL_MODALITY_HIT_MAX,
    DUAL_MODALITY_HIT_PENALTY,
    HEALTHY_SCORE_MIN,
    ORGAN_SCORE_BIAS,
    apply_dual_modality_organ_drop,
    apply_healthy_proximity_boost,
    apply_organ_score_bias,
    collect_modality_organ_indications,
    dual_modality_hit_organs,
)
from app.syndrome import compose_organ_health


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    expect(ORGAN_SCORE_BIAS == 0, f"bias must be 0 got {ORGAN_SCORE_BIAS}")
    expect(DUAL_MODALITY_HIT_PENALTY == 2, f"penalty {DUAL_MODALITY_HIT_PENALTY}")
    expect(DUAL_MODALITY_HIT_MAX == 5, f"max {DUAL_MODALITY_HIT_MAX}")
    expect(DUAL_MODALITY_HIT_MAX < HEALTHY_SCORE_MIN, "cap below 健康")

    # Face 腸胃實熱 + coat 胃虛 → stomach dual-hit (teaching text / marks).
    face_grid = {
        "complexion": {"meaning": "腸胃實熱", "bias": "實熱"},
        "marks": [
            {"organ": "stomach", "pattern": "熱證", "weight": 1.8},
            {"organ": "large_intestine", "pattern": "實證", "weight": 1.6},
        ],
        "cells": [
            {"id": 12, "meaning": "腸胃實熱", "organs": ["large_intestine", "stomach"]},
        ],
    }
    tongue_grid = {
        "coating": {"bias": "白苔很少", "meaning": "胃虛", "reading": "白苔很少 → 胃虛"},
        "marks": [
            {"organ": "stomach", "pattern": "虛證", "weight": 1.8, "source": "coat"},
        ],
        "cells": [
            {
                "id": "center",
                "meaning": "白苔很少 → 胃虛",
                "interpretation": "中（脾胃／舌中）主要觀察舌苔 白苔很少 → 胃虛",
            }
        ],
    }
    indications = collect_modality_organ_indications(
        face_grid=face_grid,
        tongue_grid=tongue_grid,
        face_findings=["臉：腸胃實熱（教學示範，非診斷）"],
        tongue_findings=["舌苔白苔很少 → 胃虛"],
    )
    expect("stomach" in indications["face"], f"face indications {indications}")
    expect("stomach" in indications["tongue_coat"], f"coat indications {indications}")
    hits = dual_modality_hit_organs(indications)
    expect("stomach" in hits, f"dual hit organs {hits}")

    # Numeric path that previously reached 8 with bias=+1 / proximity.
    face_scores = {"stomach_score": 6, "large_intestine_score": 6}
    coat_scores = {"stomach_score": 7}
    composites, _ = compose_organ_health(
        {"face": face_scores, "tongue_coat": coat_scores}
    )
    expect(composites["stomach_score"] == 6, f"compose {composites}")

    boosted, boost_meta = apply_healthy_proximity_boost(
        composites,
        {"lean_ratio": 0.9, "near_healthy": True},
        source_maps={"face": face_scores, "tongue_coat": coat_scores},
        pathologic_organs={"stomach"},
        blocked_organs=hits,
        conditions=[],
    )
    expect(
        "stomach_score" in boost_meta.get("skipped_dual_hit") or [],
        f"boost should skip dual-hit got {boost_meta}",
    )
    expect(boosted["stomach_score"] == 6, f"no proximity lift {boosted}")

    after_bias = apply_organ_score_bias(boosted) or {}
    expect(after_bias["stomach_score"] == 6, f"bias 0 keeps 6 got {after_bias}")

    final, drop_meta = apply_dual_modality_organ_drop(after_bias, hits)
    expect(drop_meta["applied"] is True, f"drop meta {drop_meta}")
    expect(final["stomach_score"] == 4, f"min(6-2,5)=4 got {final}")
    expect(final["stomach_score"] <= DUAL_MODALITY_HIT_MAX, "under cap")
    expect(final["stomach_score"] < HEALTHY_SCORE_MIN, "not 健康 band")

    # High score after proximity still capped: 8 → min(6,5)=5.
    high, high_meta = apply_dual_modality_organ_drop({"stomach_score": 8}, {"stomach"})
    expect(high["stomach_score"] == 5, f"cap path got {high} meta {high_meta}")

    # Single modality indication: no drop.
    single = collect_modality_organ_indications(
        face_grid=face_grid,
        tongue_grid={"coating": {"bias": "苔色中性", "meaning": "未見黃／黑灰／少白苔"}},
    )
    expect("stomach" not in dual_modality_hit_organs(single), f"single {single}")

    # Lung not in dual-hit organ set even if face+body agree.
    lung_ind = {
        "face": {"lung"},
        "tongue_body": {"lung"},
        "tongue_coat": set(),
    }
    expect(dual_modality_hit_organs(lung_ind) == set(), "lung excluded from dual-hit set")

    print(
        "dual-hit ok:",
        f"stomach {composites['stomach_score']}→{final['stomach_score']}",
        f"penalty={DUAL_MODALITY_HIT_PENALTY} max={DUAL_MODALITY_HIT_MAX}",
        f"bias={ORGAN_SCORE_BIAS}",
    )


if __name__ == "__main__":
    main()
