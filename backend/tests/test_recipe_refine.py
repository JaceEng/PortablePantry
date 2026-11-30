import pytest
from flask.testing import FlaskClient

from app import Application
from config import Config
from sources.meal_db_recipe_searcher import MealDbRecipeSearcher


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
    monkeypatch.setattr(Config, "SUPABASE_URL", None)
    monkeypatch.setattr(Config, "SUPABASE_KEY", None)
    return Application().create_app().test_client()


@pytest.mark.parametrize(("body", "message"), [
    ('{"recipeIds": 5}', "recipeIds must be an array."),
    ('{"recipeIds": "mealdb-123"}', "recipeIds must be an array."),
    ('{"ingredients": 5}', "ingredients must be an array."),
    ('{"filters": []}', "filters must be an object."),
    ('{"filters": {"maxMissing": 1e999}}', "maxMissing must be a non-negative integer."),
    ('{"filters": {"maxMissing": -1}}', "maxMissing must be a non-negative integer."),
    ('{"filters": {"maxMissing": 1.5}}', "maxMissing must be a non-negative integer."),
    ('{"filters": {"maxMissing": true}}', "maxMissing must be a non-negative integer."),
    ('{"filters": {"maxMissing": "2"}}', "maxMissing must be a non-negative integer."),
    ('[]', "Request body must be a JSON object."),
    ('{', "Request body must be a JSON object."),
])
def test_refine_rejects_invalid_requests(client: FlaskClient, body: str, message: str) -> None:
    response = client.post("/api/recipes/refine", data=body, content_type="application/json")
    assert response.status_code == 400
    assert response.json == {"error": message}


@pytest.mark.parametrize("max_missing", [None, 0, 2])
def test_refine_accepts_an_empty_recipe_list(client: FlaskClient, max_missing: int | None) -> None:
    response = client.post("/api/recipes/refine", json={
        "recipeIds": [], "filters": {"maxMissing": max_missing},
    })
    assert response.status_code == 200
    assert response.json == {"recipes": []}


def test_refine_still_filters_searched_recipes(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    meal = {
        "idMeal": "123",
        "strMeal": "Lemon Chicken",
        "strCategory": "Chicken",
        "strInstructions": "Cook the chicken.",
        "strIngredient1": "Chicken",
        "strMeasure1": "500g",
    }

    def fake_get(
        _searcher: MealDbRecipeSearcher, endpoint: str, _params: dict[str, str],
    ) -> list[dict[str, str]]:
        return [{"idMeal": meal["idMeal"]}] if endpoint == "filter.php" else [meal]

    monkeypatch.setattr(MealDbRecipeSearcher, "_get", fake_get)
    searched = client.get("/api/recipes/search", query_string={"ingredients": "chicken"})
    assert searched.status_code == 200
    recipe, = searched.json["recipes"]

    for category, expected in (("Chicken", [recipe]), ("Dessert", [])):
        response = client.post("/api/recipes/refine", json={
            "recipeIds": [recipe["id"]],
            "ingredients": ["chicken"],
            "filters": {"categories": [category]},
        })
        assert response.status_code == 200
        assert response.json == {"recipes": expected}
