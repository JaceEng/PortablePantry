from __future__ import annotations

from collections.abc import Callable
from functools import cached_property
from typing import TYPE_CHECKING, TypeVar

from supabase import Client, ClientOptions, create_client

from factories.persistence_factory import PersistenceFactory
from repositories.database_manager import DatabaseManager
from repositories.recipe_repository import RecipeRepository

if TYPE_CHECKING:
    from repositories.pantry_repository import PantryRepository
    from repositories.user_recipe_repository import UserRecipeRepository
    from repositories.user_repository import UserRepository

Repository = TypeVar("Repository")


class SupabasePersistenceFactory(PersistenceFactory):
    def __init__(
        self,
        url: str,
        key: str,
        *,
        user_repository_builder: Callable[[DatabaseManager], UserRepository] | None = None,
        pantry_repository_builder: Callable[[DatabaseManager], PantryRepository] | None = None,
        user_recipe_repository_builder: Callable[[DatabaseManager], UserRecipeRepository] | None = None,
    ) -> None:
        self._url = url
        self._key = key
        self._user_repository_builder = user_repository_builder
        self._pantry_repository_builder = pantry_repository_builder
        self._user_recipe_repository_builder = user_recipe_repository_builder
        self._database_manager = DatabaseManager(self.create_client())

    @cached_property
    def _client(self) -> Client:
        return self._new_client()

    def _new_client(self) -> Client:
        return create_client(
            self._url, self._key,
            options=ClientOptions(auto_refresh_token=False, persist_session=False),
        )

    def create_client(self) -> Client:
        return self._client

    def create_auth_client(self) -> Client:
        """Create an isolated client for an authentication request."""
        return self._new_client()

    def create_recipe_repository(self) -> RecipeRepository:
        return RecipeRepository(self._database_manager)

    def create_user_repository(self) -> UserRepository:
        return self._build_repository(self._user_repository_builder, "UserRepository")

    def create_pantry_repository(self) -> PantryRepository:
        return self._build_repository(self._pantry_repository_builder, "PantryRepository")

    def create_user_recipe_repository(self) -> UserRecipeRepository:
        return self._build_repository(self._user_recipe_repository_builder, "UserRecipeRepository")

    def _build_repository(
        self, builder: Callable[[DatabaseManager], Repository] | None, name: str,
    ) -> Repository:
        if builder is None:
            raise NotImplementedError(f"Provide the team's {name} constructor when creating the factory.")
        return builder(self._database_manager)
