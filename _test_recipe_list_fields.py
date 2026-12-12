"""fields=list slim payload + pick-cache reuse."""

from app.recipes import filter_recipes, invalidate_recipe_cache


def test_list_fields_are_slim():
    invalidate_recipe_cache()
    full = filter_recipes(country="Taiwan", lang="zh", limit=500, fields="full")
    slim = filter_recipes(country="Taiwan", lang="zh", limit=500, fields="list")
    assert slim["fields"] == "list"
    assert slim["total"] == full["total"]
    assert slim["count"] == full["count"]
    assert slim["recipes"], "expected Taiwan recipes"
    row = slim["recipes"][0]
    assert "id" in row and "name" in row
    assert row.get("fields") == "list"
    assert "recipe" not in row
    assert "nutrient" not in row
    assert "method" not in row


def test_list_then_full_reuses_pick_cache():
    invalidate_recipe_cache()
    slim = filter_recipes(country="Taiwan", lang="zh", limit=500, fields="list")
    full = filter_recipes(country="Taiwan", lang="zh", limit=500, fields="full")
    assert {r["id"] for r in slim["recipes"]} == {r["id"] for r in full["recipes"]}
    assert full["recipes"][0].get("recipe") is not None or full["recipes"][0].get("method") is not None


if __name__ == "__main__":
    test_list_fields_are_slim()
    test_list_then_full_reuses_pick_cache()
    print("ok")
