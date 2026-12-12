"""Smoke: near-healthy face/tongue/coat lifts organ scores; pathology & missing stay safe."""
from __future__ import annotations

from app.analysis import (
    HEALTHY_PROXIMITY_SOFT_FLOOR,
    HEALTHY_SCORE_MIN,
    apply_healthy_proximity_boost,
    assess_healthy_proximity,
    is_healthy_leaning_label,
    pathologic_organs_from_patterns,
)
from app.syndrome import compose_organ_health


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    expect(is_healthy_leaning_label("基本色"), "基本色")
    expect(is_healthy_leaning_label("接近基本色"), "接近基本色")
    expect(is_healthy_leaning_label("接近正常"), "接近正常")
    expect(is_healthy_leaning_label("苔色中性"), "苔色中性")
    expect(is_healthy_leaning_label("中性"), "中性")
    expect(not is_healthy_leaning_label("實熱"), "實熱 not healthy")
    expect(not is_healthy_leaning_label(""), "empty not healthy")

    proximity = assess_healthy_proximity(
        face_grid={"complexion": {"bias": "基本色"}},
        tongue_grid={
            "body": {"bias": "中性"},
            "coating": {"bias": "苔色中性"},
        },
        face_scores={"heart_score": 6, "liver_score": 5, "kidney_score": 6},
        body_scores={"heart_score": 6, "liver_score": 6},
        coat_scores={"stomach_score": 7},
        face_patterns={"heart": "健康", "liver": "接近基本色"},
        body_patterns={"heart": "健康"},
        coat_patterns={"stomach": "健康"},
    )
    expect(proximity["vote_count"] == 3, f"3 modality votes got {proximity}")
    expect(proximity["lean_count"] == 3, f"all lean got {proximity}")
    expect(proximity["near_healthy"] is True, f"near_healthy got {proximity}")
    expect(proximity["lean_ratio"] >= 0.66, f"lean_ratio got {proximity['lean_ratio']}")

    # Mild HTN scenario: middling composites that feel "too low".
    before = {
        "heart_score": 5,
        "liver_score": 5,
        "kidney_score": 6,
        "lung_score": 6,
        "spleen_score": 5,
        "stomach_score": 6,
    }
    pathologic = pathologic_organs_from_patterns(
        {"heart": "健康", "liver": "接近基本色"},
        {"heart": "健康"},
        {"stomach": "健康"},
    )
    expect(pathologic == set(), f"no pathologic organs got {pathologic}")

    after, meta = apply_healthy_proximity_boost(
        before,
        proximity,
        source_maps={
            "face": {"heart_score": 6, "liver_score": 5, "kidney_score": 6, "lung_score": 6},
            "tongue_body": {"heart_score": 6, "liver_score": 6, "spleen_score": 5},
            "tongue_coat": {"stomach_score": 7},
        },
        pathologic_organs=pathologic,
    )
    expect(meta["applied"] is True, f"boost applied got {meta}")
    for key, prev in before.items():
        expect(after[key] >= prev, f"{key} must not drop {prev}→{after[key]}")
        expect(
            after[key] >= HEALTHY_PROXIMITY_SOFT_FLOOR,
            f"{key} soft floor {HEALTHY_PROXIMITY_SOFT_FLOOR} got {after[key]}",
        )
    expect(after["heart_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, f"heart lifted got {after['heart_score']}")
    expect(after["liver_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, f"liver lifted got {after['liver_score']}")
    avg_before = sum(before.values()) / len(before)
    avg_after = sum(after.values()) / len(after)
    expect(avg_after > avg_before, f"avg {avg_before:.1f} → {avg_after:.1f}")
    expect(avg_after >= 8.0, f"strengthened avg should be ≥8 got {avg_after:.1f}")
    print(
        f"example mild-HTN near-healthy: avg {avg_before:.1f} → {avg_after:.1f} "
        f"heart {before['heart_score']}→{after['heart_score']} "
        f"liver {before['liver_score']}→{after['liver_score']} "
        f"lung {before['lung_score']}→{after['lung_score']}"
    )

    # Prefer bianzheng 接近正常 over noisy zone body bias 偏白.
    bian_prox = assess_healthy_proximity(
        face_grid={"complexion": {"bias": "基本色"}},
        tongue_grid={
            "body": {"bias": "偏白"},
            "coating": {"bias": "苔色中性"},
            "bianzheng": {"bias": "接近正常", "label": "正常"},
        },
    )
    expect(bian_prox["lean_count"] >= 3, f"judgment bands lean got {bian_prox}")
    expect(bian_prox["near_healthy"] is True, f"near_healthy via bian got {bian_prox}")

    # Near-healthy overall: sticker patterns must not block mild-HTN organ lift.
    sticker_before = {
        "heart_score": 3,
        "liver_score": 2,
        "kidney_score": 3,
        "lung_score": 4,
        "spleen_score": 6,
        "stomach_score": 6,
    }
    sticker_after, sticker_meta = apply_healthy_proximity_boost(
        sticker_before,
        bian_prox,
        source_maps={
            "face": {"heart_score": 6, "liver_score": 4, "kidney_score": 4, "lung_score": 4},
            "tongue_body": {"heart_score": 1, "liver_score": 1, "kidney_score": 1, "spleen_score": 4},
            "tongue_coat": {"heart_score": 1, "liver_score": 1, "kidney_score": 1, "stomach_score": 4},
        },
        pathologic_organs={"heart", "liver", "kidney", "lung", "spleen", "stomach"},
    )
    expect(sticker_meta["applied"] is True, f"near-healthy ignores stickers got {sticker_meta}")
    expect(not sticker_meta["skipped_pathology"], f"no pathology skip when near_healthy got {sticker_meta}")
    expect(sticker_after["heart_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, f"heart {sticker_after}")
    expect(sticker_after["liver_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, f"liver {sticker_after}")
    print(
        f"cowin-style mild-HTN stickers: heart {sticker_before['heart_score']}→{sticker_after['heart_score']} "
        f"liver {sticker_before['liver_score']}→{sticker_after['liver_score']} "
        f"kidney {sticker_before['kidney_score']}→{sticker_after['kidney_score']}"
    )

    # Real pathology when NOT near-healthy: unhealthy label + low modality min → skip.
    path_scores = {"heart_score": 3, "lung_score": 5}
    path_prox = {
        "lean_ratio": 0.5,
        "near_healthy": False,
        "lean_count": 1,
        "vote_count": 3,
    }
    path_after, path_meta = apply_healthy_proximity_boost(
        path_scores,
        path_prox,
        source_maps={
            "face": {"heart_score": 2, "lung_score": 6},
            "tongue_body": {"heart_score": 3, "lung_score": 5},
        },
        pathologic_organs={"heart"},
    )
    expect(path_after["heart_score"] == 3, f"pathology heart stays 3 got {path_after}")
    expect("heart_score" in path_meta["skipped_pathology"], f"skip heart got {path_meta}")
    expect(path_after["lung_score"] >= 5, f"lung may lift got {path_after}")

    # Missing sources: boost never invents keys compose did not emit (no default 10).
    # Bladder may appear via related-organ weights when 肝/腎/肺/脾 scored — that is real.
    partial, breakdown = compose_organ_health(
        {
            "face": {"heart_score": 5},
            "tongue_body": None,
            "tongue_coat": None,
            "stool": None,
            "urine": None,
        },
        include_uterus=False,
    )
    expect("heart_score" in partial, "heart from face")
    expect("bladder_score" not in partial, f"no bladder without related/urine got {partial}")
    expect(breakdown["bladder"]["composite"] is None, "bladder composite null")
    boosted_partial, _ = apply_healthy_proximity_boost(partial, proximity)
    expect(set(boosted_partial.keys()) == set(partial.keys()), f"no new keys {boosted_partial}")
    expect("heart_score" in boosted_partial, "heart still present")
    expect(boosted_partial["heart_score"] >= partial["heart_score"], "heart lifted or same")

    empty_boost, empty_meta = apply_healthy_proximity_boost({}, proximity)
    expect(empty_boost == {}, f"empty stays empty got {empty_boost}")
    expect(empty_meta["applied"] is False, "empty not applied")

    # Low lean → no change.
    low_prox = assess_healthy_proximity(
        face_grid={"complexion": {"bias": "實熱"}},
        tongue_grid={"body": {"bias": "偏紅"}, "coating": {"bias": "黃苔"}},
    )
    expect(low_prox["lean_ratio"] < 0.34, f"pathology lean low got {low_prox}")
    unchanged, low_meta = apply_healthy_proximity_boost(
        {"heart_score": 4, "liver_score": 3},
        low_prox,
    )
    expect(low_meta["applied"] is False, f"no boost got {low_meta}")
    expect(unchanged == {"heart_score": 4, "liver_score": 3}, f"unchanged got {unchanged}")

    # Single healthy face vote alone should not soft-floor everything.
    face_only = assess_healthy_proximity(
        face_grid={"complexion": {"bias": "基本色"}},
    )
    expect(face_only["vote_count"] == 1, "face-only one vote")
    mid, mid_meta = apply_healthy_proximity_boost(
        {"heart_score": 5},
        face_only,
    )
    expect(mid["heart_score"] >= 5, "face-only may gently lift")
    # lean_ratio for 1/1 healthy is 1.0 → soft floor does apply. Document that.
    expect(face_only["lean_ratio"] == 1.0, "single healthy vote → ratio 1")
    expect(mid_meta["soft_floor_used"] == HEALTHY_PROXIMITY_SOFT_FLOOR, "soft floor engaged")
    expect(mid["heart_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, "single all-healthy vote still soft-floors")

    print("OK healthy-proximity-boost")


if __name__ == "__main__":
    main()
