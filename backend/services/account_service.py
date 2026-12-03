
from __future__ import annotations

from models.user import User
from repositories.database_manager import DatabaseManager
from repositories.user_repository import UserRepository
from repositories.pantry_repository import PantryRepository
from repositories.user_recipe_repository import UserRecipeRepository


class AccountService:
    """Manages account updates, resets, and deletion."""

    def __init__(
        self,
        database_manager: DatabaseManager,
        user_repository: UserRepository,
        pantry_repository: PantryRepository,
        user_recipe_repository: UserRecipeRepository
    ) -> None:
        self._database_manager = database_manager
        self._user_repository = user_repository
        self._pantry_repository = pantry_repository
        self._user_recipe_repository = user_recipe_repository

    def edit_account(
        self, user: User, username: str, email: str
    ) -> User:
        raise NotImplementedError(
            "Account update and email verification integration are pending."
        )

    def reset_account(self, user: User) -> bool:
        raise NotImplementedError(
            "Account reset and transactional persistence are pending."
        )

    def delete_account(self, user: User) -> bool:
        raise NotImplementedError(
            "Secure account deletion integration is pending."
        )
