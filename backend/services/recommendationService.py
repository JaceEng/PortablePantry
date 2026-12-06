from __future__ import annotations

from typing import TYPE_CHECKING

from filters.calorie_filter import CalorieFilter
from filters.cook_method_filter import CookMethodFilter
from filters.difficulty_filter import DifficultyFilter
from filters.spice_level_filter import SpiceLevelFilter

if TYPE_CHECKING:
    from factories.recipe_generator_factory import RecipeGeneratorFactory
    from models.recipe import Recipe
    from models.recipe_query import RecipeQuery
    from repositories.recipe_repository import RecipeRepository


class RecommendationService:
    def __init__(
        self,
        generator_factory: RecipeGeneratorFactory,
        recipe_repository: RecipeRepository,
        generator_type: str = "ollama",
    ) -> None:
        self._generator = generator_factory.create_generator(generator_type)
        self._recipe_repository = recipe_repository

    def generate_recipes(self, query: RecipeQuery) -> list[Recipe]:
        recipes = self._generator.generate_recipes(query)

        excluded_titles = {
            title.strip().casefold()
            for title in query.excluded_titles
        }

        recipes = [
            recipe for recipe in recipes
            if recipe.title.strip().casefold() not in excluded_titles
        ]

        settings = query.generation_settings

        cook_method = settings.get("cookMethod")
        if isinstance(cook_method, str) and cook_method:
            recipes = CookMethodFilter(cook_method).apply(recipes)

        min_calories = settings.get("minCalories")
        max_calories = settings.get("maxCalories")

        if min_calories is not None or max_calories is not None:
            recipes = CalorieFilter(
                min_calories, max_calories
            ).apply(recipes)

        max_difficulty = settings.get("maxDifficulty")

        if max_difficulty is not None:
            recipes = DifficultyFilter(
                max_difficulty
            ).apply(recipes)

        max_spice_level = settings.get("spiceLevel")

        if max_spice_level is not None:
            recipes = SpiceLevelFilter(
                max_spice_level
            ).apply(recipes)

        self._recipe_repository.save_all(recipes)
        return recipes

    def regenerate_recipes(self, query: RecipeQuery, shown: list[Recipe]) -> list[Recipe]:
        titles = [recipe.title for recipe in shown]
        excluded_titles = tuple(dict.fromkeys((*query.excluded_titles, *titles)))
        return self.generate_recipes(query.with_excluded_titles(excluded_titles))

    def find_shown_recipes(self, recipe_ids: list[str]) -> list[Recipe]:
        matches = map(self._recipe_repository.find_by_id, dict.fromkeys(recipe_ids))
        return [recipe for recipe in matches if recipe is not None]
