"""
Arthur Corey Shih

Test cases
    - Filter by Cook Method (3.1.5)
    - Change Password (3.1.15)

The tests use fake Ollama and Supabase responses and run offline.
"""

import json
from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from flask.testing import FlaskClient
from supabase_auth.errors import AuthApiError

from app import Application
from config import Config
from factories import supabase_persistence_factory
from filters.cook_method_filter import CookMethodFilter
from models.pantry import Pantry
from models.recipe import Recipe
from models.user import User
from models.user_profile import UserProfile
from repositories.database_manager import DatabaseManager
from repositories.user_repository import UserRepository
from services.authService import AuthService, AuthServiceError
from services.ollamaClient import OllamaClient
from tests.fake_supabase import SERVER_KEY, FakeSupabase


OLD_PASSWORD = "initial-test-password"
NEW_PASSWORD = "changed-test-password"
EMAIL = "alice@example.test"


class PasswordChangeSupabase(FakeSupabase):
    def _auth(self, request: httpx.Request, route: str) -> httpx.Response:
        if route != "user" or request.method != "PUT":
            return super()._auth(request, route)

        access_token = request.headers.get("authorization", "").removeprefix("Bearer ")
        user_id = self.sessions.get(access_token)
        if user_id is None:
            return self._error(403, "session_not_found", "Session not found")

        body = json.loads(request.content)
        if body.get("current_password") != self.passwords[user_id]:
            return self._error(400, "invalid_credentials", "Invalid current password")
        self.passwords[user_id] = body["password"]
        return httpx.Response(200, json=self.users[user_id])


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[FlaskClient]:
    fake = PasswordChangeSupabase()
    monkeypatch.setattr(supabase_persistence_factory, "create_client", fake.connect)
    monkeypatch.setattr(Config, "SUPABASE_URL", "https://pantry-test.invalid")
    monkeypatch.setattr(Config, "SUPABASE_KEY", SERVER_KEY)
    try:
        yield Application().create_app().test_client()
    finally:
        fake.close()


@pytest.mark.parametrize(
    ("cook_methods", "expected_indexes"),
    [
        pytest.param([], [], id="empty"),
        pytest.param(["  BAKING  "], [0], id="matches"),
        pytest.param(["Frying"], [], id="mismatch"),
        pytest.param([None], [], id="method-missing"),
    ],
)
def test_cook_method_filter_paths(cook_methods: list[str | None], expected_indexes: list[int]) -> None:
    recipes = [
        Recipe(str(index), "Chicken", "", "Stir-fry", None, "ollama", 2, 450, 1, 1, [], [], cook_method=method)
        for index, method in enumerate(cook_methods)
    ]
    assert CookMethodFilter("Baking").apply(recipes) == [recipes[index] for index in expected_indexes]


@pytest.mark.parametrize(
    ("selected", "expected_titles"),
    [
        pytest.param(None, ["Baked Chicken", "Fried Chicken", "Chicken Salad"], id="any-method"),
        pytest.param("Baking", ["Baked Chicken"], id="keep-matches"),
        pytest.param("Grilling", [], id="no-matches"),
    ],
)
def test_generation_applies_cook_method(
    api: FlaskClient, monkeypatch: pytest.MonkeyPatch, selected: str | None, expected_titles: list[str]
) -> None:
    def fake_reply(_client: OllamaClient, payload: dict) -> str:
        prompt = payload["messages"][1]["content"]
        definitions = payload["format"]["$defs"]
        if selected:
            assert f"Cook method: {selected}." in prompt
            assert "cookMethod" in definitions["RecipeWithCookMethodOut"]["properties"]
        else:
            assert "Cook method:" not in prompt
            assert "cookMethod" not in definitions["RecipeOut"]["properties"]
        recipe = {
            "description": "Chicken for dinner.",
            "foodCategory": "Chicken",
            "servings": 2,
            "calories": 450,
            "difficulty": 1,
            "spiceLevel": 1,
            "ingredients": [{"name": "Chicken", "quantity": 500, "unit": "g"}],
            "steps": [{"stepNumber": 1, "instructionText": "Prepare the chicken."}],
        }
        return json.dumps({"recipes": [
            {**recipe, "title": "Baked Chicken", "cookMethod": "Baking"},
            {**recipe, "title": "Fried Chicken", "cookMethod": "Frying"},
            {**recipe, "title": "Chicken Salad"},
        ]})

    monkeypatch.setattr(OllamaClient, "_stream_reply", fake_reply)
    response = api.post("/api/recipes/generate", json={
        "ingredients": ["chicken"], "filters": {"cookMethod": selected}
    })
    assert response.status_code == 200
    recipes = response.json["recipes"]
    assert [recipe["title"] for recipe in recipes] == expected_titles
    for recipe in recipes:
        assert recipe.get("cookMethod") == selected
        detail = api.get(f"/api/recipes/{recipe['id']}")
        assert detail.status_code == 200 and detail.json == recipe


def test_generation_rejects_unknown_cook_method(api: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_reply(*args: object) -> str:
        pytest.fail("Invalid cook methods must be rejected before contacting Ollama.")

    monkeypatch.setattr(OllamaClient, "_stream_reply", unexpected_reply)
    response = api.post("/api/recipes/generate", json={
        "ingredients": ["chicken"], "filters": {"cookMethod": "Microwaving"}
    })
    assert response.status_code == 400
    assert "cookMethod" in response.json["error"]


@pytest.fixture
def auth_service() -> AuthService:
    return AuthService(Mock(spec=DatabaseManager), Mock(spec=UserRepository))


@pytest.fixture
def user() -> User:
    pantry = Pantry([], [], [], [], [], [])
    return User("user-1", "Alice", EMAIL, UserProfile("Alice", pantry))


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        pytest.param("", NEW_PASSWORD, "Enter your current password", id="old-missing"),
        pytest.param(123, NEW_PASSWORD, "Enter your current password", id="old-not-text"),
        pytest.param(OLD_PASSWORD, None, "Use a password", id="new-missing"),
        pytest.param(OLD_PASSWORD, "short", "Use a password", id="new-too-short"),
        pytest.param(OLD_PASSWORD, "x" * 73, "Use a password", id="new-too-long"),
        pytest.param(OLD_PASSWORD, OLD_PASSWORD, "different from your current password", id="unchanged"),
    ],
)
def test_change_password_validates_before_accessing_auth(
    auth_service: AuthService, user: User, monkeypatch: pytest.MonkeyPatch, old, new, message: str
) -> None:
    use_auth = Mock()
    monkeypatch.setattr(auth_service, "_with_auth_client", use_auth)
    with pytest.raises(AuthServiceError, match=message) as error:
        auth_service.change_password(user, old, new)
    assert error.value.status == 400
    use_auth.assert_not_called()


@pytest.mark.parametrize("result", ["wrong-password", "no-session", "no-user", "different-user", "verified"])
def test_change_password_reauthentication_paths(
    auth_service: AuthService, user: User, monkeypatch: pytest.MonkeyPatch, result: str
) -> None:
    auth = Mock()
    if result == "wrong-password":
        auth.sign_in_with_password.side_effect = AuthApiError("Invalid credentials", 400, "invalid_credentials")
    else:
        auth.sign_in_with_password.return_value = SimpleNamespace(
            session=None if result == "no-session" else object(),
            user=None if result == "no-user" else SimpleNamespace(
                id="user-2" if result == "different-user" else user.user_id
            ),
        )
    monkeypatch.setattr(auth_service, "_with_auth_client", lambda operation, message: operation(auth))

    assert auth_service.change_password(user, OLD_PASSWORD, NEW_PASSWORD) is (result == "verified")
    auth.sign_in_with_password.assert_called_once_with({"email": EMAIL, "password": OLD_PASSWORD})
    if result == "verified":
        auth.update_user.assert_called_once_with({"password": NEW_PASSWORD, "current_password": OLD_PASSWORD})
    else:
        auth.update_user.assert_not_called()
    if result != "wrong-password":
        auth.sign_out.assert_called_once_with({"scope": "local"})


def test_change_password_updates_only_the_signed_in_account(api: FlaskClient) -> None:
    body = {"oldPassword": OLD_PASSWORD, "newPassword": NEW_PASSWORD}
    assert api.post("/api/auth/change-password", json=body).status_code == 401

    member = api.post("/api/auth/signup", json={"username": "Alice", "email": EMAIL, "password": OLD_PASSWORD})
    other_email = "bob@example.test"
    other = api.post("/api/auth/signup", json={
        "username": "Bob", "email": other_email, "password": OLD_PASSWORD
    })
    assert member.status_code == other.status_code == 201
    headers = {"Authorization": f"Bearer {member.json['access_token']}"}

    refused = api.post("/api/auth/change-password", headers=headers, json={**body, "oldPassword": "wrong"})
    assert refused.status_code == 400 and "incorrect" in refused.json["error"]
    assert api.get("/api/account/profile", headers=headers).status_code == 200
    changed = api.post("/api/auth/change-password", headers=headers, json=body)
    assert changed.status_code == 200 and changed.json["ok"] is True
    assert api.get("/api/account/profile", headers=headers).status_code == 401
    assert api.post("/api/auth/login", json={"email": EMAIL, "password": OLD_PASSWORD}).status_code == 401
    signed_in = api.post("/api/auth/login", json={"email": EMAIL, "password": NEW_PASSWORD})
    assert signed_in.status_code == 200 and signed_in.json["userId"] == member.json["userId"]
    assert api.post("/api/auth/login", json={"email": other_email, "password": OLD_PASSWORD}).status_code == 200
