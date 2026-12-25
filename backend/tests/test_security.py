from datetime import timedelta
from types import SimpleNamespace

import pytest
from jose import ExpiredSignatureError, JWTError
from starlette.requests import Request

from app.core.config import Settings
from app.core.request import client_ip, rate_limit_key
from app.core.security import (
    MAX_PASSWORD_LENGTH,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    validate_password,
    verify_password,
)
from app.main import validate_runtime_settings


def test_password_hash_round_trip():
    password_hash = hash_password("correct-horse-battery-staple")

    assert password_hash != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", password_hash)
    assert not verify_password("wrong-password", password_hash)
    assert not verify_password("anything", "not-a-valid-hash")


@pytest.mark.parametrize("password", ["too-short", "          "])
def test_password_policy_rejects_weak_values(password):
    with pytest.raises(ValueError):
        validate_password(password)


def test_password_policy_rejects_too_long():
    with pytest.raises(ValueError, match=str(MAX_PASSWORD_LENGTH)):
        validate_password("x" * (MAX_PASSWORD_LENGTH + 1))


def test_access_token_round_trip():
    password_hash = hash_password("correct-horse-battery-staple")
    token = create_access_token(42, "field_user", password_hash)

    payload = decode_access_token(token)
    assert payload["sub"] == "42"
    assert payload["role"] == "field_user"
    assert payload["type"] == "access"
    assert payload["pwd"]


def test_expired_access_token_is_rejected():
    password_hash = hash_password("correct-horse-battery-staple")
    token = create_access_token(42, "viewer", password_hash, expires_delta=timedelta(seconds=-1))

    with pytest.raises(ExpiredSignatureError):
        decode_access_token(token)


def test_tampered_access_token_is_rejected():
    password_hash = hash_password("correct-horse-battery-staple")
    token = create_access_token(42, "viewer", password_hash)
    header, payload, signature = token.split(".")
    tampered_signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    tampered = ".".join((header, payload, tampered_signature))

    with pytest.raises(JWTError):
        decode_access_token(tampered)


def test_refresh_token_hash_is_stable_and_not_raw():
    raw = "opaque-refresh-token"
    first = hash_refresh_token(raw)
    second = hash_refresh_token(raw)

    assert first == second
    assert raw not in first
    assert len(first) == 64


def test_bcrypt_fallback_verification():
    from passlib.hash import bcrypt

    legacy_hash = bcrypt.hash("correct-horse-battery-staple")

    assert verify_password("correct-horse-battery-staple", legacy_hash)
    assert not verify_password("wrong-password", legacy_hash)


def _request(peer: str, forwarded_for: str | None = None) -> Request:
    headers = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode()))
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": headers,
        "client": (peer, 12345),
        "server": ("testserver", 80),
    }
    return Request(scope)


def _with_trusted(monkeypatch, value: str) -> None:
    monkeypatch.setattr(
        "app.core.request.get_settings",
        lambda: SimpleNamespace(trusted_proxy_ips=value),
    )


def test_client_ip_ignores_forwarded_for_without_trusted_proxies(monkeypatch):
    _with_trusted(monkeypatch, "")

    assert client_ip(_request("203.0.113.7", "198.51.100.9")) == "203.0.113.7"


def test_client_ip_ignores_forwarded_for_from_untrusted_peer(monkeypatch):
    _with_trusted(monkeypatch, "10.0.0.0/8")

    assert client_ip(_request("203.0.113.7", "198.51.100.9")) == "203.0.113.7"


def test_client_ip_uses_forwarded_for_behind_trusted_proxy(monkeypatch):
    _with_trusted(monkeypatch, "10.0.0.0/8")

    assert client_ip(_request("10.1.2.3", "198.51.100.9")) == "198.51.100.9"


def test_client_ip_walks_through_trusted_proxy_chain(monkeypatch):
    _with_trusted(monkeypatch, "10.0.0.0/8")

    assert client_ip(_request("10.1.2.3", "203.0.113.7, 10.9.9.9")) == "203.0.113.7"
    assert client_ip(_request("10.1.2.3", "203.0.113.7, 198.51.100.9, 10.9.9.9")) == "198.51.100.9"


def test_client_ip_rejects_malformed_forwarded_for(monkeypatch):
    _with_trusted(monkeypatch, "10.0.0.0/8")

    assert client_ip(_request("10.1.2.3", "not-an-ip")) == "10.1.2.3"


def test_rate_limit_key_uses_resolved_client_ip(monkeypatch):
    _with_trusted(monkeypatch, "10.0.0.0/8")

    assert rate_limit_key(_request("10.1.2.3", "198.51.100.9")) == "198.51.100.9"


def test_runtime_rejects_multiple_workers():
    with pytest.raises(RuntimeError, match="multiple workers"):
        validate_runtime_settings(Settings(web_concurrency=2))


def test_runtime_allows_multiple_workers_with_redis_rate_limiter():
    validate_runtime_settings(
        Settings(
            web_concurrency=2,
            rate_limit_backend="redis",
            redis_url="redis://localhost:6379/0",
        )
    )


def test_runtime_requires_redis_url_for_redis_backend():
    with pytest.raises(RuntimeError, match="REDIS_URL"):
        validate_runtime_settings(Settings(rate_limit_backend="redis", redis_url=None))


def test_runtime_rejects_unknown_rate_limit_backend():
    with pytest.raises(RuntimeError, match="RATE_LIMIT_BACKEND"):
        validate_runtime_settings(Settings(rate_limit_backend="memcached"))


def test_runtime_rejects_invalid_trusted_proxy_entry():
    with pytest.raises(RuntimeError, match="TRUSTED_PROXY_IPS"):
        validate_runtime_settings(Settings(trusted_proxy_ips="not-an-ip"))


def test_runtime_accepts_cidr_and_single_ip_trusted_proxies():
    validate_runtime_settings(Settings(trusted_proxy_ips="10.0.0.0/8, 127.0.0.1"))
