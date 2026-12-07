"""Smoke: meal recipe method links reuse diet hard-exclude builders."""
from __future__ import annotations

from app.advice import (
    allergy_excludes,
    condition_excludes,
    google_recipe_method_url,
    recipe_method_search_query,
)
from app.recipes import allergy_exclude_tokens, condition_ban_tokens


def main() -> None:
    allergies = ["花生"]
    conditions = ["痛風"]
    name = "薑棗茶"

    # Hard-token sources from PR #11 must appear in method query / URL.
    allergy_tokens = allergy_exclude_tokens(allergies)
    condition_tokens = condition_ban_tokens(conditions)
    assert allergy_tokens, allergy_tokens
    assert condition_tokens, condition_tokens

    query = recipe_method_search_query(name, conditions, allergies)
    url = google_recipe_method_url(query)
    assert name in query, query
    assert "做法" in query, query
    assert "痛風" in query, query
    assert any(tok in query for tok in ("花生", "-花生")), query
    # Exclude builders must be the same helpers diet article/video use.
    soft_allergy = allergy_excludes(allergies)
    soft_condition = condition_excludes(conditions)
    assert soft_allergy, soft_allergy
    assert soft_condition, soft_condition
    assert any(tok in query for tok in soft_allergy), (query, soft_allergy)
    assert any(tok in query for tok in soft_condition), (query, soft_condition)
    assert url.startswith("https://www.google.com/search?q="), url
    assert "gemini" not in url.lower() and "copilot" not in url.lower()

    empty = recipe_method_search_query("", conditions, allergies)
    assert "做法" in empty, empty

    print("ok", f"query={query!r}", f"url_len={len(url)}")


if __name__ == "__main__":
    main()
