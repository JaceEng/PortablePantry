"""Tests for the account, pantry, profile, and sharing use cases and their database code:

3.1.10 Create an Account, 3.1.12 Login, 3.1.13 Logout, 3.1.14 Edit Account,
3.1.11 Reset Account, 3.1.3 Delete Account, 3.1.7 Enter Ingredients,
3.1.8 Remove Ingredients, 3.1.18 Save Ingredients to Profile, 3.1.22 Favorite
Ingredients, 3.1.23 Edit Ingredients, 3.1.5 Save Dietary Restrictions to Profile,
3.1.21 Save Allergies to Profile, and 3.1.17 Share Recipe.

The app is built by the real Application class from Supabase settings, exactly
as app.py does it, so the real controllers, services, repositories, and the
supabase-py client all run. Only the network is replaced: FakeSupabase answers
the Supabase Auth and table API calls in memory (tests/fake_supabase.py).
"""
from __future__ import annotations

import smtplib
from collections.abc import Iterator
from typing import Any

import pytest
from flask.testing import FlaskClient

from app import Application
from config import Config
from factories import supabase_persistence_factory
from models.ingredient import Ingredient
from models.recipe import Recipe
from models.recipe_step import RecipeStep
from repositories.database_manager import DatabaseManager
from repositories.recipe_repository import RecipeRepository
from repositories.user_repository import UserRepository
from services.authService import AuthService
from tests.fake_supabase import SERVER_KEY, FakeSupabase

RECIPE_ID = "mealdb-52772"
PASSWORD = "correct-horse-1"


def make_recipe() -> Recipe:
    return Recipe(RECIPE_ID, "Teriyaki Chicken", "Sticky and sweet.", "Chicken", None, "themealdb", 4,
                  None, None, None, [Ingredient("", "Chicken", "", 500, "g"), Ingredient("", "Soy sauce", "", 3, "tbsp")],
                  [RecipeStep(2, "Glaze and serve."), RecipeStep(1, "Cook the chicken.")])


class FakeSmtp:
    """Stands in for smtplib.SMTP and records what UserRecipeService sends."""
    instances: list["FakeSmtp"] = []
    refuse = False

    def __init__(self, host: str, port: int, timeout: float) -> None:
        if FakeSmtp.refuse:
            raise ConnectionRefusedError()
        self.address, self.calls, self.messages = (host, port), [], []
        FakeSmtp.instances.append(self)

    def __enter__(self) -> "FakeSmtp":
        return self

    def __exit__(self, *args: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: object) -> None:
        self.calls.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.calls.append(f"login {username}")

    def send_message(self, message: Any) -> None:
        self.messages.append(message)

    @classmethod
    def sent(cls) -> list[tuple[str, str, str]]:
        return [(m["To"], m["Subject"], m.get_content()) for smtp in cls.instances for m in smtp.messages]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeSupabase]:
    fake = FakeSupabase()
    monkeypatch.setattr(supabase_persistence_factory, "create_client", fake.connect)
    monkeypatch.setattr(Config, "SUPABASE_URL", "https://pantry-test.invalid")
    monkeypatch.setattr(Config, "SUPABASE_KEY", SERVER_KEY)
    fake.tables["portable_recipes"].append(RecipeRepository._to_row(make_recipe()))
    yield fake
    fake.close()


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch) -> type[FakeSmtp]:
    """Mail settings as in backend/.env, with the SMTP server replaced by FakeSmtp."""
    for name, value in {"SMTP_HOST": "smtp.example.test", "SMTP_PORT": 587, "SMTP_FROM": "pantry@example.test",
                        "SMTP_USERNAME": "pantry@example.test", "SMTP_PASSWORD": "app-password",
                        "SMTP_STARTTLS": True}.items():
        monkeypatch.setattr(Config, name, value)
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    monkeypatch.setattr(FakeSmtp, "instances", [])
    monkeypatch.setattr(FakeSmtp, "refuse", False)
    return FakeSmtp


@pytest.fixture
def client(fake: FakeSupabase, mail: type[FakeSmtp]) -> FlaskClient:
    return Application().create_app().test_client()


def signup(client: FlaskClient, username: str = "Alice", email: str = "alice@example.test",
           password: str = PASSWORD) -> Any:
    return client.post("/api/auth/signup", json={"username": username, "email": email, "password": password})


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def member(client: FlaskClient, username: str = "Alice", email: str = "alice@example.test") -> dict[str, str]:
    response = signup(client, username, email)
    assert response.status_code == 201, response.json
    return auth(response.json["access_token"])


def profile_row(fake: FakeSupabase, user_id: str) -> dict[str, Any] | None:
    return next((r for r in fake.tables["user_profiles"] if r["user_id"] == user_id), None)


# ----- 3.1.10 Create an Account -----

def test_create_account_creates_login_and_profile(client: FlaskClient, fake: FakeSupabase) -> None:
    response = signup(client, username="  Alice  ", email="Alice@Example.test")

    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json
    assert body["username"] == "Alice" and body["access_token"] and "refresh_token" not in body
    user = fake.users[body["userId"]]
    assert user["email"] == "alice@example.test" and user["user_metadata"] == {"username": "Alice"}
    row = profile_row(fake, body["userId"])
    assert row is not None and row["username"] == "Alice" and row["display_name"] == "Alice"
    assert row["email"] == "alice@example.test"
    # The password is kept by Supabase Auth only, never in the app's tables.
    assert PASSWORD not in str(fake.tables)


def test_create_account_rejects_taken_username_and_email(client: FlaskClient, fake: FakeSupabase) -> None:
    assert signup(client).status_code == 201

    taken_name = signup(client, username="ALICE", email="other@example.test")
    assert taken_name.status_code == 409 and taken_name.json == {"error": "That username is not available."}
    taken_email = signup(client, username="Alice2", email="alice@example.test")
    assert taken_email.status_code == 409
    assert taken_email.json == {"error": "An account with that email already exists."}
    assert len(fake.users) == 1


@pytest.mark.parametrize(("body", "message"), [
    ({"username": "Al", "email": "not-an-email", "password": PASSWORD}, "Enter a valid email address."),
    ({"username": "", "email": "a@example.test", "password": PASSWORD}, "Usernames are 1 to 60"),
    ({"username": "Bad*Name", "email": "a@example.test", "password": PASSWORD}, "Usernames are 1 to 60"),
    ({"username": "Al", "email": "a@example.test", "password": "short"}, "Use a password of 8 to 72"),
    ({"username": "Al", "email": "a@example.test"}, "Use a password of 8 to 72"),
])
def test_create_account_validates_details(client: FlaskClient, fake: FakeSupabase,
                                          body: dict[str, str], message: str) -> None:
    response = client.post("/api/auth/signup", json=body)
    assert response.status_code == 400 and response.json["error"].startswith(message)
    assert fake.users == {}


def test_create_account_with_email_confirmation(client: FlaskClient, fake: FakeSupabase) -> None:
    fake.confirmation_required = True
    response = signup(client)

    assert response.status_code == 201
    assert response.json["confirmationRequired"] is True and "access_token" not in response.json
    login = client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD})
    assert login.status_code == 403 and "Confirm your email" in login.json["error"]

    fake.confirmed.update(fake.users)  # the user clicks the link in the email
    assert client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}).status_code == 200
    # Supabase hides a repeated sign-up while confirmation is on; the app still reports it.
    assert signup(client, username="Someone", email="alice@example.test").status_code == 409


def test_accounts_are_unavailable_without_supabase(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Config, "SUPABASE_URL", None)
    monkeypatch.setattr(Config, "SUPABASE_KEY", None)
    client = Application().create_app().test_client()
    assert client.get("/").status_code == 200  # guests still get the site
    response = client.post("/api/auth/login", json={"email": "a@example.test", "password": PASSWORD})
    assert response.status_code == 503 and "Supabase is configured" in response.json["error"]


# ----- 3.1.12 Login and 3.1.13 Logout -----

def test_login_returns_a_working_token(client: FlaskClient, fake: FakeSupabase) -> None:
    signup(client)
    response = client.post("/api/auth/login", json={"email": " ALICE@example.test ", "password": PASSWORD})

    assert response.status_code == 200
    assert response.json["username"] == "Alice"
    assert client.get("/api/pantry/ingredients", headers=auth(response.json["access_token"])).status_code == 200
    # Logging in used its own client: the shared one still sends the server key,
    # which the fake tables require (a user token there would fail with 503).
    assert client.get("/api/account/profile", headers=auth(response.json["access_token"])).status_code == 200


@pytest.mark.parametrize("credentials", [
    {"email": "alice@example.test", "password": "wrong-password"},
    {"email": "nobody@example.test", "password": PASSWORD},
    {"email": "alice@example.test", "password": ""},
    {"email": 5, "password": PASSWORD},
])
def test_login_rejects_bad_credentials(client: FlaskClient, credentials: dict[str, Any]) -> None:
    signup(client)
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 401 and response.json == {"error": "Invalid email or password."}


def test_login_rejects_a_body_that_is_not_json(client: FlaskClient) -> None:
    response = client.post("/api/auth/login", data="email=a", content_type="text/plain")
    assert response.status_code == 400


def test_a_dashboard_user_can_log_in(client: FlaskClient, fake: FakeSupabase) -> None:
    # "Add user" in the Supabase dashboard; the migration's trigger creates the profile row.
    user_id = fake.add_user("tester@example.test", PASSWORD)
    assert profile_row(fake, user_id)["username"] == "tester"

    response = client.post("/api/auth/login", json={"email": "tester@example.test", "password": PASSWORD})
    assert response.status_code == 200 and response.json["username"] == "tester"


def test_the_profile_trigger_keeps_usernames_unique(fake: FakeSupabase) -> None:
    first = fake.add_user("sam@example.test", PASSWORD)
    second = fake.add_user("sam@other.test", PASSWORD)
    assert profile_row(fake, first)["username"] == "sam"
    assert profile_row(fake, second)["username"] == "sam-" + second[:8]


def test_logout_ends_the_session(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    other = auth(client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}
                             ).json["access_token"])

    response = client.post("/api/auth/logout", headers=headers)

    assert response.status_code == 200 and response.json["ok"] is True
    assert client.get("/api/pantry/ingredients", headers=headers).status_code == 401
    assert client.post("/api/auth/logout", headers=headers).status_code == 401
    # Only that session ended: the same user logged in elsewhere stays logged in.
    assert client.get("/api/pantry/ingredients", headers=other).status_code == 200


def test_logout_only_ends_the_session_verified_for_that_user(client: FlaskClient, fake: FakeSupabase) -> None:
    member(client)
    bob_token = signup(client, "Bob", "bob@example.test").json["access_token"]
    database_manager = DatabaseManager(fake.connect("https://pantry-test.invalid", SERVER_KEY))
    service = AuthService(database_manager, UserRepository(database_manager))
    alice = service.get_session_user(service.login("alice@example.test", PASSWORD))
    bob = service.get_session_user(bob_token)

    assert service.logout(alice) is False   # the last session verified here was Bob's
    assert service.logout(bob) is True
    assert bob_token not in fake.sessions
    assert service.logout(bob) is False     # nothing verified any more
    assert service.login("nobody@example.test", PASSWORD) is None


def test_logout_without_a_login(client: FlaskClient) -> None:
    assert client.post("/api/auth/logout").status_code == 401


def test_guest_gets_a_temporary_user(client: FlaskClient, fake: FakeSupabase) -> None:
    response = client.post("/api/auth/guest")
    assert response.status_code == 200 and response.json["guest"] is True and response.json["username"] == "Guest"
    assert fake.users == {} and fake.tables["user_profiles"] == []


# ----- Pantry: 3.1.7, 3.1.8, 3.1.18, 3.1.22, 3.1.23 -----

def names(response: Any) -> list[str]:
    return [item["name"] for item in response.json["ingredients"]]


def test_ingredients_are_saved_to_the_users_pantry(client: FlaskClient, fake: FakeSupabase) -> None:
    alice = member(client)
    bob = member(client, "Bob", "bob@example.test")

    assert client.post("/api/pantry/ingredients", headers=alice, json={"name": "chicken"}).status_code == 201
    response = client.post("/api/pantry/ingredients", headers=alice,
                           json={"name": " garlic  cloves ", "quantity": 3, "unit": "cloves"})
    assert response.status_code == 201 and names(response) == ["chicken", "garlic cloves"]

    # 3.1.18: stored in Supabase, so it is still there after logging in again.
    token = client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}
                        ).json["access_token"]
    again = client.get("/api/pantry/ingredients", headers=auth(token))
    assert names(again) == ["chicken", "garlic cloves"]
    assert again.json["ingredients"][1]["quantity"] == 3 and again.json["ingredients"][1]["unit"] == "cloves"
    assert len(fake.tables["user_pantries"]) == 1
    # Another user's pantry is separate.
    assert names(client.get("/api/pantry/ingredients", headers=bob)) == []
    # Duplicates are refused.
    assert client.post("/api/pantry/ingredients", headers=alice, json={"name": "CHICKEN"}).status_code == 409


def test_edit_favorite_and_remove_ingredients(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    for name in ("eggs", "rice", "spinach"):
        client.post("/api/pantry/ingredients", headers=headers, json={"name": name})
    ids = {i["name"]: i["id"] for i in client.get("/api/pantry/ingredients", headers=headers).json["ingredients"]}

    # 3.1.23 Edit Ingredients
    edited = client.put(f"/api/pantry/ingredients/{ids['rice']}", headers=headers, json={"name": "brown rice"})
    assert edited.status_code == 200 and names(edited) == ["eggs", "brown rice", "spinach"]

    # 3.1.22 Favorite Ingredients: marked and moved to the top of the list.
    favorite = client.post(f"/api/pantry/ingredients/{ids['spinach']}/favorite", headers=headers)
    assert names(favorite) == ["spinach", "eggs", "brown rice"]
    assert favorite.json["ingredients"][0]["favorite"] is True
    assert fake.tables["user_pantries"][0]["favorite_ingredient_ids"] == [ids["spinach"]]
    unfavorite = client.delete(f"/api/pantry/ingredients/{ids['spinach']}/favorite", headers=headers)
    assert names(unfavorite) == ["eggs", "brown rice", "spinach"]

    # 3.1.8 Remove Ingredients (removing a favorite removes the favorite too)
    client.post(f"/api/pantry/ingredients/{ids['eggs']}/favorite", headers=headers)
    removed = client.delete(f"/api/pantry/ingredients/{ids['eggs']}", headers=headers)
    assert removed.status_code == 200 and names(removed) == ["brown rice", "spinach"]
    assert fake.tables["user_pantries"][0]["favorite_ingredient_ids"] == []
    assert client.delete(f"/api/pantry/ingredients/{ids['eggs']}", headers=headers).status_code == 404


def test_pantry_needs_a_login(client: FlaskClient) -> None:
    assert client.get("/api/pantry/ingredients").status_code == 401
    assert client.post("/api/pantry/ingredients", json={"name": "egg"},
                       headers=auth("made-up-token")).status_code == 401


# ----- Profile: 3.1.5 and 3.1.21 -----

def test_allergies_and_dietary_restrictions_are_saved_to_the_profile(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    response = client.put("/api/account/profile", headers=headers,
                          json={"allergies": ["Peanuts", "Shellfish", "Peanuts"], "dietaryRestrictions": ["Vegan"]})

    assert response.status_code == 200
    assert response.json["allergies"] == ["Peanuts", "Shellfish"]
    assert response.json["dietaryRestrictions"] == ["Vegan"]
    profile = client.get("/api/account/profile", headers=headers).json
    assert profile == {"username": "Alice", "email": "alice@example.test", "displayName": "Alice",
                       "allergies": ["Peanuts", "Shellfish"], "dietaryRestrictions": ["Vegan"]}
    # Saving preferences keeps the pantry's ingredients.
    client.post("/api/pantry/ingredients", headers=headers, json={"name": "tofu"})
    client.put("/api/account/profile", headers=headers, json={"allergies": []})
    assert names(client.get("/api/pantry/ingredients", headers=headers)) == ["tofu"]
    assert client.get("/api/account/profile", headers=headers).json["dietaryRestrictions"] == ["Vegan"]


def test_display_name_update(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    assert client.put("/api/account/profile", headers=headers, json={"displayName": "Chef Al"}).json[
        "displayName"] == "Chef Al"
    assert fake.tables["user_profiles"][0]["display_name"] == "Chef Al"
    too_long = client.put("/api/account/profile", headers=headers, json={"displayName": "x" * 61})
    assert too_long.status_code == 400


# ----- 3.1.14 Edit Account -----

def test_edit_account_changes_username_and_email(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    client.put("/api/account/profile", headers=headers, json={"displayName": "Chef Al"})

    response = client.put("/api/account/edit", headers=headers,
                          json={"username": "AliceCooks", "email": "New@Example.test"})

    assert response.status_code == 200
    assert response.json == {"username": "AliceCooks", "email": "new@example.test", "displayName": "Chef Al",
                             "message": "Account updated."}
    row = fake.tables["user_profiles"][0]
    assert (row["username"], row["email"], row["display_name"]) == ("AliceCooks", "new@example.test", "Chef Al")
    # Supabase Auth was updated too: the new email logs in and the old one does not.
    assert client.post("/api/auth/login", json={"email": "new@example.test", "password": PASSWORD}
                       ).json["username"] == "AliceCooks"
    assert client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}
                       ).status_code == 401
    # Keeping your own username is fine.
    assert client.put("/api/account/edit", headers=headers,
                      json={"username": "alicecooks", "email": "new@example.test"}).status_code == 200


def test_edit_account_refuses_details_of_another_account(client: FlaskClient) -> None:
    alice = member(client)
    member(client, "Bob", "bob@example.test")

    name = client.put("/api/account/edit", headers=alice, json={"username": "bob", "email": "alice@example.test"})
    assert name.status_code == 409 and name.json["error"] == "That username is not available."
    email = client.put("/api/account/edit", headers=alice, json={"username": "Alice", "email": "BOB@example.test"})
    assert email.status_code == 409
    invalid = client.put("/api/account/edit", headers=alice, json={"username": "Alice", "email": "nope"})
    assert invalid.status_code == 400
    assert client.put("/api/account/edit", json={"username": "x"}).status_code == 401


# ----- 3.1.11 Reset Account -----

def add_everything(client: FlaskClient, headers: dict[str, str]) -> None:
    client.post("/api/pantry/ingredients", headers=headers, json={"name": "chicken"})
    client.put("/api/account/profile", headers=headers,
               json={"displayName": "Chef", "allergies": ["Soy"], "dietaryRestrictions": ["Halal"]})
    assert client.post(f"/api/user-recipes/{RECIPE_ID}/save", headers=headers).status_code == 200
    assert client.put(f"/api/user-recipes/{RECIPE_ID}/rating", headers=headers, json={"stars": 5}).status_code == 200
    assert client.put(f"/api/user-recipes/{RECIPE_ID}/note", headers=headers, json={"text": "Less sugar"}
                      ).status_code == 200
    assert client.post(f"/api/user-recipes/{RECIPE_ID}/complete", headers=headers).status_code == 200


def test_reset_account_clears_saved_data_but_keeps_the_login(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    bob = member(client, "Bob", "bob@example.test")
    add_everything(client, headers)
    add_everything(client, bob)

    response = client.post("/api/account/reset", headers=headers)

    assert response.status_code == 200 and response.json["reset"] is True
    assert names(client.get("/api/pantry/ingredients", headers=headers)) == []
    assert client.get("/api/account/profile", headers=headers).json == {
        "username": "Alice", "email": "alice@example.test", "displayName": "Alice",
        "allergies": [], "dietaryRestrictions": []}
    status = client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=headers).json
    assert status == {"recipeId": RECIPE_ID, "saved": False, "completed": False, "userRating": None,
                      "userNote": None, "noteUpdatedAt": None}
    # The login, the shared recipe, and the other user's data are untouched.
    assert client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}).status_code == 200
    assert client.get(f"/api/recipes/{RECIPE_ID}").status_code == 200
    assert client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=bob).json["saved"] is True
    assert names(client.get("/api/pantry/ingredients", headers=bob)) == ["chicken"]


# ----- 3.1.3 Delete Account -----

def test_delete_account_removes_the_login_and_all_data(client: FlaskClient, fake: FakeSupabase) -> None:
    headers = member(client)
    bob = member(client, "Bob", "bob@example.test")
    add_everything(client, headers)
    add_everything(client, bob)
    alice_id = next(r["user_id"] for r in fake.tables["user_profiles"] if r["username"] == "Alice")

    response = client.delete("/api/account/delete", headers=headers)

    assert response.status_code == 200 and response.json["deleted"] is True
    assert alice_id not in fake.users
    assert all(row.get("user_id") != alice_id for rows in fake.tables.values() for row in rows)
    assert client.get("/api/pantry/ingredients", headers=headers).status_code == 401
    assert client.post("/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}
                       ).status_code == 401
    # The email and username can be used again, and Bob keeps his data.
    assert signup(client).status_code == 201
    assert client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=bob).json["completed"] is True


def test_delete_account_needs_a_login(client: FlaskClient) -> None:
    assert client.delete("/api/account/delete").status_code == 401


# ----- 3.1.17 Share Recipe -----

def test_share_recipe_emails_the_recipe(client: FlaskClient, mail: type[FakeSmtp]) -> None:
    headers = member(client)
    response = client.post(f"/api/user-recipes/{RECIPE_ID}/share", headers=headers,
                           json={"email": " friend@example.test "})

    assert response.status_code == 200
    assert response.json["message"] == "Recipe sent to friend@example.test."
    [(to, subject, body)] = mail.sent()
    assert to == "friend@example.test" and subject == "Recipe: Teriyaki Chicken"
    [smtp] = mail.instances
    assert smtp.address == ("smtp.example.test", 587)
    assert smtp.calls == ["starttls", "login pantry@example.test", "quit"]
    assert smtp.messages[0]["From"] == "pantry@example.test"
    assert "- 500 g Chicken" in body and "- 3 tbsp Soy sauce" in body
    assert body.index("1. Cook the chicken.") < body.index("2. Glaze and serve.")


def test_share_recipe_errors(client: FlaskClient, mail: type[FakeSmtp]) -> None:
    headers = member(client)
    path = f"/api/user-recipes/{RECIPE_ID}/share"
    assert client.post(path, json={"email": "friend@example.test"}).status_code == 401
    assert client.post("/api/user-recipes/missing/share", headers=headers,
                       json={"email": "friend@example.test"}).status_code == 404
    bad = client.post(path, headers=headers, json={"email": "friend\n@example.test"})
    assert bad.status_code == 400 and bad.json["error"] == "Enter a valid email address to share with."
    assert client.post(path, headers=headers, data="x", content_type="text/plain").status_code == 400
    mail.refuse = True
    assert client.post(path, headers=headers, json={"email": "friend@example.test"}).status_code == 502
    assert mail.sent() == []


def test_share_recipe_without_mail_settings(fake: FakeSupabase, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Config, "SMTP_HOST", "")
    client = Application().create_app().test_client()
    headers = member(client)
    response = client.post(f"/api/user-recipes/{RECIPE_ID}/share", headers=headers,
                           json={"email": "friend@example.test"})
    assert response.status_code == 501
