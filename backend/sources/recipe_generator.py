from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.recipe import Recipe
    from models.recipe_query import RecipeQuery


class RecipeGenerationError(Exception):
    """The recipe source could not generate usable results."""


class RecipeGenerator(ABC):
    @abstractmethod
    def generate_recipes(self, query: RecipeQuery, excluded_titles: Sequence[str] = ()) -> list[Recipe]:
        """Generate recipes using the query and avoid the excluded titles."""
