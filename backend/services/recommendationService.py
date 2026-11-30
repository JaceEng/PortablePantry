from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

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
        return self._generate_and_save(query, ())

    def regenerate_recipes(self, query: RecipeQuery, shown_titles: Sequence[str]) -> list[Recipe]:
        return self._generate_and_save(query, shown_titles)

    def _generate_and_save(self, query: RecipeQuery, excluded_titles: Sequence[str]) -> list[Recipe]:
        recipes = self._generator.generate_recipes(query, excluded_titles)
        self._recipe_repository.save_all(recipes)
        return recipes
