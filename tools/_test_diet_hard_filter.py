"""Smoke: diet article/video hard filter reuses recipe_excluded path."""
from __future__ import annotations

from app.advice import (
    build_advice,
    diet_article_search_query,
    diet_video_search_query,
)
from app.recipes import (
    allergy_exclude_tokens,
    condition_ban_tokens,
    recipe_blocked_by_health,
    recipe_excluded,
    search_diet_safe_recipes,
)


def main() -> None:
    allergies = ["花生"]
    conditions = ["痛風"]
    allergy_tokens = allergy_exclude_tokens(allergies)
    condition_tokens = condition_ban_tokens(conditions)

    # Soft Google queries now include allergens on BOTH article and video paths.
    article_q = diet_article_search_query(["脾虛寒"], conditions, allergies)
    video_q = diet_video_search_query(["脾虛寒"], conditions, allergies)
    assert "花生" in article_q or "-花生" in article_q, article_q
    assert "花生" in video_q or "-花生" in video_q, video_q
    assert "痛風" in article_q and "痛風" in video_q

    safe = search_diet_safe_recipes(
        ["清淡", "健脾"],
        allergies=allergies,
        conditions=conditions,
        limit=20,
    )
    for row in safe:
        assert not recipe_excluded(row, allergy_tokens, condition_tokens, [], None)
        assert not recipe_blocked_by_health(
            row, allergies=allergies, conditions=conditions, by_body=False
        )
        allergens = row.get("allergens") or ""
        assert "花生" not in allergens, row.get("name")

    advice = build_advice(
        ["脾虛寒"],
        "疲倦",
        "",
        conditions=conditions,
        allergies=allergies,
    )
    assert "diet_recipes" in advice
    for row in advice["diet_recipes"]:
        assert not recipe_blocked_by_health(
            row, allergies=allergies, conditions=conditions, by_body=False
        )

    # Explicit allergen hit must hard-block.
    fake = {"allergens": "花生、牛奶", "ban": "", "recipe": "花生醬", "benefit": ""}
    assert recipe_blocked_by_health(
        fake, allergies=allergies, conditions=conditions, by_body=False
    )
    print(
        "ok",
        f"safe={len(safe)}",
        f"advice_recipes={len(advice['diet_recipes'])}",
        f"article={article_q!r}",
        f"video={video_q!r}",
    )


if __name__ == "__main__":
    main()
