from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from models.ingredient import Ingredient
from models.recipe import Recipe
from models.recipe_step import RecipeStep
from services.ollamaClient import OllamaClient, OllamaError
from sources.recipe_generator import RecipeGenerationError, RecipeGenerator

if TYPE_CHECKING:
    from models.recipe_query import RecipeQuery


class OllamaRecipeGenerator(RecipeGenerator):
    def __init__(self, client: OllamaClient) -> None:
        self._client = client

    def generate_recipes(self, query: RecipeQuery, excluded_titles: Sequence[str] = ()) -> list[Recipe]:
        try:
            results = self._client.generate({
                "ingredients": [ingredient.name for ingredient in query.ingredients],
                "filters": query.generation_settings,
                "servings": query.portion_size,
                "exclude": list(excluded_titles),
            })
        except OllamaError as error:
            raise RecipeGenerationError(str(error)) from error

        return [self._to_recipe(result) for result in results]

    @staticmethod
    def _to_recipe(result: dict[str, Any]) -> Recipe:
        return Recipe(
            recipe_id=result["id"],
            title=result["title"],
            description=result["description"],
            category=result["foodCategory"],
            image_url=None,
            source="ollama",
            servings=result["servings"],
            calories=result["calories"],
            difficulty=result["difficulty"],
            spice_level=result["spiceLevel"],
            ingredients=[
                Ingredient("", item["name"], "", item["quantity"], item["unit"])
                for item in result["ingredients"]
            ],
            steps=[RecipeStep(step["stepNumber"], step["instructionText"]) for step in result["steps"]],
        )
