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
        "filters": {"allergies": ["Eggs"], "maxCalories": 500},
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
    assert ("Do not repeat these recipes: Roast Chicken." in prompt) == bool(excluded_titles)


@pytest.mark.parametrize("body", [
    {"ingredients": [" "]},
    ["chicken"],
    {"ingredients": ["chicken"], "filters": {"allergies": "eggs"}},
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
