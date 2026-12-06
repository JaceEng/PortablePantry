"""
Jace Engbert
Test cases for:
    - Search Recipies by Ingredients
    - Filter Search Results
    
MealDB is replaced by fake so the tests need no internet."""
from typing import Any, Dict, List

import pytest
from flask.testing import FlaskClient

from app import Application
from config import Config
from models.ingredient import Ingredient
from sources.meal_db_recipe_searcher import MealDbRecipeSearcher
from sources.recipe_searcher import RecipeSearchError
from filters.pantry_ingredient_filter import PantryIngredientFilter

MEALS: Dict[str, Dict[str, str]] = {
    "1": {"idMeal": "1", "strMeal": "Garlic Chicken", "strCategory": "Chicken",
          "strInstructions": "Cook it.",
          "strIngredient1": "Chicken", "strMeasure1": "500g",
          "strIngredient2": "Garlic", "strMeasure2": "3 cloves",
          "strIngredient3": "Lemon", "strMeasure3": "1",
          "strIngredient4": "Salt", "strMeasure4": "pinch"},
    "2": {"idMeal": "2", "strMeal": "Roast Chicken", "strCategory": "Chicken",
          "strInstructions": "Roast it.",
          "strIngredient1": "Chicken", "strMeasure1": "1 whole"},
    "3": {"idMeal": "3", "strMeal": "Tomato Soup", "strCategory": "Starter",
          "strInstructions": "Simmer it.",
          "strIngredient1": "Tomato", "strMeasure1": "6"},
}

BY_INGREDIENT: Dict[str, List[str]] = {"chicken": ["1", "2"], "garlic": ["1"], "tomato": ["3"]}

def fake_get(_searcher: MealDbRecipeSearcher, endpoint: str, params: 
             Dict[str,str]) -> List[Dict[str, Any]]:
        if endpoint == "filter.php":
                return [{"idMeal": i } for i in BY_INGREDIENT.get(params["i"].lower(), [])]
        return [MEALS[params["i"]]]

@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
        monkeypatch.setattr(Config, "SUPABASE_URL", None)
        monkeypatch.setattr(Config, "SUPABASE_KEY", None)
        monkeypatch.setattr(MealDbRecipeSearcher, "_get", fake_get)
        return Application().create_app().test_client()

def search(client: FlaskClient, ingredients: str):
        return client.get("/api/recipes/search", query_string={"ingredients": ingredients})

#Use Case 1: Search Recipes by Ingredients

def test_valid_ingredients_return_best_matches_first(client: FlaskClient) -> None:
        response = search(client, "chicken, garlic")
        assert response.status_code == 200
        titles = [r["title"] for r in response.json["recipes"]]
        assert titles == ["Garlic Chicken", "Roast Chicken"]

@pytest.mark.parametrize("text", ["", "  ", " , , "])
def test_empty_input_is_rejected(client: FlaskClient, text: str) -> None:
    response = search(client, text)
    assert response.status_code == 400
    assert response.json == {"error": "Enter at least one ingredient to search for."}

def test_unknown_ingredient_finds_nothing(client: FlaskClient) -> None:
       response = search(client, "xyzzy")
       assert response.status_code == 200
       assert response.json == {"recipes": []}

def test_plural_finds_singular_recipes(client: FlaskClient) -> None:
       response = search(client, "tomatoes")
       assert [r["title"] for r in response.json["recipes"]] == ["Tomato Soup"]

def test_mealdb_unreachable(client: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
       def offline(*_args: Any) -> List[Dict[str, Any]]:
              raise RecipeSearchError("Could not reach TheMealDB. Check your internet connection.")
       monkeypatch.setattr(MealDbRecipeSearcher, "_get", offline)
       response = search(client, "chicken")
       assert response.status_code == 502
       assert "TheMealDB" in response.json["error"]

#Use Case 2: Filter Search Results
def refine(client: FlaskClient, max_missing: Any):
       ids = [r["id"] for r in search(client, "chicken").json["recipes"]]
       return client.post("/api/recipes/refine", json = {
              "recipeIds": ids, "ingredients": ["chicken"], "filters": {"maxMissing": max_missing},
       })

@pytest.mark.parametrize("max_missing", [-1, 1.5, "two", True])
def test_invalid_max_missing_is_rejected(client: FlaskClient, max_missing: Any) -> None:
       response = refine(client, max_missing)
       assert response.status_code == 400
       assert response.json == {"error": "maxMissing must be a non-negative integer."}

@pytest.mark.parametrize(("max_missing", "expected"), [
       (0, ["Roast Chicken"]),
       (1, ["Roast Chicken"]),
       (2, ["Roast Chicken", "Garlic Chicken"]),
       (3, ["Roast Chicken", "Garlic Chicken"]),
])
def test_max_missing_boundaries(client: FlaskClient, max_missing: int, expected: List[str]) -> None:
       response = refine(client, max_missing)
       assert response.status_code == 200
       assert [r["title"] for r in response.json["recipes"]] == expected

@pytest.fixture
def pantry_filter() -> PantryIngredientFilter:
    return PantryIngredientFilter([Ingredient("1", "chicken", "Meat", 1.0, "lb")], max_missing=0)


def test_tc2_3_path1_staple_is_always_available(pantry_filter: PantryIngredientFilter) -> None:
    assert pantry_filter._have("Salt") is True


def test_tc2_4_path2_ingredient_in_pantry_is_available(pantry_filter: PantryIngredientFilter) -> None:
    assert pantry_filter._have("Chicken Breast") is True


def test_tc2_5_path3_ingredient_not_in_pantry_is_missing(pantry_filter: PantryIngredientFilter) -> None:
    assert pantry_filter._have("Garlic") is False