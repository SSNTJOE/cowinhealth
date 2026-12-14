"""Phase 1 disease/age/BMI → Phase 2 color refine → Phase 3 finals."""
from __future__ import annotations

from app.analysis import (
    HEALTHY_SCORE_MIN,
    PATTERN_SCORE_MAX,
    build_preliminary_organ_baseline,
    refine_patterns_with_color_modalities,
)


def test_phase1_menopause_bmi_priors():
    prelim = build_preliminary_organ_baseline(
        conditions=["高血壓", "脂肪肝"],
        symptoms="",
        discomfort="",
        female=False,
        age=51,
        height_cm=170,
        weight_kg=71,  # BMI ~24.6
        pulse=None,
    )
    ceilings = prelim["ceilings"]
    assert ceilings.get("heart") == 7
    assert ceilings.get("kidney") is not None and ceilings["kidney"] <= 6
    assert ceilings.get("liver") == 5
    soft = (prelim["profile_ctx"] or {}).get("soft_patterns") or {}
    assert "kidney" in soft
    # Phase-1 priors should sit at ceilings for capped organs.
    assert prelim["scores"]["heart_score"] == ceilings["heart"]
    assert prelim["scores"]["liver_score"] == ceilings["liver"]


def test_phase2_healthy_lab_clears_soft_sticker():
    prelim_patterns = {"kidney_pattern": "虛寒", "heart_pattern": "待觀察"}
    prelim_overlays = {"kidney": "weak-cold.png", "heart": None}
    refined = refine_patterns_with_color_modalities(
        prelim_patterns,
        prelim_overlays,
        face_patterns={"kidney": "健康", "heart": "健康"},
        body_patterns={"kidney": "健康", "heart": "健康"},
        coat_patterns={"kidney": "健康", "heart": "健康"},
        face_scores={"kidney_score": 9, "heart_score": 9},
        body_scores={"kidney_score": 8, "heart_score": 8},
        coat_scores={"kidney_score": 8, "heart_score": 8},
        female=False,
    )
    assert refined["patterns"]["kidney_pattern"] == "健康"
    assert refined["overlays"].get("kidney") is None


def test_phase2_extreme_lab_wins_over_prelim():
    prelim_patterns = {"liver_pattern": "待觀察"}
    prelim_overlays = {"liver": None}
    refined = refine_patterns_with_color_modalities(
        prelim_patterns,
        prelim_overlays,
        face_patterns={"liver": "實熱"},
        body_patterns={},
        coat_patterns={},
        face_scores={"liver_score": PATTERN_SCORE_MAX},
        body_scores=None,
        coat_scores=None,
        female=False,
    )
    assert refined["patterns"]["liver_pattern"] == "實熱"
    assert refined["overlays"].get("liver") == "strong-hot.png"


def test_phase2_mid_lab_keeps_prelim_soft():
    prelim_patterns = {"kidney_pattern": "虛寒"}
    prelim_overlays = {"kidney": "weak-cold.png"}
    mid = PATTERN_SCORE_MAX + 2  # 6
    assert mid < HEALTHY_SCORE_MIN
    refined = refine_patterns_with_color_modalities(
        prelim_patterns,
        prelim_overlays,
        face_patterns={"kidney": "待觀察"},
        body_patterns={"kidney": "待觀察"},
        coat_patterns={},
        face_scores={"kidney_score": mid},
        body_scores={"kidney_score": mid},
        coat_scores=None,
        female=False,
    )
    assert refined["patterns"]["kidney_pattern"] == "虛寒"


if __name__ == "__main__":
    test_phase1_menopause_bmi_priors()
    test_phase2_healthy_lab_clears_soft_sticker()
    test_phase2_extreme_lab_wins_over_prelim()
    test_phase2_mid_lab_keeps_prelim_soft()
    print("OK scoring-pipeline-phases")
