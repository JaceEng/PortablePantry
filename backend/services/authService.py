
from __future__ import annotations

from uuid import uuid4

from models.user import User
from models.user_profile import UserProfile
from models.pantry import Pantry
from repositories.database_manager import DatabaseManager
from repositories.user_repository import UserRepository


class AuthService:
    """Manages authentication and user sessions."""

    def __init__(
        self,
        database_manager: DatabaseManager,
        user_repository: UserRepository
    ) -> None:
        self._database_manager = database_manager
        self._user_repository = user_repository

    def create_account(
        self, email: str, username: str, password: str
    ) -> User:
        raise NotImplementedError(
            "Account registration integration is pending."
        )

    def login(self, email: str, password: str) -> User:
        raise NotImplementedError(
            "Supabase login integration is pending."
        )

    def logout(self, user: User) -> bool:
        raise NotImplementedError(
            "Session logout integration is pending."
        )

    def create_guest(self) -> User:
        pantry = Pantry(
            saved_ingredients=[],
            favorite_ingredients=[],
            allergies=[],
            dietary_restrictions=[],
            saved_recipes=[],
            completed_recipes=[]
        )

        profile = UserProfile(
            display_name="Guest",
            pantry=pantry
        )

        return User(
            user_id=str(uuid4()),
            username="Guest",
            email="",
            profile=profile
        )

    def get_session_user(
        self, session_token: str
    ) -> User | None:
        raise NotImplementedError(
            "Session token verification is pending."
        )

    def change_password(
        self,
        user: User,
        old_password: str,
        new_password: str
    ) -> bool:
        raise NotImplementedError(
            "Password change integration is pending."
        )

    def reset_password(self, email: str) -> bool:
        raise NotImplementedError(
            "Password reset integration is pending."
        )
