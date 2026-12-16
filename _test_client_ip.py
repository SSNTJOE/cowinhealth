"""Unit tests for Cloudflare/Railway-aware client_ip rate-limit key."""

from __future__ import annotations

from starlette.requests import Request

from app.security import client_ip


def _request(
    *,
    headers: dict[str, str] | None = None,
    client_host: str | None = "100.64.1.2",
) -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": "/api/captcha",
        "raw_path": b"/api/captcha",
        "query_string": b"",
        "headers": [
            (k.lower().encode("latin-1"), v.encode("latin-1"))
            for k, v in (headers or {}).items()
        ],
        "client": (client_host, 443) if client_host else None,
        "server": ("healthing.example", 443),
    }
    return Request(scope)


def test_prefers_cf_connecting_ip():
    req = _request(
        headers={
            "CF-Connecting-IP": "203.0.113.9",
            "X-Forwarded-For": "198.51.100.1, 100.64.1.2",
        }
    )
    assert client_ip(req) == "203.0.113.9"


def test_falls_back_to_first_xff():
    req = _request(headers={"X-Forwarded-For": "198.51.100.7, 100.64.1.2"})
    assert client_ip(req) == "198.51.100.7"


def test_falls_back_to_client_host():
    req = _request(headers={}, client_host="100.64.9.9")
    assert client_ip(req) == "100.64.9.9"


def test_rejects_garbage_header_tokens():
    req = _request(
        headers={
            "CF-Connecting-IP": "not an ip",
            "X-Forwarded-For": "also bad, 198.51.100.2",
        },
        client_host="127.0.0.1",
    )
    # first XFF hop rejected; client.host used (second hop not scanned — leftmost only)
    assert client_ip(req) == "127.0.0.1"


def test_ipv6_cf_ok():
    req = _request(headers={"CF-Connecting-IP": "2001:db8::1"})
    assert client_ip(req) == "2001:db8::1"


if __name__ == "__main__":
    test_prefers_cf_connecting_ip()
    test_falls_back_to_first_xff()
    test_falls_back_to_client_host()
    test_rejects_garbage_header_tokens()
    test_ipv6_cf_ok()
    print("ok")
