from __future__ import annotations

from typing import TYPE_CHECKING

from filters.filter import Filter

if TYPE_CHECKING:
    from models.recipe import Recipe


class CookMethodFilter(Filter):
    """Keeps generated recipes that report the selected primary cooking method."""

    def __init__(self, cook_method: str) -> None:
        self._cook_method = cook_method.strip().casefold()

    def apply(self, recipes: list[Recipe]) -> list[Recipe]:
        return [
            recipe for recipe in recipes
            if recipe.cook_method is not None and recipe.cook_method.strip().casefold() == self._cook_method
        ]
