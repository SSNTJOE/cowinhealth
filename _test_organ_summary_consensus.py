"""Smoke tests for face×tongue×coat organ-summary consensus + summary filters."""

from __future__ import annotations

from app.analysis import (
    apply_multi_source_organ_consensus,
    attach_face_organ_brief_when_empty,
    build_cross_checked_face_summary,
    build_cross_checked_tongue_lines,
    face_tongue_overlapping_organs,
    pattern_cold_heat_family,
    reconcile_organ_pattern_sources,
    strip_summary_tip_parens,
    symptom_organ_leans,
)


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def test_families() -> None:
    expect(pattern_cold_heat_family("實證熱證") == "heat", "heat family")
    expect(pattern_cold_heat_family("虛證寒證") == "cold", "cold family")
    expect(pattern_cold_heat_family("濕熱證") == "damp_heat", "damp heat")
    expect(pattern_cold_heat_family("健康") == "none", "healthy none")


def test_agree_boost() -> None:
    r = reconcile_organ_pattern_sources(
        face_label="實證熱證",
        body_label="虛證熱證",
        coat_label="健康",
        organ_key="lung",
        conditions=[],
        symptom_lean=None,
    )
    expect(r["status"] == "agree", f"agree status got {r}")
    expect("熱" in r["label"], f"keep heat got {r}")
    expect("面舌相符" in r["note"], f"agree note got {r}")


def test_conflict_softens_without_symptoms() -> None:
    r = reconcile_organ_pattern_sources(
        face_label="實證寒證",
        body_label="實證熱證",
        coat_label="",
        organ_key="heart",
        conditions=[],
        symptom_lean=None,
    )
    expect(r["status"] == "conflict", f"conflict status got {r}")
    expect(r["label"] == "待觀察", f"softened to watch got {r}")


def test_conflict_resolved_by_symptoms() -> None:
    r = reconcile_organ_pattern_sources(
        face_label="實證寒證",
        body_label="實證熱證",
        coat_label="",
        organ_key="kidney",
        conditions=["腎臟病"],
        symptom_lean="虛證寒證",
    )
    expect(r["status"] == "conflict_resolved", f"resolved got {r}")
    expect("寒" in r["label"], f"prefer cold lean got {r}")


def test_symptom_leans() -> None:
    leans = symptom_organ_leans("腰酸怕冷", "夜尿")
    expect("kidney" in leans, f"kidney lean got {leans}")
    expect("寒" in leans["kidney"], f"kidney cold got {leans}")


def test_overlap_雷同() -> None:
    overlap = face_tongue_overlapping_organs(
        {"lung": "實證熱證", "stomach": "實證熱證"},
        {"lung": "虛證熱證"},
        {"stomach": "濕熱證"},
    )
    expect(overlap == {"lung", "stomach"}, f"shared heat organs got {overlap}")

    no_overlap = face_tongue_overlapping_organs(
        {"lung": "實證熱證"},
        {"stomach": "實證熱證"},
        {},
    )
    expect(no_overlap == set(), f"different organs not 雷同 got {no_overlap}")

    conflict = face_tongue_overlapping_organs(
        {"heart": "實證寒證"},
        {"heart": "實證熱證"},
        {},
    )
    expect(conflict == set(), f"heat↔cold not 雷同 got {conflict}")


def test_strip_summary_tip_parens() -> None:
    expect(
        strip_summary_tip_parens("偏紅／胃腸實熱（與臉色不一致，暫待觀察）")
        == "偏紅／胃腸實熱",
        "strip face-mismatch tip",
    )
    expect(
        strip_summary_tip_parens("肺實熱（與特殊疾病相符）") == "肺實熱",
        "strip disease tip",
    )
    expect(
        strip_summary_tip_parens("肺實熱、胃實熱（面舌相符）") == "肺實熱、胃實熱",
        "strip agree tip",
    )
    expect(
        strip_summary_tip_parens("偏紅 (與臉色不一致, 暫時觀察)") == "偏紅",
        "strip ascii/variant tip",
    )
    expect(
        attach_face_organ_brief_when_empty("未見明顯偏色", "肺實熱、腸胃實熱")
        == "肺實熱、腸胃實熱",
        "empty bias gets face organ brief",
    )
    expect(
        attach_face_organ_brief_when_empty("肺實熱、胃實熱", "心實寒") == "肺實熱、胃實熱",
        "non-empty core keeps 雷同 organs",
    )
    expect(
        attach_face_organ_brief_when_empty("未見明顯偏色", "未見明顯偏色") == "未見明顯偏色",
        "no brief when source also empty",
    )


def test_face_tongue_summary_lines() -> None:
    consensus = {
        "organs": {
            "lung": {"status": "agree", "short": "實熱", "label": "實證熱證", "note": "肺實熱（面舌相符）"},
            "stomach": {"status": "agree", "short": "實熱", "label": "實證熱證", "note": ""},
            "heart": {"status": "single", "short": "實寒", "label": "實證寒證", "note": ""},
        }
    }
    face = build_cross_checked_face_summary(
        "肺實熱、腸胃實熱、心實寒",
        face_patterns={"lung": "實證熱證", "stomach": "實證熱證", "heart": "實證寒證"},
        body_patterns={"lung": "實證熱證", "stomach": "實證熱證"},
        coat_patterns={},
        consensus=consensus,
    )
    expect("肺" in face and "胃" in face, f"雷同 organs in face got {face}")
    expect("心" not in face, f"face-only heart omitted from summary got {face}")
    expect("面舌相符" not in face, f"no tip paren on face summary got {face}")

    # No shared organs → no primary 雷同 organ claims; still state the face organ list.
    face_no = build_cross_checked_face_summary(
        "肺實熱、腸胃實熱",
        face_patterns={"lung": "實證熱證", "stomach": "實證熱證"},
        body_patterns={"heart": "實證熱證"},
        coat_patterns={},
        consensus={"organs": {"lung": {"status": "single", "short": "實熱"}}},
        face_organ_brief="肺實熱、腸胃實熱",
    )
    expect(face_no == "肺實熱、腸胃實熱", f"empty bias still has face organ list got {face_no}")
    expect("未見明顯偏色" not in face_no and "臉色簡結" not in face_no, f"no empty-bias prefix got {face_no}")
    expect("面舌相符" not in face_no and "與臉色" not in face_no, f"no tip tags got {face_no}")
    from app.analysis import public_face_statement

    expect(
        public_face_statement("未見明顯偏色；臉色簡結：子宮實寒、胃實熱、腸胃實熱、心虛熱、肺虛熱、小腸虛寒")
        == "子宮實寒、胃實熱、腸胃實熱、心虛熱、肺虛熱、小腸虛寒",
        "stored empty-bias summary rewrites to organ list",
    )

    conflict_face = build_cross_checked_face_summary(
        "全臉實寒",
        face_patterns={"heart": "實證寒證"},
        body_patterns={"heart": "實證熱證"},
        coat_patterns={},
        consensus={"organs": {}},
    )
    expect("暫待觀察" in conflict_face, f"face conflict got {conflict_face}")

    body, coat = build_cross_checked_tongue_lines(
        body_text="偏紅／胃腸實熱（與臉色相符）",
        coat_text="黃苔（與特殊疾病相符）",
        face_patterns={"stomach": "實證熱證"},
        body_patterns={"stomach": "實證熱證"},
        coat_patterns={"stomach": "濕熱證"},
    )
    expect("胃" in body or "腸" in body, f"overlapping tongue organ kept got {body}")
    expect("與臉色" not in body, f"no face-tip on tongue body got {body}")
    expect("與特殊疾病" not in coat, f"no disease-tip on coat got {coat}")

    body_miss, _coat_miss = build_cross_checked_tongue_lines(
        body_text="偏紅／肺實熱",
        coat_text="黃苔",
        face_patterns={"stomach": "實證熱證"},
        body_patterns={"lung": "實證熱證"},
        coat_patterns={},
    )
    expect("肺" not in body_miss, f"non-overlap organ stripped from tongue got {body_miss}")
    expect("偏紅" in body_miss, f"color token kept got {body_miss}")


def test_apply_consensus_overwrites_conflict() -> None:
    patterns = {
        "heart_pattern": "實證寒證",
        "lung_pattern": "實證熱證",
        "kidney_pattern": "虛證寒證",
    }
    overlays: dict[str, str | None] = {"heart": "strong-cold.png", "lung": "strong-hot.png"}
    scores = {
        "heart_score": 4,
        "lung_score": 4,
        "kidney_score": 3,
        "spleen_score": 8,
        "stomach_score": 8,
        "liver_score": 8,
        "gallbladder_score": 8,
        "large_intestine_score": 8,
        "small_intestine_score": 8,
        "bladder_score": 8,
    }
    # No symptoms → pure face/tongue conflict softens to 待觀察.
    meta = apply_multi_source_organ_consensus(
        patterns,
        overlays,
        face_patterns={"heart": "實證寒證", "lung": "實證熱證", "kidney": "虛證寒證"},
        body_patterns={"heart": "實證熱證", "lung": "實證熱證", "kidney": "虛證寒證"},
        coat_patterns={},
        conditions=[],
        symptoms="",
        discomfort="",
        female=False,
        scores=scores,
    )
    expect(patterns["heart_pattern"] == "待觀察", f"heart conflict → watch got {patterns}")
    expect(overlays.get("heart") is None, "heart overlay cleared")
    expect("熱" in patterns["lung_pattern"], f"lung agree heat got {patterns}")
    expect("寒" in patterns["kidney_pattern"], f"kidney agree cold got {patterns}")
    expect(patterns.get("spleen_pattern") == "健康", "healthy stays")
    expect(meta["organs"]["lung"]["status"] == "agree", f"lung meta {meta['organs'].get('lung')}")

    # With 今日感覺 cold + 腎臟病, kidney conflict would resolve toward cold.
    patterns2 = {"kidney_pattern": "實證熱證"}
    overlays2: dict[str, str | None] = {"kidney": "strong-hot.png"}
    scores2 = {**scores, "kidney_score": 3, "heart_score": 8, "lung_score": 8}
    apply_multi_source_organ_consensus(
        patterns2,
        overlays2,
        face_patterns={"kidney": "實證熱證"},
        body_patterns={"kidney": "虛證寒證"},
        coat_patterns={},
        conditions=["腎臟病"],
        symptoms="腰酸怕冷",
        discomfort="夜尿",
        female=False,
        scores=scores2,
    )
    expect("寒" in patterns2["kidney_pattern"], f"kidney resolved cold got {patterns2}")


if __name__ == "__main__":
    test_families()
    test_agree_boost()
    test_conflict_softens_without_symptoms()
    test_conflict_resolved_by_symptoms()
    test_symptom_leans()
    test_overlap_雷同()
    test_strip_summary_tip_parens()
    test_face_tongue_summary_lines()
    test_apply_consensus_overwrites_conflict()
    print("ok")
