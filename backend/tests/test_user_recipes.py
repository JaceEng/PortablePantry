"""Tests for Rate Recipe (3.1.20), Add Personal Notes (3.1.29), Mark Recipe as
Completed (3.1.30), Save Recipes (3.1.4), and Remove Saved Recipe (3.1.26).

The Flask app is built by the real Application class with a test persistence
factory, so the real AuthService, UserRecipeController, UserRecipeService, and
RecipeService run. Only Supabase is replaced by test doubles: a fake Auth API
that knows two login tokens and an in-memory UserRecipeRepository. The last
test checks the real UserRecipeRepository against a fake Supabase REST API.
No network, Supabase project, or Ollama is needed.
"""
import json
from types import SimpleNamespace
from typing import Any
from urllib.parse import unquote

import httpx
import pytest
from flask.testing import FlaskClient
from supabase import ClientOptions, create_client
from supabase_auth.errors import AuthApiError

from app import Application
from factories.persistence_factory import PersistenceFactory
from models.ingredient import Ingredient
from models.pantry import Pantry
from models.personal_note import PersonalNote
from models.recipe import Recipe
from models.recipe_data import recipe_to_json
from models.recipe_rating import RecipeRating
from models.recipe_step import RecipeStep
from models.user import User
from models.user_profile import UserProfile
from repositories.database_manager import DatabaseManager
from repositories.recipe_repository import RecipeRepository
from repositories.user_recipe_repository import UserRecipeRepository
from repositories.user_repository import UserRepository

ALICE_TOKEN, BOB_TOKEN = "alice-token", "bob-token"
ALICE_ID, BOB_ID = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
RECIPE_ID = "mealdb-52772"


def make_recipe(recipe_id: str = RECIPE_ID) -> Recipe:
    return Recipe(recipe_id, "Teriyaki Chicken", "Sticky and sweet.", "Chicken", None, "themealdb", 4,
                  None, None, None, [Ingredient("", "Chicken", "", 500, "g")], [RecipeStep(1, "Cook it.")])


def make_user(user_id: str) -> User:
    return User(user_id, "cook", "cook@example.test", UserProfile("cook", Pantry([], [], [], [], [], [])))


# ----- Test doubles -----

class FakeSupabaseAuth:
    """Stands in for client.auth: only these two tokens are valid."""

    _USERS = {ALICE_TOKEN: (ALICE_ID, "alice@example.test"), BOB_TOKEN: (BOB_ID, "bob@example.test")}

    def get_user(self, jwt: str) -> SimpleNamespace:
        if jwt not in self._USERS:
            raise AuthApiError("invalid JWT", 401, "bad_jwt")
        user_id, email = self._USERS[jwt]
        return SimpleNamespace(user=SimpleNamespace(id=user_id, email=email, user_metadata={}))


class InMemoryUserRecipeRepository:
    """Same public methods as UserRecipeRepository, kept in dictionaries."""

    def __init__(self, recipes: RecipeRepository) -> None:
        self._recipes = recipes
        self.saved: dict[str, list[str]] = {}
        self.completed: dict[str, list[str]] = {}
        self.ratings: dict[tuple[str, str], int] = {}
        self.notes: dict[tuple[str, str], PersonalNote] = {}

    def add_saved(self, user_id: str, recipe_id: str) -> None:
        self.saved.setdefault(user_id, []).append(recipe_id)

    def remove_saved(self, user_id: str, recipe_id: str) -> None:
        self.saved[user_id].remove(recipe_id)

    def find_saved(self, user_id: str) -> list[Recipe]:
        return [self._recipes.find_by_id(i) for i in self.saved.get(user_id, [])]

    def add_completed(self, user_id: str, recipe_id: str) -> None:
        self.completed.setdefault(user_id, []).append(recipe_id)

    def find_completed(self, user_id: str) -> list[Recipe]:
        return [self._recipes.find_by_id(i) for i in self.completed.get(user_id, [])]

    def save_rating(self, rating: RecipeRating) -> None:
        self.ratings[(rating.user.user_id, rating.recipe.recipe_id)] = rating.stars

    def find_rating(self, user: User, recipe: Recipe) -> RecipeRating | None:
        stars = self.ratings.get((user.user_id, recipe.recipe_id))
        return RecipeRating(user, recipe, stars) if stars else None

    def save_note(self, note: PersonalNote) -> None:
        self.notes[(note.user.user_id, note.recipe.recipe_id)] = note

    def find_note(self, user: User, recipe: Recipe) -> PersonalNote | None:
        return self.notes.get((user.user_id, recipe.recipe_id))


class FakePersistenceFactory(PersistenceFactory):
    def __init__(self) -> None:
        self.recipes = RecipeRepository()  # in-memory recipe store
        self.recipes.save(make_recipe())
        self.user_recipes = InMemoryUserRecipeRepository(self.recipes)
        self._client = SimpleNamespace(auth=FakeSupabaseAuth())

    def create_client(self) -> Any:
        return self._client

    def create_recipe_repository(self) -> RecipeRepository:
        return self.recipes

    def create_user_repository(self) -> UserRepository:
        return UserRepository(DatabaseManager(self._client))

    def create_pantry_repository(self) -> Any:
        raise NotImplementedError

    def create_user_recipe_repository(self) -> Any:
        return self.user_recipes


@pytest.fixture
def factory() -> FakePersistenceFactory:
    return FakePersistenceFactory()


@pytest.fixture
def client(factory: FakePersistenceFactory) -> FlaskClient:
    return Application(factory).create_app().test_client()


def login(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ----- Test Case 1: Rate Recipe -----

def test_rate_recipe_saves_the_rating(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    assert client.post(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN)).status_code == 200

    # A user id in the body is ignored: the user comes from the verified token.
    response = client.put(f"/api/user-recipes/{RECIPE_ID}/rating", headers=login(ALICE_TOKEN),
                           json={"stars": 4, "userId": BOB_ID})

    assert response.status_code == 200
    assert response.json["stars"] == 4
    assert factory.user_recipes.ratings == {(ALICE_ID, RECIPE_ID): 4}
    data = client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=login(ALICE_TOKEN)).json
    assert data["userRating"] == 4 and data["saved"] is True

    # Rating again changes the existing rating instead of adding a second one.
    assert client.put(f"/api/user-recipes/{RECIPE_ID}/rating", headers=login(ALICE_TOKEN),
                       json={"stars": 2}).status_code == 200
    assert factory.user_recipes.ratings == {(ALICE_ID, RECIPE_ID): 2}


@pytest.mark.parametrize("stars", [0, 6, -1, 4.5, "5", True, None])
def test_rate_recipe_rejects_invalid_ratings(client: FlaskClient, factory: FakePersistenceFactory, stars: Any) -> None:
    client.post(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN))
    response = client.put(f"/api/user-recipes/{RECIPE_ID}/rating", headers=login(ALICE_TOKEN), json={"stars": stars})
    assert response.status_code == 400
    assert response.json == {"error": "Rating must be a whole number from 1 to 5."}
    assert factory.user_recipes.ratings == {}


def test_rate_recipe_requires_a_saved_recipe(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    response = client.put(f"/api/user-recipes/{RECIPE_ID}/rating", headers=login(ALICE_TOKEN), json={"stars": 5})
    assert response.status_code == 409
    assert response.json == {"error": "Save this recipe before rating it."}
    assert factory.user_recipes.ratings == {}


# ----- Test Case 2: Mark Recipe as Completed -----

def test_mark_recipe_completed_saves_the_status(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    response = client.post(f"/api/user-recipes/{RECIPE_ID}/complete", headers=login(ALICE_TOKEN))

    assert response.status_code == 200
    assert response.json == {"recipeId": RECIPE_ID, "completed": True, "message": "Recipe marked as completed."}
    assert factory.user_recipes.completed == {ALICE_ID: [RECIPE_ID]}
    assert client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=login(ALICE_TOKEN)).json["completed"] is True
    completed = client.get("/api/user-recipes/completed", headers=login(ALICE_TOKEN)).json["recipes"]
    assert [recipe["id"] for recipe in completed] == [RECIPE_ID]


def test_mark_recipe_completed_twice_returns_conflict(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    client.post(f"/api/user-recipes/{RECIPE_ID}/complete", headers=login(ALICE_TOKEN))
    response = client.post(f"/api/user-recipes/{RECIPE_ID}/complete", headers=login(ALICE_TOKEN))
    assert response.status_code == 409
    assert response.json == {"error": "This recipe is already marked as completed."}
    assert factory.user_recipes.completed == {ALICE_ID: [RECIPE_ID]}


# ----- Shared failure cases -----

@pytest.mark.parametrize(("method", "path", "body"), [
    ("POST", f"/api/user-recipes/{RECIPE_ID}/complete", None),
    ("PUT", f"/api/user-recipes/{RECIPE_ID}/rating", {"stars": 5}),
    ("PUT", f"/api/user-recipes/{RECIPE_ID}/note", {"text": "Less salt."}),
    ("POST", f"/api/user-recipes/{RECIPE_ID}/save", None),
    ("DELETE", f"/api/user-recipes/{RECIPE_ID}/save", None),
    ("GET", f"/api/user-recipes/{RECIPE_ID}/status", None),
    ("GET", "/api/user-recipes/saved", None),
])
@pytest.mark.parametrize("headers", [{}, login("forged-or-expired-token"), {"Authorization": ALICE_ID}])
def test_requests_without_a_valid_login_are_unauthorized(
    client: FlaskClient, factory: FakePersistenceFactory, method: str, path: str, body: Any, headers: dict,
) -> None:
    response = client.open(path, method=method, headers=headers, json=body)
    assert response.status_code == 401
    assert response.json["error"].startswith("Log in to ")
    assert factory.user_recipes.completed == {} and factory.user_recipes.saved == {}


@pytest.mark.parametrize(("method", "path"), [
    ("POST", "/api/user-recipes/missing-recipe/complete"),
    ("PUT", "/api/user-recipes/missing-recipe/rating"),
    ("PUT", "/api/user-recipes/missing-recipe/note"),
    ("POST", "/api/user-recipes/missing-recipe/save"),
    ("DELETE", "/api/user-recipes/missing-recipe/save"),
    ("GET", "/api/user-recipes/missing-recipe/status"),
])
def test_missing_recipe_returns_not_found(client: FlaskClient, method: str, path: str) -> None:
    response = client.open(path, method=method, headers=login(ALICE_TOKEN), json={"stars": 5, "text": "Hi"})
    assert response.status_code == 404
    assert response.json == {"error": "Recipe not found."}


def test_users_cannot_see_each_others_data(client: FlaskClient) -> None:
    client.post(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN))
    client.put(f"/api/user-recipes/{RECIPE_ID}/rating", headers=login(ALICE_TOKEN), json={"stars": 5})
    client.put(f"/api/user-recipes/{RECIPE_ID}/note", headers=login(ALICE_TOKEN), json={"text": "Alice's secret."})
    client.post(f"/api/user-recipes/{RECIPE_ID}/complete", headers=login(ALICE_TOKEN))

    bob = client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=login(BOB_TOKEN)).json
    assert bob == {"recipeId": RECIPE_ID, "saved": False, "completed": False,
                   "userRating": None, "userNote": None, "noteUpdatedAt": None}
    assert client.get("/api/user-recipes/saved", headers=login(BOB_TOKEN)).json == {"recipes": []}
    # Bob cannot remove Alice's saved recipe: it is not in his list.
    assert client.delete(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(BOB_TOKEN)).status_code == 404
    assert client.get("/api/user-recipes/saved", headers=login(ALICE_TOKEN)).json["recipes"][0]["id"] == RECIPE_ID


# ----- Save Recipes and Remove Saved Recipe -----

def test_save_then_remove_saved_recipe(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    assert client.post(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN)).status_code == 200
    duplicate = client.post(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN))
    assert duplicate.status_code == 409
    assert duplicate.json == {"error": "This recipe is already in your saved recipes."}
    assert factory.user_recipes.saved == {ALICE_ID: [RECIPE_ID]}
    saved = client.get("/api/user-recipes/saved", headers=login(ALICE_TOKEN)).json["recipes"]
    assert saved == [recipe_to_json(make_recipe())]

    removed = client.delete(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN))
    assert removed.status_code == 200 and removed.json["saved"] is False
    assert client.get("/api/user-recipes/saved", headers=login(ALICE_TOKEN)).json == {"recipes": []}
    # Only the link was removed: the shared recipe can still be opened.
    assert client.get(f"/api/recipes/{RECIPE_ID}").status_code == 200

    not_saved = client.delete(f"/api/user-recipes/{RECIPE_ID}/save", headers=login(ALICE_TOKEN))
    assert not_saved.status_code == 404
    assert not_saved.json == {"error": "This recipe is not in your saved recipes."}


# ----- Add Personal Notes -----

def test_add_and_update_personal_note(client: FlaskClient) -> None:
    first = client.put(f"/api/user-recipes/{RECIPE_ID}/note", headers=login(ALICE_TOKEN), json={"text": "  Use honey.  "})
    assert first.status_code == 200 and first.json["userNote"] == "Use honey."

    client.put(f"/api/user-recipes/{RECIPE_ID}/note", headers=login(ALICE_TOKEN), json={"text": "Use maple syrup."})
    data = client.get(f"/api/user-recipes/{RECIPE_ID}/status", headers=login(ALICE_TOKEN)).json
    assert data["userNote"] == "Use maple syrup." and data["noteUpdatedAt"]


@pytest.mark.parametrize(("body", "message"), [
    ({"text": "   "}, "Write a note before saving."),
    ({"text": 42}, "Write a note before saving."),
    ({}, "Write a note before saving."),
    ({"text": "x" * 2001}, "Notes can be at most 2000 characters."),
    ([], "Request body must be a JSON object."),
])
def test_add_note_rejects_invalid_input(client: FlaskClient, factory: FakePersistenceFactory,
                                        body: Any, message: str) -> None:
    response = client.put(f"/api/user-recipes/{RECIPE_ID}/note", headers=login(ALICE_TOKEN), json=body)
    assert response.status_code == 400
    assert response.json == {"error": message}
    assert factory.user_recipes.notes == {}


# ----- The real repository against a fake Supabase REST API -----

class FakePostgrest:
    """Records the rows the repository sends to Supabase and answers reads."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "saved_recipes": [], "completed_recipes": [], "recipe_ratings": [], "personal_notes": [],
        }
        self.recipe = recipe_to_json(make_recipe())

    def respond(self, request: httpx.Request) -> httpx.Response:
        table = request.url.path.removeprefix("/rest/v1/")
        if request.method == "POST":
            assert request.url.params["on_conflict"] == "user_id,recipe_id"
            # Ratings replace the old stars; a second completion is ignored.
            expected = "merge-duplicates" if table == "recipe_ratings" else "ignore-duplicates"
            assert f"resolution={expected}" in request.headers["prefer"]
            row = json.loads(request.content)
            rows = self.tables[table]
            rows[:] = [r for r in rows if (r["user_id"], r["recipe_id"]) != (row["user_id"], row["recipe_id"])]
            rows.append(row)
            return httpx.Response(201)

        user_id = request.url.params["user_id"].removeprefix("eq.")
        if request.method == "DELETE":
            self.tables[table] = [r for r in self.tables[table] if r["user_id"] != user_id]
            return httpx.Response(204)
        rows = [r for r in self.tables[table] if r["user_id"] == user_id]
        if "portable_recipes" in unquote(request.url.params["select"]):
            return httpx.Response(200, json=[{"recipe_id": r["recipe_id"],
                                              "portable_recipes": {"recipe": self.recipe}} for r in rows])
        return httpx.Response(200, json=rows)


def test_repository_stores_rating_and_completion_for_the_right_user() -> None:
    server = FakePostgrest()
    with httpx.Client(transport=httpx.MockTransport(server.respond)) as http:
        options = ClientOptions(auto_refresh_token=False, persist_session=False, httpx_client=http)
        repository = UserRecipeRepository(DatabaseManager(create_client("https://pantry-test.invalid",
                                                                        "test-server-key", options=options)))
        alice, bob, recipe = make_user(ALICE_ID), make_user(BOB_ID), make_recipe()

        repository.save_rating(RecipeRating(alice, recipe, 3))
        repository.save_rating(RecipeRating(alice, recipe, 5))
        repository.add_completed(ALICE_ID, RECIPE_ID)

        assert server.tables["recipe_ratings"] == [{"user_id": ALICE_ID, "recipe_id": RECIPE_ID, "stars": 5}]
        assert server.tables["completed_recipes"] == [{"user_id": ALICE_ID, "recipe_id": RECIPE_ID}]
        rating = repository.find_rating(alice, recipe)
        assert rating is not None and rating.stars == 5
        assert repository.find_rating(bob, recipe) is None
        assert [r.title for r in repository.find_completed(ALICE_ID)] == ["Teriyaki Chicken"]
        assert repository.find_completed(BOB_ID) == []

        # Reset Account (AccountService) can clear one user's rows from every table.
        repository.delete_all_for_user(ALICE_ID)
        assert all(rows == [] for rows in server.tables.values())


def test_share_recipe_is_still_pending(client: FlaskClient) -> None:
    """Share Recipe (3.1.17) is not part of these use cases; the teammate's 501 stays."""
    response = client.post(f"/api/user-recipes/{RECIPE_ID}/share", headers=login(ALICE_TOKEN))
    assert response.status_code == 501
