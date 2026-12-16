"""Smoke: four UI-zone iHerb slots + /go/{slug}?lang= multi-locale redirect."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.affiliate import (  # noqa: E402
    IHERB_PLACEHOLDER,
    _FOUR_SLOT_SEED_ROWS,
    pick_affiliate_target_url,
    resolve_redirect_country,
    with_lang_query,
)


def _req(*, lang: str | None = None, accept: str | None = None) -> MagicMock:
    request = MagicMock()
    params: dict[str, str] = {}
    if lang is not None:
        params["lang"] = lang
    request.query_params = params
    headers: dict[str, str] = {}
    if accept is not None:
        headers["Accept-Language"] = accept
    request.headers = headers
    return request


def main() -> None:
    assert len(_FOUR_SLOT_SEED_ROWS) == 4
    slugs = [row[0] for row in _FOUR_SLOT_SEED_ROWS]
    assert slugs == [
        "slot-organ-advice",
        "slot-recipe-detail",
        "slot-after-meals",
        "slot-fitness",
    ]
    cats = {row[0]: row[4] for row in _FOUR_SLOT_SEED_ROWS}
    assert cats["slot-organ-advice"] == "diet"
    assert cats["slot-recipe-detail"] == "recipe"
    assert cats["slot-after-meals"] == "recipe_dest"
    assert cats["slot-fitness"] == "fitness"
    for row in _FOUR_SLOT_SEED_ROWS:
        for url in row[5:9]:
            assert url == IHERB_PLACEHOLDER, url

    link = {
        "url_tw": "https://www.iherb.com/?r=tw",
        "url_us": "https://www.iherb.com/?r=us",
        "url_jp": "https://www.iherb.com/?r=jp",
        "url_default": IHERB_PLACEHOLDER,
    }
    assert pick_affiliate_target_url(link, "TW").endswith("r=tw")
    assert pick_affiliate_target_url(link, "US").endswith("r=us")
    assert pick_affiliate_target_url(link, "JP").endswith("r=jp")
    assert pick_affiliate_target_url(link, "KR") == IHERB_PLACEHOLDER
    assert pick_affiliate_target_url(link, "DEFAULT") == IHERB_PLACEHOLDER

    assert resolve_redirect_country(_req(lang="zh")) == "TW"
    assert resolve_redirect_country(_req(lang="en")) == "US"
    assert resolve_redirect_country(_req(lang="ja")) == "JP"
    assert resolve_redirect_country(_req(lang="ko")) == "KR"
    assert resolve_redirect_country(_req(accept="ko-KR,ko;q=0.9")) == "KR"
    assert resolve_redirect_country(_req(accept="zh-TW,zh;q=0.9")) == "TW"

    assert with_lang_query("/go/slot-organ-advice", "zh") == "/go/slot-organ-advice?lang=zh"
    assert with_lang_query("/go/slot-after-meals?lat=1&lng=2", "en").endswith("lang=en")
    assert with_lang_query("/go/slot-fitness?lang=ja", "en") == "/go/slot-fitness?lang=ja"
    assert with_lang_query("/go/slot-recipe-detail", "xx") == "/go/slot-recipe-detail"

    print("ok affiliate four slots", ",".join(slugs))


if __name__ == "__main__":
    main()
