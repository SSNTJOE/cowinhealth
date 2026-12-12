"""Cold/heat stickers only on large Lab/judgment deviation; mild near-healthy stays healthy."""
from __future__ import annotations

from app.analysis import (
    HEALTHY_SCORE_MIN,
    NORMAL_DELTA_E,
    PATTERN_SCORE_MAX,
    TENDENCY_DELTA_E,
    classify_tongue_bianzheng,
    delta_e_ref_health_score,
    make_face_block,
)
from app.syndrome import organ_patterns_from_color_blocks


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def main() -> None:
    expect(NORMAL_DELTA_E >= 8.0, f"widened normal band got {NORMAL_DELTA_E}")
    expect(TENDENCY_DELTA_E >= 15.0, f"widened tendency band got {TENDENCY_DELTA_E}")

    # Mid Lab drift (former sticker edge ~12) stays 待觀察 — no 實熱.
    mid = delta_e_ref_health_score(12.1, severe_gate=True)
    expect(mid > PATTERN_SCORE_MAX, f"ΔE 12.1 must be mid-band got {mid}")
    expect(mid < HEALTHY_SCORE_MIN, f"ΔE 12.1 not full healthy got {mid}")

    healthy = delta_e_ref_health_score(7.5, severe_gate=True)
    expect(healthy >= HEALTHY_SCORE_MIN, f"ΔE 7.5 healthy got {healthy}")

    extreme = delta_e_ref_health_score(18.0, severe_gate=True)
    expect(extreme <= PATTERN_SCORE_MAX, f"ΔE 18 extreme got {extreme}")

    # organ_patterns_from_color_blocks: mid health never keeps cold/heat.
    patterns = organ_patterns_from_color_blocks(
        [
            {
                "organs": ["lung", "liver"],
                "health_score": 6,
                "api_pattern": "實證熱證",
            },
            {
                "organs": ["heart"],
                "health_score": 9,
                "api_pattern": "虛證寒證",
            },
            {
                "organs": ["kidney"],
                "health_score": 3,
                "api_pattern": "虛證寒證",
            },
        ]
    )
    expect(patterns["lung"] == "待觀察", f"mid lung got {patterns}")
    expect(patterns["liver"] == "待觀察", f"mid liver got {patterns}")
    expect(patterns["heart"] == "健康", f"healthy heart got {patterns}")
    expect(patterns["kidney"] == "虛證寒證", f"extreme kidney got {patterns}")

    # Tongue bianzheng 正常 → healthy api + soft body/coat health even under severe_gate.
    bz = classify_tongue_bianzheng(
        {"L": 49.6, "a_star": 18.7, "b_star": -7.5, "pixel_count": 200},
        {"L": 92.6, "a_star": 3.9, "b_star": -9.2, "pixel_count": 200},
        coating_ratio=0.35,
        severe_gate=True,
    )
    expect(bz["label"] == "正常", f"near-pink tongue label got {bz}")
    expect(bz["api_pattern"] == "健康", f"api got {bz['api_pattern']}")
    # Soft mid-high floor (7), not full childlike 8–10.
    expect(bz["body_health"] >= 7, f"body_health got {bz['body_health']}")
    expect(bz["coat_health"] >= 7, f"coat_health got {bz['coat_health']}")
    expect(bz["overlay"] is None, "no cold/heat overlay on normal")

    # Mild ischemic (da≈-6) must NOT mint 虛寒 anymore.
    mild = classify_tongue_bianzheng(
        {"L": 56.0, "a_star": 17.0, "b_star": 10.0, "pixel_count": 200},
        {"L": 72.0, "a_star": 4.0, "b_star": 8.0, "pixel_count": 200},
        coating_ratio=0.40,
        severe_gate=False,
    )
    expect(mild["label"] == "正常", f"mild ischemic stays normal got {mild}")

    # Face mid ΔE block → 待觀察 api, no overlay sticker.
    stats = {"L": 70.0, "a_star": 7.5, "b_star": -8.0}
    # Force a mid-band delta by using a far ref while keeping normal class via nearest.
    # make_face_block vs FACE_NORMAL with slight shift:
    shifted = {"L": 62.0, "a_star": 14.0, "b_star": -2.0}
    block = make_face_block("cheek", shifted, ["lung"], severe_gate=True, tissue="face")
    if block["health_score"] > PATTERN_SCORE_MAX:
        expect(
            block["api_pattern"] in ("健康", "待觀察"),
            f"non-extreme face api got {block}",
        )
        expect(block["overlay"] is None, f"no sticker mid face got {block}")

    print(
        f"OK cold-heat-large-deviation "
        f"bands {NORMAL_DELTA_E}/{TENDENCY_DELTA_E} "
        f"mid12.1→{mid} healthy7.5→{healthy} extreme18→{extreme}"
    )


if __name__ == "__main__":
    main()
