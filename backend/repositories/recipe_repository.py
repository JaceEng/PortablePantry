from __future__ import annotations

from typing import Any

import httpx
from postgrest.exceptions import APIError

from models.recipe import Recipe
from models.recipe_data import recipe_from_json, recipe_to_json
from repositories.database_manager import DatabaseManager


class RecipeStorageError(Exception):
    """A configured recipe store could not be reached or queried."""


class RecipeRepository:
    """Stores recipes in Supabase or in memory for local guest development."""

    _TABLE = "portable_recipes"

    def __init__(self, database_manager: DatabaseManager | None = None) -> None:
        self._database_manager = database_manager
        self._recipes: dict[str, Recipe] = {}

    def find_by_id(self, recipe_id: str) -> Recipe | None:
        if self._database_manager is None:
            return self._recipes.get(recipe_id)

        try:
            client = self._database_manager.get_client()
            rows = client.table(self._TABLE).select("recipe").eq("id", recipe_id).limit(1).execute().data
        except (APIError, httpx.HTTPError) as error:
            raise RecipeStorageError("Could not load the recipe from Supabase.") from error
        return recipe_from_json(rows[0]["recipe"]) if rows else None

    def save(self, recipe: Recipe) -> None:
        self.save_all([recipe])

    def save_all(self, recipes: list[Recipe]) -> None:
        by_id = {recipe.recipe_id: recipe for recipe in recipes}
        if self._database_manager is None:
            self._recipes.update(by_id)
        elif by_id:
            rows = [self._to_row(recipe) for recipe in by_id.values()]
            try:
                client = self._database_manager.get_client()
                client.table(self._TABLE).upsert(rows, on_conflict="id", returning="minimal").execute()
            except (APIError, httpx.HTTPError) as error:
                raise RecipeStorageError("Could not save recipes to Supabase.") from error

    @staticmethod
    def _to_row(recipe: Recipe) -> dict[str, Any]:
        data = recipe_to_json(recipe)
        for item, ingredient in zip(data["ingredients"], recipe.ingredients):
            item.update(id=ingredient.ingredient_id, category=ingredient.category)
        return {"id": recipe.recipe_id, "recipe": data}
