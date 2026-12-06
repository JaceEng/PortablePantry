import json

import pytest
from flask.testing import FlaskClient

from app import Application
from config import Config
from services.ollamaClient import OllamaClient, OllamaError


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
    monkeypatch.setattr(Config, "SUPABASE_URL", None)
    monkeypatch.setattr(Config, "SUPABASE_KEY", None)
    return Application().create_app().test_client()


@pytest.mark.parametrize("excluded_titles", [[], ["Roast Chicken"]])
def test_generated_recipe_is_available_from_details(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch, excluded_titles: list[str],
) -> None:
    prompts: list[str] = []
    generated = {
        "title": "Garlic Chicken",
        "description": "A quick dinner.",
        "foodCategory": "Stir-fry",
        "servings": 4,
        "calories": 450,
        "difficulty": 1,
        "spiceLevel": 1,
        "ingredients": [{"name": "Chicken", "quantity": 500, "unit": "g"}],
        "steps": [{"stepNumber": 1, "instructionText": "Cook the chicken."}],
    }

    def fake_reply(_client: OllamaClient, payload: dict) -> str:
        prompts.append(payload["messages"][1]["content"])
        return json.dumps({"recipes": [generated]})

    monkeypatch.setattr(OllamaClient, "_stream_reply", fake_reply)
    result = client.post("/api/recipes/generate", json={
        "ingredients": [" chicken "],
        "servings": 4,
        "filters": {"allergies": ["Eggs"], "maxCalories": 500, "maxCookTime": 30},
        "exclude": excluded_titles,
    })

    assert result.status_code == 200
    recipe, = result.json["recipes"]
    assert recipe == {**generated, "id": recipe["id"], "source": "ollama", "imageUrl": None}
    detail = client.get(f"/api/recipes/{recipe['id']}")
    assert detail.status_code == 200 and detail.json == recipe
    prompt, = prompts
    assert "these ingredients: chicken." in prompt
    assert "4 servings" in prompt and "Eggs" in prompt and "500 calories" in prompt
    assert "Total cooking time of at most 30 minutes." in prompt
    assert ("Do not repeat these recipes: Roast Chicken." in prompt) == bool(excluded_titles)


@pytest.mark.parametrize("shown_recipe_is_stored", [True, False])
def test_regeneration_uses_shown_recipes_and_saves_new_details(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch, shown_recipe_is_stored: bool,
) -> None:
    prompts: list[str] = []
    titles = iter(["Roast Chicken", "Garlic Chicken"])

    def fake_reply(_client: OllamaClient, payload: dict) -> str:
        prompts.append(payload["messages"][1]["content"])
        return json.dumps({"recipes": [{
            "title": next(titles),
            "description": "A quick dinner.",
            "foodCategory": "Stir-fry",
            "servings": 4,
            "calories": 450,
            "difficulty": 1,
            "spiceLevel": 1,
            "ingredients": [{"name": "Chicken", "quantity": 500, "unit": "g"}],
            "steps": [{"stepNumber": 1, "instructionText": "Cook the chicken."}],
        }]})

    monkeypatch.setattr(OllamaClient, "_stream_reply", fake_reply)
    query = {"ingredients": ["chicken"], "servings": 4}
    first = client.post("/api/recipes/generate", json=query)
    assert first.status_code == 200
    shown, = first.json["recipes"]

    request = {
        **query,
        "shownRecipeIds": [shown["id"]] if shown_recipe_is_stored else ["missing-recipe"],
    }
    if not shown_recipe_is_stored:
        request["exclude"] = [shown["title"]]

    second = client.post("/api/recipes/generate", json=request)
    assert second.status_code == 200
    generated, = second.json["recipes"]
    assert generated["id"] != shown["id"]
    assert "Do not repeat" not in prompts[0]
    assert "Do not repeat these recipes: Roast Chicken." in prompts[1]
    assert "4 servings" in prompts[1]
    detail = client.get(f"/api/recipes/{generated['id']}")
    assert detail.status_code == 200 and detail.json == generated


@pytest.mark.parametrize("body", [
    {"ingredients": [" "]},
    ["chicken"],
    {"ingredients": ["chicken"], "filters": {"allergies": "eggs"}},
    {"ingredients": ["chicken"], "shownRecipeIds": [1]},
    {"ingredients": ["chicken"], "filters": {"maxCookTime": 0}},
    {"ingredients": ["chicken"], "filters": {"maxCookTime": 2.5}},
])
def test_invalid_generation_input_returns_json_error(client: FlaskClient, body: object) -> None:
    result = client.post("/api/recipes/generate", json=body)
    assert result.status_code == 400 and result.json["error"]


def test_generation_failure_preserves_error_response(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(_client: OllamaClient, _payload: dict) -> str:
        raise OllamaError("Model unavailable.")

    monkeypatch.setattr(OllamaClient, "_stream_reply", fail)
    result = client.post("/api/recipes/generate", json={"ingredients": ["chicken"]})
    assert result.status_code == 500 and result.json == {"error": "Model unavailable."}

def test_regeneration_excludes_repeated_recipes(
    client: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_reply(_client, payload):
        recipes = []

        for title in [" roast chicken ", "Garlic Chicken"]:
            recipes.append({
                "title": title,
                "description": "A quick dinner.",
                "foodCategory": "Stir-fry",
                "servings": 4,
                "calories": 450,
                "difficulty": 1,
                "spiceLevel": 1,
                "ingredients": [
                    {
                        "name": "Chicken",
                        "quantity": 500,
                        "unit": "g",
                    }
                ],
                "steps": [
                    {
                        "stepNumber": 1,
                        "instructionText": "Cook the chicken.",
                    }
                ],
            })

        return json.dumps({"recipes": recipes})

    monkeypatch.setattr(
        OllamaClient, "_stream_reply", fake_reply
    )

    result = client.post("/api/recipes/generate", json={
        "ingredients": ["chicken"],
        "servings": 4,
        "exclude": ["Roast Chicken"],
    })

    assert result.status_code == 200
    assert len(result.json["recipes"]) == 1
    assert result.json["recipes"][0]["title"] == "Garlic Chicken"

@pytest.mark.parametrize(
    "filters, expected_titles",
    [
        ({}, ["Light Chicken", "Spicy Chicken", "Rich Chicken"]),
        ({"minCalories": 400}, ["Spicy Chicken", "Rich Chicken"]),
        ({"maxCalories": 500}, ["Light Chicken", "Spicy Chicken"]),
        ({"minCalories": 400, "maxCalories": 500}, ["Spicy Chicken"]),
        ({"maxDifficulty": 2}, ["Light Chicken"]),
        ({"spiceLevel": 2}, ["Light Chicken"]),
        (
            {
                "maxCalories": 500,
                "maxDifficulty": 2,
                "spiceLevel": 2,
            },
            ["Light Chicken"],
        ),
        ({"maxCalories": 100}, []),
    ],
)
def test_generated_recipes_enforce_filters(
    client: FlaskClient,
    monkeypatch: pytest.MonkeyPatch,
    filters: dict,
    expected_titles: list[str],
) -> None:
    def fake_reply(_client, payload):
        recipes = []

        recipe_data = [
            ("Light Chicken", 250, 1, 1),
            ("Spicy Chicken", 450, 3, 5),
            ("Rich Chicken", 800, 4, 3),
        ]

        for title, calories, difficulty, spice in recipe_data:
            recipes.append({
                "title": title,
                "description": "A chicken recipe.",
                "foodCategory": "Stir-fry",
                "servings": 2,
                "calories": calories,
                "difficulty": difficulty,
                "spiceLevel": spice,
                "ingredients": [
                    {
                        "name": "Chicken",
                        "quantity": 250,
                        "unit": "g",
                    }
                ],
                "steps": [
                    {
                        "stepNumber": 1,
                        "instructionText": "Cook the chicken.",
                    }
                ],
            })

        return json.dumps({"recipes": recipes})

    monkeypatch.setattr(
        OllamaClient, "_stream_reply", fake_reply
    )

    result = client.post("/api/recipes/generate", json={
        "ingredients": ["chicken"],
        "servings": 2,
        "filters": filters,
    })

    assert result.status_code == 200

    actual_titles = [
        recipe["title"]
        for recipe in result.json["recipes"]
    ]

    assert actual_titles == expected_titles