import json
from collections.abc import Iterator
from uuid import uuid4

import httpx
import pytest
from flask.testing import FlaskClient
from supabase import Client, ClientOptions, create_client

from app import Application
from config import Config
from factories import supabase_persistence_factory
from factories.supabase_persistence_factory import SupabasePersistenceFactory


class AuthTestProject:
    def __init__(self) -> None:
        self.confirmation_required = False
        self.accounts: dict[str, tuple[dict, str]] = {}
        self.sessions: dict[str, dict] = {}
        self.http_clients: list[httpx.Client] = []

    def connect(self, url: str, key: str, *, options: ClientOptions) -> Client:
        http = httpx.Client(transport=httpx.MockTransport(self.respond))
        self.http_clients.append(http)
        options.httpx_client = http
        return create_client(url, key, options=options)

    def close(self) -> None:
        for http in self.http_clients:
            http.close()

    def session(self, user: dict) -> httpx.Response:
        token = str(uuid4())
        self.sessions[token] = user
        return httpx.Response(200, json={
            "user": user, "access_token": token, "refresh_token": str(uuid4()),
            "token_type": "bearer", "expires_in": 3600,
        })

    def respond(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["apikey"] == "server-key"
        path = request.url.path
        if path == "/auth/v1/signup":
            payload = json.loads(request.content)
            user = {
                "id": str(uuid4()), "aud": "authenticated", "email": payload["email"],
                "created_at": "2026-12-01T00:00:00Z", "app_metadata": {"provider": "email"},
                "user_metadata": payload["data"],
            }
            self.accounts[user["email"]] = (user, payload["password"])
            return httpx.Response(200, json=user) if self.confirmation_required else self.session(user)
        if path == "/auth/v1/token":
            assert request.url.params["grant_type"] == "password"
            payload = json.loads(request.content)
            account = self.accounts.get(payload["email"])
            if account and account[1] == payload["password"] and not self.confirmation_required:
                return self.session(account[0])
            return httpx.Response(400, json={"code": "invalid_credentials", "msg": "Invalid login credentials"})

        token = request.headers["authorization"].removeprefix("Bearer ")
        user = self.sessions.get(token)
        if user is None:
            return httpx.Response(401, json={"code": "session_not_found", "msg": "Session not found"})
        if path == "/auth/v1/user":
            return httpx.Response(200, json=user)
        assert path == "/auth/v1/logout" and request.url.params["scope"] == "local"
        del self.sessions[token]
        return httpx.Response(204)


@pytest.fixture
def member_app(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[AuthTestProject, FlaskClient, SupabasePersistenceFactory]]:
    project = AuthTestProject()
    monkeypatch.setattr(supabase_persistence_factory, "create_client", project.connect)
    factory = SupabasePersistenceFactory("https://pantry-test.invalid", "server-key")
    try:
        yield project, Application(factory).create_app().test_client(), factory
    finally:
        project.close()


def test_signup_login_me_and_logout_keep_sessions_separate(
    member_app: tuple[AuthTestProject, FlaskClient, SupabasePersistenceFactory],
) -> None:
    project, client, factory = member_app
    credentials = {"email": "cook@example.com", "password": "original-pass"}
    signup = client.post("/api/auth/signup", json={**credentials, "username": "  Cook  "})
    assert signup.status_code == 201 and signup.headers["Cache-Control"] == "no-store"

    login = client.post("/api/auth/login", json=credentials)
    assert login.status_code == 200
    first_token = signup.json["access_token"]
    login_token = login.json["access_token"]
    assert first_token != login_token
    assert signup.json["userId"] == login.json["userId"]
    assert login.json["username"] == "Cook"
    assert "refresh_token" not in login.json

    headers = {"Authorization": f"Bearer {login_token}"}
    identity = client.get("/api/auth/me", headers=headers, query_string={"userId": "somebody-else"})
    assert identity.json == {"userId": login.json["userId"], "username": "Cook", "email": credentials["email"]}
    assert client.post("/api/auth/logout", headers=headers).json == {"ok": True}
    assert login_token not in project.sessions and first_token in project.sessions
    assert client.get("/api/auth/me").status_code == 401

    shared_client = factory.create_client()
    assert shared_client.auth.get_session() is None
    assert shared_client.options.headers["Authorization"] == "Bearer server-key"


def test_confirmation_and_invalid_credentials(
    member_app: tuple[AuthTestProject, FlaskClient, SupabasePersistenceFactory],
) -> None:
    project, client, _ = member_app
    project.confirmation_required = True
    credentials = {"email": "cook@example.com", "password": "original-pass"}
    signup = client.post("/api/auth/signup", json={**credentials, "username": "Cook"})
    assert signup.status_code == 201 and signup.json == {"confirmationRequired": True}
    assert client.post("/api/auth/login", json=credentials).status_code == 401

    project.confirmation_required = False
    assert client.post("/api/auth/login", json={**credentials, "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json=credentials).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer missing"}).status_code == 401


def test_unconfigured_server_keeps_guest_home_and_validates_auth_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Config, "SUPABASE_URL", None)
    monkeypatch.setattr(Config, "SUPABASE_KEY", None)
    client = Application().create_app().test_client()
    assert client.get("/").status_code == 200
    invalid = client.post("/api/auth/signup", json={"email": "cook@example.com", "username": "Cook", "password": "short"})
    assert invalid.status_code == 400 and "at least 8 characters" in invalid.json["error"]
    login = client.post("/api/auth/login", json={"email": "cook@example.com", "password": "example-pass"})
    assert login.status_code == 503 and "Supabase is configured" in login.json["error"]
