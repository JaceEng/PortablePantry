
from __future__ import annotations

import httpx
from supabase_auth.errors import AuthApiError, AuthError

from models.pantry import Pantry
from models.user import User
from models.user_profile import UserProfile
from repositories.database_manager import DatabaseManager
from repositories.user_repository import UserRepository
from repositories.pantry_repository import PantryRepository
from repositories.user_recipe_repository import UserRecipeRepository
from services.authService import AuthServiceError, clean_email, clean_username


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

    # 3.1.14 Edit Account
    def edit_account(
        self, user: User, username: str, email: str
    ) -> User:
        """Changes the username and email. Supabase Auth keeps the login email
        and the username in its user metadata, and user_profiles keeps the
        copy the app reads. Raises AuthServiceError for invalid details (400)
        or a username or email that belongs to another account (409)."""
        username = clean_username(username)
        email = clean_email(email)

        taken = self._user_repository.find_by_username(username)
        if taken is not None and taken.user_id != user.user_id:
            raise AuthServiceError("That username is not available.", 409)
        taken = self._user_repository.find_by_email(email)
        if taken is not None and taken.user_id != user.user_id:
            raise AuthServiceError("An account with that email already exists.", 409)

        try:
            self._database_manager.get_client().auth.admin.update_user_by_id(
                user.user_id,
                {"email": email, "user_metadata": {"username": username}}
            )
        except AuthApiError as error:
            if error.code in ("email_exists", "user_already_exists"):
                raise AuthServiceError("An account with that email already exists.", 409) from error
            if error.status < 500:
                raise AuthServiceError("Could not update the account. Check the details.", 400) from error
            raise AuthServiceError("Supabase Auth is temporarily unavailable.", 503) from error
        except (AuthError, httpx.HTTPError) as error:
            raise AuthServiceError("Supabase Auth is temporarily unavailable.", 503) from error

        stored = self._user_repository.find_by_id(user.user_id)
        display_name = stored.profile.display_name if stored is not None else username
        updated = User(
            user_id=user.user_id,
            username=username,
            email=email,
            profile=UserProfile(display_name=display_name, pantry=user.profile.pantry)
        )
        self._user_repository.save(updated)
        return updated

    # 3.1.11 Reset Account
    def reset_account(self, user: User) -> bool:
        """Clears everything the user has saved (ingredients, favorites,
        allergies, dietary restrictions, saved and completed recipes, ratings,
        and notes) and resets the display name, but keeps the login."""
        self._user_recipe_repository.delete_all_for_user(user.user_id)
        self._pantry_repository.delete_by_user_id(user.user_id)
        stored = self._user_repository.find_by_id(user.user_id)
        username = stored.username if stored is not None else user.username
        email = stored.email if stored is not None else user.email
        self._user_repository.save(User(
            user_id=user.user_id,
            username=username,
            email=email,
            profile=UserProfile(display_name=username, pantry=Pantry([], [], [], [], [], []))
        ))
        return True

    # 3.1.3 Delete Account
    def delete_account(self, user: User) -> bool:
        """Deletes the user's data and then the Supabase Auth account, so the
        login stops working. False if Supabase Auth would not delete the account
        (the user's saved data is already gone at that point)."""
        self._user_recipe_repository.delete_all_for_user(user.user_id)
        self._pantry_repository.delete_by_user_id(user.user_id)
        self._user_repository.delete(user.user_id)
        try:
            self._database_manager.get_client().auth.admin.delete_user(user.user_id)
        except AuthApiError as error:
            return error.status == 404  # already gone
        except (AuthError, httpx.HTTPError):
            return False
        return True
