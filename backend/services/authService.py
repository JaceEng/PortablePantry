
from __future__ import annotations

from uuid import uuid4

from supabase_auth.errors import AuthError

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
        """The user that owns this Supabase access token, or None when the
        token is missing, expired, or not valid.

        Supabase Auth checks the token on its server, so a user id sent by
        the browser is never trusted.
        """
        if not session_token:
            return None
        try:
            response = self._database_manager.get_client().auth.get_user(
                session_token
            )
        except AuthError:
            return None
        if response is None or response.user is None:
            return None

        auth_user = response.user
        email = auth_user.email or ""
        metadata = auth_user.user_metadata or {}
        username = str(metadata.get("username") or email.split("@")[0])
        # UserRepository.find_by_id is still pending, so the User is built
        # from the verified Supabase Auth user. The user-recipe features only
        # need its id. When UserRepository is done, it can load the profile.
        pantry = Pantry(
            saved_ingredients=[],
            favorite_ingredients=[],
            allergies=[],
            dietary_restrictions=[],
            saved_recipes=[],
            completed_recipes=[]
        )
        return User(
            user_id=auth_user.id,
            username=username,
            email=email,
            profile=UserProfile(display_name=username, pantry=pantry)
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
