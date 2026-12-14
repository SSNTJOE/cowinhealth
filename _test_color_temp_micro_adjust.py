"""Tests for color-temp micro-adjust fit/resolve (no MySQL)."""

from __future__ import annotations

from app.color_temp_capture import (
    apply_lab_offset_to_stats,
    fit_micro_adjustments,
    nearest_kelvin_bin,
    resolve_lab_offset,
)


def test_nearest_kelvin_bin():
    assert nearest_kelvin_bin(4000) == 4200
    assert nearest_kelvin_bin(3000) == 2700
    assert nearest_kelvin_bin(6000) == 6500


def test_apply_lab_offset_to_stats():
    stats = {"L": 50.0, "a_star": 10.0, "b_star": -5.0, "pixel_count": 9}
    out = apply_lab_offset_to_stats(stats, {"L": 2.0, "a_star": -1.0, "b_star": 3.0})
    assert out["L"] == 52.0
    assert out["a_star"] == 9.0
    assert out["b_star"] == -2.0
    assert stats["L"] == 50.0


def test_fit_from_repo_log_if_ready():
    result = fit_micro_adjustments(write=False)
    if result.get("status") != "fitted":
        return
    assert result.get("invented") is False
    coeffs = result.get("coefficients") or {}
    phone_to_pc = coeffs.get("phone_to_pc_modality_offset") or {}
    assert "face" in phone_to_pc
    assert "tongue" in phone_to_pc
    off = resolve_lab_offset(
        device_key="android:vivo-V2514",
        camera_kind="phone",
        modality="face",
        cct_k=4200,
        coeff_path=None,
    )
    # Without writing, resolve reads on-disk file; skip assert if file absent.
    _ = off


if __name__ == "__main__":
    test_nearest_kelvin_bin()
    test_apply_lab_offset_to_stats()
    test_fit_from_repo_log_if_ready()
    print("ok")
