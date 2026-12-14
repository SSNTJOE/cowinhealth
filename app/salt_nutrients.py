"""Teaching model for table salt (食鹽) sodium and iodine.

Prefs (2026-12-12):
  1 g salt = 400 mg sodium
  1 g salt = 20–33 µg iodine → mid 26.5 µg/g

Do not use the older ~45 µg I/g (4500 µg/100 g) iodized-salt table value;
it overstated daily cumulative iodine when recipes list 8–16 g salt per serving.

Teaching salt portion: default / cap ~3 g per dish (was often 8–16 g in
auto-filled recipes). Even at 26.5 µg I/g, 10–16 g salt alone exceeds RDA.

Teaching kelp portion: cap ~5 g per dish (catalog had 23–55 g 海帶/昆布;
at 24000 µg I/100 g that alone is thousands of µg).
"""

from __future__ import annotations

# Sodium: 400 mg per gram salt → 40 g Na per 100 g salt (NaCl ≈ 39.3% Na; teaching round).
SALT_SODIUM_MG_PER_G = 400.0
SALT_SODIUM_G_PER_100G = SALT_SODIUM_MG_PER_G / 10.0  # 40.0

# Iodine mid of 20–33 µg/g.
SALT_IODINE_UG_PER_G_LOW = 20.0
SALT_IODINE_UG_PER_G_HIGH = 33.0
SALT_IODINE_UG_PER_G = 26.5
SALT_IODINE_UG_PER_100G = SALT_IODINE_UG_PER_G * 100.0  # 2650.0
SALT_IODINE_G_PER_100G = SALT_IODINE_UG_PER_100G / 1_000_000.0  # 0.00265

# Legacy fill-table value (µg I per 100 g) used before this model.
LEGACY_SALT_IODINE_UG_PER_100G = 4500.0
LEGACY_SALT_IODINE_UG_PER_G = LEGACY_SALT_IODINE_UG_PER_100G / 100.0  # 45.0

# Teaching portion caps (grams per dish).
SALT_CAP_G = 3.0
KELP_CAP_G = 5.0

SALT_FOOD_NAMES = frozenset({"食鹽", "鹽", "鹽巴"})
KELP_FOOD_NAMES = frozenset({"海帶", "昆布"})

SALT_ELEMENT_BLURB = (
    "vitamins none, enzymes none significant, fiber none, "
    "other sodium chloride "
    f"Na {SALT_SODIUM_MG_PER_G:g}mg/g salt; "
    f"iodine ~{SALT_IODINE_UG_PER_G:g}ug/g "
    f"({SALT_IODINE_UG_PER_G_LOW:g}-{SALT_IODINE_UG_PER_G_HIGH:g})"
)


def salt_iodine_ug(grams: float) -> float:
    return float(grams) * SALT_IODINE_UG_PER_G


def salt_sodium_mg(grams: float) -> float:
    return float(grams) * SALT_SODIUM_MG_PER_G


def iodine_delta_g_vs_legacy(salt_grams: float) -> float:
    """Change in iodine grams when replacing legacy 45 µg/g with mid 26.5 µg/g."""
    delta_ug = float(salt_grams) * (SALT_IODINE_UG_PER_G - LEGACY_SALT_IODINE_UG_PER_G)
    return delta_ug / 1_000_000.0
