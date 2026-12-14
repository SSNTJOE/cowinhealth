"""Profile sex+age menopause band + BMI fatty-liver risk wiring."""
from __future__ import annotations

from app.analysis import (
    apply_healthy_proximity_boost,
    apply_profile_soft_patterns,
    assess_profile_tcm_context,
    compute_bmi_value,
    in_menopause_age_band,
)


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    expect(compute_bmi_value(163, 65) == 24.5, "cowin BMI")
    expect(in_menopause_age_band(51, female=False) is True, "male 51 in 40–55")
    expect(in_menopause_age_band(39, female=False) is False, "male 39 out")
    expect(in_menopause_age_band(45, female=True) is True, "female 45 in")
    expect(in_menopause_age_band(44, female=True) is False, "female 44 out")
    expect(in_menopause_age_band(56, female=True) is False, "female 56 out")

    ctx = assess_profile_tcm_context(
        age=51,
        female=False,
        height_cm=163,
        weight_kg=65,
        conditions=["高血壓"],
    )
    expect(ctx["menopause_band"] is True, f"menopause {ctx}")
    expect(ctx["fatty_liver_risk"] is True, f"fatty risk BMI24.5 {ctx}")
    expect(ctx["fatty_liver_tier"] == "overweight", f"tier {ctx}")
    expect(ctx["bmi"] == 24.5, f"bmi {ctx}")
    # Menopause kidney 6 + HTN kidney 7 → 6; BMI≥24 liver 6; HTN heart 8 (+1 bias caps)
    expect(ctx["ceilings"].get("kidney") == 6, f"腎虛本位 ceiling {ctx['ceilings']}")
    expect(ctx["ceilings"].get("liver") == 6, f"liver BMI+meno {ctx['ceilings']}")
    expect(ctx["ceilings"].get("lung") == 7, f"肺虛寒 ceiling {ctx['ceilings']}")
    expect(ctx["ceilings"].get("heart") == 8, f"HTN heart {ctx['ceilings']}")
    expect(ctx["soft_patterns"].get("kidney") == "虛證寒證", f"soft kidney {ctx}")
    expect(ctx["soft_patterns"].get("liver") in ("實證熱證", "濕熱證"), f"soft liver {ctx}")
    expect(ctx["soft_patterns"].get("lung") == "虛證寒證", f"soft lung {ctx}")

    # BMI tiers same for M/F — escalating liver soft-caps.
    t24 = assess_profile_tcm_context(age=30, female=True, height_cm=160, weight_kg=62)
    # 62/(1.6^2)=24.2
    expect(t24["fatty_liver_tier"] == "overweight", f"≥24 tier {t24}")
    expect(t24["ceilings"].get("liver") == 6, f"≥24 liver≤6 {t24}")

    t27 = assess_profile_tcm_context(age=30, female=False, height_cm=170, weight_kg=80)
    # 80/(1.7^2)≈27.7
    expect(t27["bmi"] is not None and t27["bmi"] >= 27, f"bmi27 {t27}")
    expect(t27["fatty_liver_tier"] == "obese", f"≥27 tier {t27}")
    expect(t27["ceilings"].get("liver") == 5, f"≥27 liver≤5 {t27}")
    expect(t27["fatty_liver_high"] is True, "obese high flag")

    t30 = assess_profile_tcm_context(age=30, female=True, height_cm=160, weight_kg=80)
    # 80/(1.6^2)=31.25
    expect(t30["fatty_liver_tier"] == "severe", f"≥30 tier {t30}")
    expect(t30["ceilings"].get("liver") == 4, f"≥30 liver≤4 {t30}")
    expect(t30["fatty_liver_severe"] is True, "severe flag")
    expect("80–85%" in " ".join(t30["reasons"]), f"probability note {t30['reasons']}")

    prox = {
        "lean_ratio": 1.0,
        "near_healthy": True,
        "lean_count": 3,
        "vote_count": 3,
    }
    before = {
        "heart_score": 9,
        "liver_score": 9,
        "kidney_score": 9,
        "lung_score": 9,
        "stomach_score": 9,
        "spleen_score": 9,
    }
    after, meta = apply_healthy_proximity_boost(
        before,
        prox,
        conditions=["高血壓", "胃病"],
        profile_ctx=ctx,
    )
    expect(after["heart_score"] == 8, f"heart {after}")
    expect(after["kidney_score"] == 6, f"kidney menopause {after}")
    expect(after["liver_score"] == 6, f"liver BMI {after}")
    expect(after["lung_score"] == 7, f"lung menopause {after}")
    expect(after["stomach_score"] == 6, f"stomach GERD {after}")
    expect(max(after.values()) <= 8, f"not all-9 {after}")

    patterns = {
        "heart_pattern": "健康",
        "liver_pattern": "待觀察",
        "kidney_pattern": "健康",
        "lung_pattern": "待觀察",
        "stomach_pattern": "待觀察",
        "spleen_pattern": "健康",
    }
    overlays: dict[str, str | None] = {}
    soft = apply_profile_soft_patterns(
        patterns,
        overlays,
        scores=after,
        profile_ctx=ctx,
        female=False,
    )
    expect("kidney" in soft["applied"], f"soft kidney applied {soft}")
    expect(patterns["kidney_pattern"] == "虛證寒證", f"kidney pat {patterns}")
    expect(patterns["lung_pattern"] == "虛證寒證", f"lung pat {patterns}")
    # Liver soft: BMI 濕熱 wins over menopause 實熱 in soft_patterns update order
    # (BMI applied after menopause in assess → 濕熱證)
    expect(patterns["liver_pattern"] in ("濕熱證", "實證熱證"), f"liver pat {patterns}")
    # Score 7 heart stays without soft (no menopause soft for heart)
    expect(patterns["heart_pattern"] == "健康", f"heart unchanged {patterns}")

    # Extreme Lab sticker not overridden.
    patterns2 = {"kidney_pattern": "寒濕證", "liver_pattern": "待觀察"}
    overlays2: dict[str, str | None] = {}
    apply_profile_soft_patterns(
        patterns2,
        overlays2,
        scores={"kidney_score": 3, "liver_score": 6},
        profile_ctx=ctx,
    )
    expect(patterns2["kidney_pattern"] == "寒濕證", "extreme Lab kept")

    # Young healthy BMI: no menopause / fatty ceilings from profile.
    young = assess_profile_tcm_context(
        age=30, female=True, height_cm=160, weight_kg=50, conditions=[]
    )
    expect(young["menopause_band"] is False, "young not menopause")
    expect(young["fatty_liver_risk"] is False, f"BMI {young['bmi']} not risk")
    expect(young["profile_ceilings"] == {}, f"no profile caps {young}")

    print(
        f"OK profile-age-bmi male51 BMI{ctx['bmi']} "
        f"ceilings={ctx['ceilings']} soft={list(ctx['soft_patterns'])}"
    )


if __name__ == "__main__":
    main()
