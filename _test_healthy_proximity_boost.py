"""Smoke: near-healthy lift + mild-disease ceilings (not all-9 childlike)."""
from __future__ import annotations

from app.analysis import (
    HEALTHY_PROXIMITY_SOFT_FLOOR,
    HEALTHY_PROXIMITY_TARGET,
    apply_healthy_proximity_boost,
    assess_healthy_proximity,
    is_healthy_leaning_label,
    mild_disease_organ_ceilings,
    pathologic_organs_from_patterns,
)
from app.syndrome import compose_organ_health


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    expect(is_healthy_leaning_label("基本色"), "基本色")
    expect(is_healthy_leaning_label("接近正常"), "接近正常")
    expect(is_healthy_leaning_label("苔色中性"), "苔色中性")
    expect(not is_healthy_leaning_label("實熱"), "實熱 not healthy")

    expect(HEALTHY_PROXIMITY_TARGET <= 8, f"target not childlike got {HEALTHY_PROXIMITY_TARGET}")
    expect(HEALTHY_PROXIMITY_SOFT_FLOOR <= 7, f"soft floor got {HEALTHY_PROXIMITY_SOFT_FLOOR}")

    caps = mild_disease_organ_ceilings(["高血壓", "胃病", "脂肪肝"])
    expect(caps.get("heart") == 7, f"heart cap {caps}")
    expect(caps.get("kidney") == 6, f"kidney cap {caps}")
    expect(caps.get("stomach") == 5, f"stomach cap {caps}")
    expect(caps.get("liver") == 5, f"liver fatty cap {caps}")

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
    expect(proximity["near_healthy"] is True, f"near_healthy got {proximity}")

    # Mild 壯年: HTN + GERD + fatty liver — disease organs capped, others decent.
    before = {
        "heart_score": 9,
        "liver_score": 9,
        "kidney_score": 9,
        "lung_score": 6,
        "spleen_score": 9,
        "stomach_score": 9,
    }
    after, meta = apply_healthy_proximity_boost(
        before,
        proximity,
        source_maps={
            "face": {"heart_score": 6, "liver_score": 6, "kidney_score": 6, "lung_score": 6},
            "tongue_body": {"heart_score": 7, "liver_score": 7, "spleen_score": 7},
            "tongue_coat": {"stomach_score": 7},
        },
        pathologic_organs=set(),
        conditions=["高血壓", "胃病", "肝病"],
    )
    expect(meta["applied"] is True, f"applied got {meta}")
    expect(after["heart_score"] == 7, f"heart ballpark got {after}")
    expect(after["kidney_score"] == 6, f"kidney ballpark got {after}")
    expect(after["liver_score"] == 5, f"liver ballpark got {after}")
    expect(after["stomach_score"] == 5, f"stomach ballpark got {after}")
    expect(after["spleen_score"] == 6, f"spleen mild cap got {after}")
    expect(after["lung_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, f"lung decent {after}")
    expect(after["lung_score"] <= HEALTHY_PROXIMITY_TARGET, f"lung not all-9 {after}")
    expect(max(after.values()) < 9, f"no organ stuck at 9+ got {after}")
    print(
        "mild 壯年 caps:",
        f"heart {after['heart_score']} kidney {after['kidney_score']} "
        f"liver {after['liver_score']} stomach {after['stomach_score']} "
        f"lung {after['lung_score']} spleen {after['spleen_score']}",
    )

    # Unaffected near-healthy: soft floor lifts middling scores, not to 9.
    clean_before = {
        "heart_score": 5,
        "liver_score": 5,
        "kidney_score": 6,
        "lung_score": 6,
        "spleen_score": 5,
        "stomach_score": 6,
    }
    clean_after, clean_meta = apply_healthy_proximity_boost(
        clean_before,
        proximity,
        pathologic_organs=set(),
        conditions=[],
    )
    expect(clean_meta["applied"] is True, f"clean boost {clean_meta}")
    for key, prev in clean_before.items():
        expect(clean_after[key] >= prev, f"{key} must not drop")
        expect(
            clean_after[key] >= HEALTHY_PROXIMITY_SOFT_FLOOR,
            f"{key} soft floor got {clean_after[key]}",
        )
        expect(clean_after[key] <= HEALTHY_PROXIMITY_TARGET, f"{key} ≤ target got {clean_after}")
    avg_after = sum(clean_after.values()) / len(clean_after)
    expect(6.5 <= avg_after <= 8.0, f"clean avg in band got {avg_after:.1f}")
    print(f"clean near-healthy avg {sum(clean_before.values())/len(clean_before):.1f} → {avg_after:.1f}")

    # Prefer bianzheng 接近正常 over noisy zone body bias 偏白.
    bian_prox = assess_healthy_proximity(
        face_grid={"complexion": {"bias": "基本色"}},
        tongue_grid={
            "body": {"bias": "偏白"},
            "coating": {"bias": "苔色中性"},
            "bianzheng": {"bias": "接近正常", "label": "正常"},
        },
    )
    expect(bian_prox["near_healthy"] is True, f"near_healthy via bian got {bian_prox}")

    # Near-healthy + HTN stickers: lift but HTN ceilings apply.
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
        conditions=["高血壓"],
    )
    expect(sticker_meta["applied"] is True, f"near-healthy ignores stickers got {sticker_meta}")
    expect(sticker_after["heart_score"] <= 7, f"heart capped {sticker_after}")
    expect(sticker_after["heart_score"] >= 4, f"heart lifted from 3 got {sticker_after}")
    expect(sticker_after["kidney_score"] <= 6, f"kidney capped {sticker_after}")
    expect(sticker_after["lung_score"] >= HEALTHY_PROXIMITY_SOFT_FLOOR, f"lung {sticker_after}")
    print(
        f"HTN near-healthy: heart {sticker_before['heart_score']}→{sticker_after['heart_score']} "
        f"kidney {sticker_before['kidney_score']}→{sticker_after['kidney_score']} "
        f"lung {sticker_before['lung_score']}→{sticker_after['lung_score']}"
    )

    # Real pathology when NOT near-healthy: skip.
    path_after, path_meta = apply_healthy_proximity_boost(
        {"heart_score": 3, "lung_score": 5},
        {"lean_ratio": 0.5, "near_healthy": False, "lean_count": 1, "vote_count": 3},
        source_maps={
            "face": {"heart_score": 2, "lung_score": 6},
            "tongue_body": {"heart_score": 3, "lung_score": 5},
        },
        pathologic_organs={"heart"},
    )
    expect(path_after["heart_score"] == 3, f"pathology heart stays 3 got {path_after}")
    expect("heart_score" in path_meta["skipped_pathology"], f"skip heart got {path_meta}")

    # Missing sources: never invent keys.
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
    expect("bladder_score" not in partial, f"no bladder got {partial}")
    boosted_partial, _ = apply_healthy_proximity_boost(partial, proximity)
    expect(set(boosted_partial.keys()) == set(partial.keys()), f"no new keys {boosted_partial}")

    empty_boost, empty_meta = apply_healthy_proximity_boost({}, proximity)
    expect(empty_boost == {}, f"empty stays empty got {empty_boost}")
    expect(empty_meta["applied"] is False, "empty not applied")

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

    print("OK healthy-proximity-boost")


if __name__ == "__main__":
    main()
