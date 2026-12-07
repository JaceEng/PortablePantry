"""Exercise the password reset routes using the real Supabase SDK and fake email delivery."""

import json
from collections.abc import Iterator
from uuid import uuid4

import httpx
import pytest
from flask.testing import FlaskClient

from app import Application
from config import Config
from factories import supabase_persistence_factory
from tests.fake_supabase import SERVER_KEY, FakeSupabase


EMAIL = "alice@example.test"
OLD_PASSWORD = "initial-test-password"
NEW_PASSWORD = "changed-test-password"
RESET_URL = "https://pantry-test.invalid/reset-password.html"


class RecoverySupabase(FakeSupabase):
    def __init__(self) -> None:
        super().__init__()
        self.recovery_links: dict[str, str] = {}
        self.recovery_sessions: set[str] = set()
        self.redirects: list[str] = []

    def _auth(self, request: httpx.Request, route: str) -> httpx.Response:
        if route == "recover":
            body = json.loads(request.content)
            user = self._user_by_email(body["email"])
            if user is None:
                return self._error(404, "user_not_found", "User not found")
            if user["id"] in self.recovery_links.values():
                return self._error(429, "over_email_send_rate_limit", "Please wait before requesting another email")
            self.redirects.append(request.url.params["redirect_to"])
            self.recovery_links[f"recovery-{uuid4()}"] = user["id"]
            return httpx.Response(200, json={})

        if route == "verify":
            body = json.loads(request.content)
            assert body["type"] == "recovery"
            user_id = self.recovery_links.pop(body["token_hash"], None)
            if user_id is None:
                return self._error(403, "otp_expired", "Token has expired or is invalid")
            response = self._session(user_id)
            self.recovery_sessions.add(response.json()["access_token"])
            return response

        if route == "user" and request.method == "PUT":
            token = request.headers.get("authorization", "").removeprefix("Bearer ")
            if token not in self.recovery_sessions or token not in self.sessions:
                return self._error(403, "session_not_found", "Missing recovery session")
            user_id = self.sessions[token]
            self.passwords[user_id] = json.loads(request.content)["password"]
            return httpx.Response(200, json=self.users[user_id])

        return super()._auth(request, route)


@pytest.fixture
def recovery(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[FlaskClient, RecoverySupabase]]:
    fake = RecoverySupabase()
    fake.add_user(EMAIL, OLD_PASSWORD, "Alice")
    monkeypatch.setattr(supabase_persistence_factory, "create_client", fake.connect)
    monkeypatch.setattr(Config, "SUPABASE_URL", "https://supabase-test.invalid")
    monkeypatch.setattr(Config, "SUPABASE_KEY", SERVER_KEY)
    monkeypatch.setattr(Config, "PASSWORD_RESET_REDIRECT_URL", RESET_URL)
    try:
        yield Application().create_app().test_client(), fake
    finally:
        fake.close()


def test_reset_requests_do_not_reveal_whether_an_account_exists(recovery) -> None:
    client, fake = recovery
    known = client.post("/api/auth/reset-password", json={
        "email": "  ALICE@example.test  ", "redirectTo": "https://untrusted.example/reset"
    })
    unknown = client.post("/api/auth/reset-password", json={"email": "nobody@example.test"})
    repeated = client.post("/api/auth/reset-password", json={"email": EMAIL})

    assert known.status_code == unknown.status_code == repeated.status_code == 200
    assert known.json == unknown.json == repeated.json
    assert len(fake.recovery_links) == 1
    assert fake.redirects == [RESET_URL]


@pytest.mark.parametrize("email", [None, "invalid-email"])
def test_reset_request_rejects_invalid_email(recovery, email: str | None) -> None:
    client, fake = recovery
    response = client.post("/api/auth/reset-password", json={"email": email})
    assert response.status_code == 400
    assert not fake.requests


def test_reset_requires_one_time_link_and_updates_only_the_linked_account(recovery) -> None:
    client, fake = recovery
    other_email = "bob@example.test"
    fake.add_user(other_email, OLD_PASSWORD, "Bob")
    assert client.post("/api/auth/reset-password", json={"email": EMAIL}).status_code == 200
    token, = fake.recovery_links
    body = {"tokenHash": token, "newPassword": NEW_PASSWORD}

    short_password = client.post("/api/auth/reset-password/confirm", json={**body, "newPassword": "short"})
    assert short_password.status_code == 400
    assert token in fake.recovery_links
    assert client.post("/api/auth/reset-password/confirm", json=body).status_code == 200
    assert not fake.recovery_sessions.intersection(fake.sessions)

    replay = client.post("/api/auth/reset-password/confirm", json=body)
    assert replay.status_code == 400
    assert "invalid or expired" in replay.json["error"]
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": OLD_PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": NEW_PASSWORD}).status_code == 200
    assert client.post("/api/auth/login", json={"email": other_email, "password": OLD_PASSWORD}).status_code == 200


@pytest.mark.parametrize("token", [None, "", "expired-token"])
def test_reset_rejects_missing_and_expired_links(recovery, token: str | None) -> None:
    client, fake = recovery
    response = client.post("/api/auth/reset-password/confirm", json={
        "tokenHash": token, "newPassword": NEW_PASSWORD
    })
    assert response.status_code == 400
    assert "invalid or expired" in response.json["error"]
    assert set(fake.passwords.values()) == {OLD_PASSWORD}


def test_login_and_reset_page_link_to_the_right_forms(recovery) -> None:
    client, _ = recovery
    assert b'href="reset-password.html">Forgot password?' in client.get("/").data
    page = client.get("/reset-password.html")
    assert page.status_code == 200
    assert b'id="requestResetForm"' in page.data
    assert b'id="confirmResetForm"' in page.data
    assert client.get("/js/reset-password.js").status_code == 200
