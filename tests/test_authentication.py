"""RackInsight AI - Phase 3 authentication tests."""

import base64
import os
import subprocess
import sys
from pathlib import Path

import pytest
import app as web


TEST_USERNAME = "rackuser"
TEST_PASSWORD = "test-only-password"


class FakeAgent:
    def reply(self, message):
        return f"echo: {message}"


def auth_header(username, password):
    credentials = f"{username}:{password}"
    encoded = base64.b64encode(
        credentials.encode("utf-8")
    ).decode("ascii")

    return {
        "Authorization": f"Basic {encoded}"
    }


@pytest.fixture
def auth_client(monkeypatch):

    monkeypatch.setattr(web, "AUTH_REQUIRED", True)
    monkeypatch.setattr(web, "ACCESS_USERNAME", TEST_USERNAME)
    monkeypatch.setattr(web, "ACCESS_PASSWORD", TEST_PASSWORD)
    monkeypatch.setattr(web, "AgentSession", FakeAgent)

    monkeypatch.setitem(web.app.config, "TESTING", True)
    monkeypatch.setitem(web.app.config, "SESSION_COOKIE_SECURE", True)

    web.SESSIONS.clear()
    web._hits.clear()

    yield web.app.test_client()

    web.SESSIONS.clear()
    web._hits.clear()


@pytest.mark.parametrize("method,path", [
    ("GET", "/"),
    ("GET", "/static/chat.js"),
    ("POST", "/api/chat"),
    ("POST", "/api/reset"),
])
def test_unauthenticated_access_rejected(auth_client, method, path):

    response = auth_client.open(
        path,
        method=method,
        base_url="https://localhost"
    )

    assert response.status_code == 401
    assert "Basic" in response.headers["WWW-Authenticate"]
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("username,password", [
    (TEST_USERNAME, "wrong-password"),
    ("wrong-user", TEST_PASSWORD),
])
def test_invalid_credentials_rejected(auth_client, username, password):

    response = auth_client.get(
        "/",
        headers=auth_header(username, password),
        base_url="https://localhost"
    )

    assert response.status_code == 401


def test_valid_credentials_accepted(auth_client):

    response = auth_client.get(
        "/",
        headers=auth_header(TEST_USERNAME, TEST_PASSWORD),
        base_url="https://localhost"
    )

    assert response.status_code == 200


def test_authenticated_chat_works(auth_client):

    response = auth_client.post(
        "/api/chat",
        json={"message": "CT validation failed"},
        headers=auth_header(TEST_USERNAME, TEST_PASSWORD),
        base_url="https://localhost"
    )

    assert response.status_code == 200
    assert response.get_json()["reply"] == "echo: CT validation failed"


def test_authenticated_reset_works(auth_client):

    response = auth_client.post(
        "/api/reset",
        headers=auth_header(TEST_USERNAME, TEST_PASSWORD),
        base_url="https://localhost"
    )

    assert response.status_code == 200
    assert response.get_json()["ok"] is True


@pytest.mark.parametrize("mode,username,password,expected_error", [
    ("1", "", TEST_PASSWORD, "Access credentials are not configured."),
    ("1", TEST_USERNAME, "", "Access credentials are not configured."),
    ("invalid", TEST_USERNAME, TEST_PASSWORD,
     "Invalid authentication configuration."),
])
def test_invalid_startup_configuration(
    mode, username, password, expected_error
):

    env = os.environ.copy()

    env.update({
        "GEMINI_API_KEY": "test-only-api-key",
        "GEMINI_MODEL": "gemini-3.5-flash-lite",
        "FLASK_SECRET_KEY": "test-only-flask-secret",
        "RACKINSIGHT_REQUIRE_AUTH": mode,
        "RACKINSIGHT_ACCESS_USERNAME": username,
        "RACKINSIGHT_ACCESS_PASSWORD": password,
    })

    root = Path(__file__).resolve().parents[1]

    result = subprocess.run(
        [sys.executable, "-c", "import app"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=30
    )

    assert result.returncode != 0
    assert expected_error in result.stderr
def test_failed_authentication_is_rate_limited(auth_client):

    max_attempts, _ = web.AUTH_LIMIT

    for _ in range(max_attempts):
        response = auth_client.get(
            "/",
            headers=auth_header(TEST_USERNAME, "wrong-password"),
            base_url="https://localhost"
        )

        assert response.status_code == 401

    response = auth_client.get(
        "/",
        headers=auth_header(TEST_USERNAME, "wrong-password"),
        base_url="https://localhost"
    )

    assert response.status_code == 429
    assert "Retry-After" in response.headers


def test_valid_requests_do_not_consume_auth_limit(auth_client):

    max_attempts, _ = web.AUTH_LIMIT

    for _ in range(max_attempts + 5):
        response = auth_client.get(
            "/",
            headers=auth_header(TEST_USERNAME, TEST_PASSWORD),
            base_url="https://localhost"
        )

        assert response.status_code == 200


def test_authentication_limit_expires(auth_client, monkeypatch):

    max_attempts, window = web.AUTH_LIMIT

    for _ in range(max_attempts):
        response = auth_client.get(
            "/",
            headers=auth_header(TEST_USERNAME, "wrong-password"),
            base_url="https://localhost"
        )

        assert response.status_code == 401

    response = auth_client.get(
        "/",
        headers=auth_header(TEST_USERNAME, TEST_PASSWORD),
        base_url="https://localhost"
    )

    assert response.status_code == 429

    # Simulate the expiration of the rate-limit window.
    now = web.time.monotonic()

    monkeypatch.setattr(
        web.time,
        "monotonic",
        lambda: now + window + 1
    )

    response = auth_client.get(
        "/",
        headers=auth_header(TEST_USERNAME, TEST_PASSWORD),
        base_url="https://localhost"
    )

    assert response.status_code == 200

def test_rate_limit_storage_is_bounded(monkeypatch):

    web._hits.clear()

    monkeypatch.setattr(
        web, "MAX_RATE_LIMIT_KEYS", 2
    )

    try:
        assert not web.rate_limited("client1", (10, 60))
        assert not web.rate_limited("client2", (10, 60))

        assert web.rate_limited("client3", (10, 60))

        assert len(web._hits) == 2

    finally:
        web._hits.clear()


def test_expired_rate_limit_keys_are_removed(monkeypatch):

    web._hits.clear()

    monkeypatch.setattr(
        web, "MAX_RATE_LIMIT_KEYS", 2
    )

    try:
        assert not web.rate_limited("client1", (10, 60))
        assert not web.rate_limited("client2", (10, 60))

        now = web.time.monotonic()

        monkeypatch.setattr(
            web.time,
            "monotonic",
            lambda: now + 61
        )

        assert not web.rate_limited("client3", (10, 60))

        assert "client1" not in web._hits
        assert "client2" not in web._hits
        assert "client3" in web._hits

    finally:
        web._hits.clear()
