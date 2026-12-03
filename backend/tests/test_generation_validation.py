import pytest

from app import Application
from config import Config
from routes.recommendations import GenerationFilters
from services.ollamaClient import OllamaClient


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(Config, "SUPABASE_URL", None)
    monkeypatch.setattr(Config, "SUPABASE_KEY", None)
    return Application().create_app().test_client()


@pytest.mark.parametrize(
    "filters",
    [
        {"minCalories": -1},
        {"maxCalories": -1},
        {"minCalories": 600, "maxCalories": 300},
        {"maxDifficulty": 0},
        {"maxDifficulty": 5},
        {"spiceLevel": 0},
        {"spiceLevel": 6},
        {"maxCookTime": 0},
        {"maxCookTime": -10},
    ],
)
def test_invalid_generation_filters(
    client,
    monkeypatch,
    filters,
):
    def unexpected_generation(*args, **kwargs):
        pytest.fail(
            "Invalid input should not reach Ollama."
        )

    monkeypatch.setattr(
        OllamaClient,
        "generate",
        unexpected_generation,
    )

    response = client.post(
        "/api/recipes/generate",
        json={
            "ingredients": ["chicken"],
            "filters": filters,
        },
    )

    assert response.status_code == 400
    assert response.json["error"]


@pytest.mark.parametrize(
    "filters",
    [
        {},
        {"minCalories": 0},
        {"maxCalories": 500},
        {"minCalories": 300, "maxCalories": 600},
        {"minCalories": 500, "maxCalories": 500},
        {"maxDifficulty": 1},
        {"maxDifficulty": 4},
        {"spiceLevel": 1},
        {"spiceLevel": 5},
        {"maxCookTime": 30},
    ],
)
def test_valid_generation_filters(filters):
    result = GenerationFilters.model_validate(filters)

    assert result.model_dump(
        by_alias=True,
        exclude_none=True,
    ) == filters