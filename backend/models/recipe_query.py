from __future__ import annotations

from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from filters.filter import Filter
    from models.ingredient import Ingredient


class RecipeQuery:
    """Everything needed for one generate request."""

    def __init__(
        self,
        ingredients: List[Ingredient],
        filters: List[Filter],
        portion_size: int,
        *,
        generation_settings: dict[str, object] | None = None,
        excluded_titles: tuple[str, ...] = (),
    ) -> None:
        self._ingredients: List[Ingredient] = ingredients
        self._filters: List[Filter] = filters
        self._portion_size: int = portion_size
        self._generation_settings: dict[str, object] = dict(generation_settings or {})
        self._excluded_titles = excluded_titles

    @property
    def ingredients(self) -> List[Ingredient]:
        return self._ingredients

    @property
    def filters(self) -> List[Filter]:
        return self._filters

    @property
    def portion_size(self) -> int:
        return self._portion_size

    @property
    def generation_settings(self) -> dict[str, object]:
        """Settings the generator uses to build its prompt."""
        return self._generation_settings

    @property
    def excluded_titles(self) -> tuple[str, ...]:
        return self._excluded_titles

    def with_excluded_titles(self, titles: tuple[str, ...]) -> RecipeQuery:
        return RecipeQuery(
            self.ingredients,
            self.filters,
            self.portion_size,
            generation_settings=self.generation_settings,
            excluded_titles=titles,
        )
