"""Smoke tests for face×tongue×coat organ-summary consensus."""

from __future__ import annotations

from app.analysis import (
    apply_multi_source_organ_consensus,
    build_cross_checked_face_summary,
    build_cross_checked_tongue_lines,
    pattern_cold_heat_family,
    reconcile_organ_pattern_sources,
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


def test_face_tongue_summary_lines() -> None:
    consensus = {
        "organs": {
            "lung": {"status": "agree", "short": "實熱", "label": "實證熱證", "note": "肺實熱（面舌相符）"},
            "stomach": {"status": "agree", "short": "實熱", "label": "實證熱證", "note": ""},
        }
    }
    face = build_cross_checked_face_summary(
        "肺實熱、腸胃實熱",
        face_patterns={"lung": "實證熱證", "stomach": "實證熱證"},
        body_patterns={"lung": "實證熱證", "stomach": "實證熱證"},
        coat_patterns={},
        consensus=consensus,
    )
    expect("面舌相符" in face, f"face agree tag got {face}")

    conflict_face = build_cross_checked_face_summary(
        "全臉實寒",
        face_patterns={"heart": "實證寒證"},
        body_patterns={"heart": "實證熱證"},
        coat_patterns={},
        consensus={"organs": {}},
    )
    expect("暫待觀察" in conflict_face, f"face conflict got {conflict_face}")

    body, coat = build_cross_checked_tongue_lines(
        body_text="偏紅／胃腸實熱",
        coat_text="黃苔",
        face_patterns={"stomach": "實證熱證"},
        body_patterns={"stomach": "實證熱證"},
        coat_patterns={"stomach": "濕熱證"},
    )
    expect("與臉色相符" in body, f"tongue body agree got {body}")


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
    test_face_tongue_summary_lines()
    test_apply_consensus_overwrites_conflict()
    print("ok")
