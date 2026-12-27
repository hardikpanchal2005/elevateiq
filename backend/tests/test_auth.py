import base64
import hashlib
import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.core import database
from backend.app.models.user import User


_SECRET_KEY = "test-only-secret-key-with-at-least-32-chars"
_VITE_ORIGIN = "http://localhost:5173"


def _token(expired: bool = False) -> str:
    def encode(value: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(
            json.dumps(value, separators=(",", ":")).encode()
        ).rstrip(b"=").decode()

    header = encode({"alg": "HS256", "typ": "JWT"})
    expiration = int(time.time()) + (-60 if expired else 3600)
    payload = encode(
        {
            "sub": "00000000-0000-0000-0000-000000000000",
            "exp": expiration,
        }
    )
    signing_input = f"{header}.{payload}".encode()
    signature = hmac.new(_SECRET_KEY.encode(), signing_input, hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    return f"{header}.{payload}.{encoded_signature}"


def _tampered_token() -> str:
    header, payload, signature = _token().split(".")
    tampered_signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    return f"{header}.{payload}.{tampered_signature}"


def _register(client: TestClient, email: str = "owner@example.com") -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "secure-password"},
        headers={"Origin": _VITE_ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def test_register_sets_secure_cookie_and_me_returns_user(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "secure-password"},
        headers={"Origin": _VITE_ORIGIN},
    )
    user = response.json()

    assert response.status_code == 201
    assert user["email"] == "owner@example.com"
    assert "password_hash" not in user
    cookie = client.cookies.get("access_token")
    assert cookie
    set_cookie = response.headers["set-cookie"].casefold()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert client.get("/api/auth/me").json() == user
    with database.engine.connect() as connection:
        password_hash = connection.execute(select(User.password_hash)).scalar_one()
    assert password_hash.startswith("$argon2id$")


def test_register_rejects_duplicate_email_case_insensitively(client):
    _register(client)

    duplicate = client.post(
        "/api/auth/register",
        json={"email": "OWNER@example.com", "password": "secure-password"},
        headers={"Origin": _VITE_ORIGIN},
    )

    assert duplicate.status_code == 409


def test_register_rejects_short_password(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "short"},
        headers={"Origin": _VITE_ORIGIN},
    )

    assert response.status_code == 422
    assert "input" not in response.json()["detail"][0]


def test_login_returns_same_error_for_unknown_email_and_wrong_password(client):
    _register(client)
    headers = {"Origin": _VITE_ORIGIN}

    wrong_password = client.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "wrong-password"},
        headers=headers,
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "missing@example.com", "password": "wrong-password"},
        headers=headers,
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_login_sets_cookie_and_logout_clears_it(client):
    _register(client)
    client.cookies.clear()

    login = client.post(
        "/api/auth/login",
        json={"email": "owner@example.com", "password": "secure-password"},
        headers={"Origin": _VITE_ORIGIN},
    )

    assert login.status_code == 200
    assert client.cookies.get("access_token")
    logout = client.post("/api/auth/logout", headers={"Origin": _VITE_ORIGIN})
    assert logout.status_code == 204
    assert client.cookies.get("access_token") is None


@pytest.mark.parametrize("token", ["not-a-jwt", _token(expired=True), _tampered_token()])
def test_me_rejects_tampered_or_expired_token(client, token):
    client.cookies.set("access_token", token)

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_requires_authentication(client):
    assert client.get("/api/auth/me").status_code == 401


def test_state_changing_request_rejects_untrusted_origin(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "secure-password"},
        headers={"Origin": "https://attacker.example"},
    )

    assert response.status_code == 403


def test_state_changing_request_requires_origin(client):
    client.headers.pop("Origin", None)
    response = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "secure-password"},
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Untrusted Origin"}


@pytest.mark.parametrize("client", [{"origin": "https://frontend.example"}], indirect=True)
def test_state_changing_request_allows_configured_vite_origin(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "secure-password"},
        headers={"Origin": "https://frontend.example"},
    )

    assert response.status_code == 201


@pytest.mark.parametrize("client", [{"environment": "production"}], indirect=True)
def test_auth_cookie_is_secure_in_production(client):
    response = client.post(
        "/api/auth/register",
        json={"email": "owner@example.com", "password": "secure-password"},
        headers={"Origin": _VITE_ORIGIN},
    )

    assert response.status_code == 201
    assert "secure" in response.headers["set-cookie"].casefold()


@pytest.mark.parametrize("path", ["/api/auth/register", "/api/auth/login"])
def test_auth_endpoints_are_rate_limited(client, path):
    payload = {"email": "owner@example.com", "password": "secure-password"}
    statuses = [
        client.post(path, json=payload, headers={"Origin": _VITE_ORIGIN}).status_code
        for _ in range(6)
    ]

    assert all(status != 429 for status in statuses[:5])
    assert statuses[5] == 429


def test_preview_generation_is_rate_limited(client):
    _register(client)
    project_id = "00000000-0000-0000-0000-000000000000"
    design_id = "00000000-0000-0000-0000-000000000000"
    url = f"/api/projects/{project_id}/designs/{design_id}/preview"

    statuses = [
        client.post(url, headers={"Origin": _VITE_ORIGIN}).status_code
        for _ in range(6)
    ]

    assert statuses[:5] == [404] * 5
    assert statuses[5] == 429
