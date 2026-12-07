"""Smoke: meal nearby + recipe-dest affiliate carousel APIs + lat/lng go rewrite."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.affiliate import (  # noqa: E402
    apply_lat_lng_placeholders,
    list_affiliate_items,
    meal_related_affiliates,
    nearby_restaurant_affiliates,
    seed_demo_affiliate_rows,
    with_lat_lng_query,
)


def main() -> None:
    seed_demo_affiliate_rows()
    restaurants = list_affiliate_items("restaurant")
    dests = list_affiliate_items("recipe_dest")
    assert restaurants, "expected restaurant affiliate seeds"
    assert dests, "expected recipe_dest affiliate seeds"
    assert any(item["slug"] == "nearby-healthy-maps" for item in restaurants)

    nearby = nearby_restaurant_affiliates(lat=25.0330, lng=121.5654)
    assert nearby["geo"]["located"] is True
    assert nearby["affiliates"], "nearby feed empty"
    maps = next(item for item in nearby["affiliates"] if item["slug"] == "nearby-healthy-maps")
    assert "lat=25.033" in maps["go_url"] and "lng=121.565" in maps["go_url"]

    related = meal_related_affiliates(recipe_ids="")
    assert related["affiliates"], "recipe_dest fallback should still fill meal-related"
    assert all(item.get("go_url") for item in related["affiliates"])

    rewritten = apply_lat_lng_placeholders(
        "https://www.google.com/maps/search/healthy+restaurants/@{lat},{lng},14z",
        25.0,
        121.5,
    )
    assert "25.000000" in rewritten and "121.500000" in rewritten
    assert with_lat_lng_query("/go/nearby-healthy-maps", 1.0, 2.0).endswith("lat=1.000000&lng=2.000000")
    print("ok meal ad carousels", len(restaurants), len(dests), len(nearby["affiliates"]))


if __name__ == "__main__":
    main()
