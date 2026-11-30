from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from supabase import Client

    from repositories.pantry_repository import PantryRepository
    from repositories.recipe_repository import RecipeRepository
    from repositories.user_recipe_repository import UserRecipeRepository
    from repositories.user_repository import UserRepository


class PersistenceFactory(ABC):
    @abstractmethod
    def create_client(self) -> Client:
        """Return the client shared by this factory's repositories."""

    @abstractmethod
    def create_recipe_repository(self) -> RecipeRepository:
        """Create a repository for searched and generated recipes."""

    @abstractmethod
    def create_user_repository(self) -> UserRepository:
        """Create the team's user repository."""

    @abstractmethod
    def create_pantry_repository(self) -> PantryRepository:
        """Create the team's pantry repository."""

    @abstractmethod
    def create_user_recipe_repository(self) -> UserRecipeRepository:
        """Create the team's repository for per-user recipe data."""
