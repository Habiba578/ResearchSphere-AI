
"""Authentication and public-demo security tests."""

import pytest
from fastapi.testclient import TestClient

from research_system.api import create_app
from research_system.auth import COOKIE_NAME


TEST_PASSWORD = "test-demo-password"
TEST_SECRET = "test-only-secret-key-at-least-32-characters"
TEST_ORIGIN = "http://testserver"


@pytest.fixture()
def secure_client(service, monkeypatch):
    """Create a client with authentication enabled."""
    monkeypatch.setenv("DEMO_AUTH_ENABLED", "true")
    monkeypatch.setenv("DEMO_PASSWORD", TEST_PASSWORD)
    monkeypatch.setenv("DEMO_AUTH_SECRET", TEST_SECRET)
    monkeypatch.setenv("DEMO_ALLOWED_ORIGINS", TEST_ORIGIN)
    monkeypatch.setenv("DEMO_COOKIE_SECURE", "false")

    from research_system.api import _login_attempts, _login_attempts_lock

    with _login_attempts_lock:
        _login_attempts.clear()

    app = create_app(service)
    return TestClient(app)


def test_health_remains_public(secure_client):
    response = secure_client.get("/api/health")

    assert response.status_code == 200


def test_login_with_correct_password(secure_client):
    response = secure_client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": TEST_ORIGIN},
    )

    assert response.status_code == 200
    assert response.json()["authenticated"] is True
    assert COOKIE_NAME in response.cookies

    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie


def test_login_rejects_wrong_password(secure_client):
    response = secure_client.post(
        "/api/auth/login",
        json={"password": "incorrect-password"},
        headers={"Origin": TEST_ORIGIN},
    )

    assert response.status_code == 401


def test_login_rejects_missing_origin(secure_client):
    response = secure_client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
    )

    assert response.status_code == 403


def test_login_rejects_untrusted_origin(secure_client):
    response = secure_client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403


def test_session_is_unauthenticated_without_cookie(secure_client):
    response = secure_client.get("/api/auth/session")

    assert response.status_code == 200
    assert response.json()["authenticated"] is False


def test_research_requires_login(secure_client):
    response = secure_client.post(
        "/api/research",
        json={"topic": "AI in education"},
        headers={"Origin": TEST_ORIGIN},
    )

    assert response.status_code == 401


def test_history_requires_login(secure_client):
    response = secure_client.get("/api/history")

    assert response.status_code == 401


def test_valid_login_allows_history_access(secure_client):
    client = secure_client

    login_response = client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": TEST_ORIGIN},
    )

    assert login_response.status_code == 200

    history_response = client.get("/api/history")

    assert history_response.status_code == 200


def test_logout_clears_session(secure_client):
    client = secure_client

    login_response = client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": TEST_ORIGIN},
    )

    assert login_response.status_code == 200
    assert client.get("/api/auth/session").json()["authenticated"] is True

    logout_response = client.post(
        "/api/auth/logout",
        headers={"Origin": TEST_ORIGIN},
    )

    assert logout_response.status_code == 200
    assert logout_response.json()["authenticated"] is False
    assert client.get("/api/auth/session").json()["authenticated"] is False


def test_authenticated_post_rejects_untrusted_origin(secure_client):
    client = secure_client

    login_response = client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": TEST_ORIGIN},
    )

    assert login_response.status_code == 200

    response = client.post(
        "/api/research",
        json={"topic": "AI in education"},
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 403


def test_secure_cookie_flag_when_https_enabled(secure_client, monkeypatch):
    monkeypatch.setenv("DEMO_COOKIE_SECURE", "true")

    response = secure_client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": TEST_ORIGIN},
    )

    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()

def test_login_rate_limit_after_five_failed_attempts(secure_client):
    client = secure_client

    for _ in range(5):
        response = client.post(
            "/api/auth/login",
            json={"password": "incorrect-password"},
            headers={"Origin": TEST_ORIGIN},
        )
        assert response.status_code == 401

    blocked_response = client.post(
        "/api/auth/login",
        json={"password": "incorrect-password"},
        headers={"Origin": TEST_ORIGIN},
    )

    assert blocked_response.status_code == 429
    assert "Retry-After" in blocked_response.headers


def test_successful_login_resets_failed_attempts(secure_client):
    client = secure_client

    for _ in range(4):
        response = client.post(
            "/api/auth/login",
            json={"password": "incorrect-password"},
            headers={"Origin": TEST_ORIGIN},
        )
        assert response.status_code == 401

    successful_response = client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"Origin": TEST_ORIGIN},
    )
    assert successful_response.status_code == 200

    for _ in range(5):
        response = client.post(
            "/api/auth/login",
            json={"password": "incorrect-password"},
            headers={"Origin": TEST_ORIGIN},
        )
        assert response.status_code == 401

    blocked_response = client.post(
        "/api/auth/login",
        json={"password": "incorrect-password"},
        headers={"Origin": TEST_ORIGIN},
    )

    assert blocked_response.status_code == 429
