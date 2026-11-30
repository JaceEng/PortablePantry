import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from supabase import Client, ClientOptions, create_client

from app import Application
from config import Config
from factories import supabase_persistence_factory
from factories.supabase_persistence_factory import SupabasePersistenceFactory
from models.ingredient import Ingredient
from models.recipe import Recipe
from models.recipe_step import RecipeStep
from repositories.database_manager import DatabaseManager
from services.ollamaClient import OllamaClient


class SupabaseStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.clients: list[Client] = []
        self.unavailable = False

    def respond(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/rest/v1/portable_recipes"
        assert request.headers["apikey"] == "test-server-key"
        if self.unavailable:
            return httpx.Response(503, json={"message": "Storage unavailable."})
        if request.method == "POST":
            assert request.url.params["on_conflict"] == "id"
            for row in json.loads(request.content):
                self.rows[row["id"]] = row["recipe"]
            return httpx.Response(201)

        assert request.method == "GET"
        recipe_id = request.url.params["id"].removeprefix("eq.")
        result = self.rows.get(recipe_id)
        return httpx.Response(200, json=[{"recipe": result}] if result else [])


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Iterator[SupabaseStore]:
    store = SupabaseStore()
    monkeypatch.setattr(Config, "SUPABASE_URL", "https://pantry-test.invalid")
    monkeypatch.setattr(Config, "SUPABASE_KEY", "test-server-key")
    with httpx.Client(transport=httpx.MockTransport(store.respond)) as http:
        def connect(url: str, key: str, *, options: ClientOptions) -> Client:
            assert not options.persist_session and not options.auto_refresh_token
            options.httpx_client = http
            client = create_client(url, key, options=options)
            store.clients.append(client)
            return client

        monkeypatch.setattr(supabase_persistence_factory, "create_client", connect)
        yield store


def fake_generate(_client: OllamaClient, _query: object) -> list[dict[str, Any]]:
    return [{
        "id": "generated-id",
        "title": "Garlic Chicken",
        "description": "A quick dinner.",
        "foodCategory": "Stir-fry",
        "servings": 4,
        "calories": 450,
        "difficulty": 1,
        "spiceLevel": 1,
        "ingredients": [{"name": "Chicken", "quantity": 500, "unit": "g"}],
        "steps": [{"stepNumber": 1, "instructionText": "Cook the chicken."}],
    }]


def test_generated_recipe_can_be_read_after_application_restart(
    store: SupabaseStore, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(OllamaClient, "generate", fake_generate)
    first = Application().create_app().test_client()
    response = first.post("/api/recipes/generate", json={"ingredients": ["chicken"]})
    assert response.status_code == 200
    recipe, = response.json["recipes"]
    assert store.rows[recipe["id"]]["title"] == recipe["title"]

    restarted = Application().create_app().test_client()
    detail = restarted.get(f"/api/recipes/{recipe['id']}")
    assert detail.status_code == 200 and detail.json == recipe
    assert restarted.get("/api/recipes/unknown").status_code == 404
    assert len(store.clients) == 2


def test_generation_reports_storage_failure(
    store: SupabaseStore, monkeypatch: pytest.MonkeyPatch,
) -> None:
    store.unavailable = True
    monkeypatch.setattr(OllamaClient, "generate", fake_generate)
    client = Application().create_app().test_client()
    response = client.post("/api/recipes/generate", json={"ingredients": ["chicken"]})
    assert response.status_code == 503
    assert response.json == {"error": "Could not save recipes to Supabase."}
    assert store.rows == {}


def test_factory_shares_client_and_accepts_team_repository_builders(store: SupabaseStore) -> None:
    managers: list[DatabaseManager] = []

    def build(manager: DatabaseManager) -> DatabaseManager:
        managers.append(manager)
        return manager

    factory = SupabasePersistenceFactory(
        "https://pantry-test.invalid", "test-server-key",
        user_repository_builder=build,
        pantry_repository_builder=build,
        user_recipe_repository_builder=build,
    )
    factory.create_user_repository()
    factory.create_pantry_repository()
    factory.create_user_recipe_repository()
    assert managers[0] is managers[1] is managers[2]
    assert factory.create_client() is managers[0].get_client() is store.clients[0]
    assert len(store.clients) == 1

    repository = factory.create_recipe_repository()
    recipe = Recipe("mealdb-42", "Soup", "", "Soup", "https://example.test/soup.jpg", "themealdb",
                    4, None, None, None, [Ingredient("carrot", "Carrot", "Vegetables", 2, "")],
                    [RecipeStep(1, "Simmer.")])
    repository.save(recipe)
    saved = repository.find_by_id(recipe.recipe_id)
    assert saved is not None and saved.image_url == recipe.image_url
    assert saved.ingredients[0].ingredient_id == "carrot"
    assert saved.ingredients[0].category == "Vegetables"
