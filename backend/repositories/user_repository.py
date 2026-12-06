from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

import httpx
from postgrest.exceptions import APIError

from models.pantry import Pantry
from models.user import User
from models.user_profile import UserProfile
from repositories.database_manager import DatabaseManager
from repositories.recipe_repository import RecipeStorageError


class UserRepository:
    """Handles persistence of users and their profiles.

    Rows live in public.user_profiles
    (supabase/migrations/20261204000000_user_profiles_and_pantries.sql), keyed by
    the Supabase Auth user id. Passwords stay in Supabase Auth. The pantry is
    stored by PantryRepository, so a User returned here carries an empty Pantry;
    ProfileService loads the real one when it needs it.
    """

    _TABLE = "user_profiles"
    _COLUMNS = "user_id, username, email, display_name"

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def find_by_id(self, user_id: str) -> User | None:
        """Find a user by their unique ID."""
        return self._find_one("user_id", user_id)

    def find_by_email(self, email: str) -> User | None:
        """Find a user by their email address (case does not matter)."""
        return self._find_one("email", email.strip().lower())

    def find_by_username(self, username: str) -> User | None:
        """Find a user by username (case does not matter), to check that a
        new or changed username is still available."""
        username = username.strip()
        response = self._run("Could not check the username.", lambda client: client.table(self._TABLE)
                             .select(self._COLUMNS).ilike("username", self._escape_like(username))
                             .limit(1).execute())
        return self._to_user(response.data[0]) if response.data else None

    def save(self, user: User) -> None:
        """Save or update a user and their profile's display name."""
        row = {
            "user_id": user.user_id,
            "username": user.username.strip(),
            "email": user.email.strip().lower(),
            "display_name": user.profile.display_name.strip(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._run("Could not save your account.", lambda client: client.table(self._TABLE).upsert(
            row, on_conflict="user_id", returning="minimal",
        ).execute())

    def delete(self, user_id: str) -> None:
        """Delete a user's profile row by their unique ID."""
        self._run("Could not delete your account.", lambda client: client.table(self._TABLE).delete(
            returning="minimal",
        ).eq("user_id", user_id).execute())

    # ----- Helpers -----

    def _find_one(self, column: str, value: str) -> User | None:
        if not value:
            return None
        response = self._run("Could not load your account.", lambda client: client.table(self._TABLE)
                             .select(self._COLUMNS).eq(column, value).limit(1).execute())
        return self._to_user(response.data[0]) if response.data else None

    @staticmethod
    def _to_user(row: dict[str, Any]) -> User:
        pantry = Pantry([], [], [], [], [], [])
        return User(
            user_id=str(row["user_id"]),
            username=row["username"],
            email=row.get("email") or "",
            profile=UserProfile(display_name=row["display_name"], pantry=pantry),
        )

    @staticmethod
    def _escape_like(value: str) -> str:
        """ilike treats % and _ as wildcards; match them literally instead."""
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def _run(self, message: str, query: Callable[[Any], Any]) -> Any:
        """Runs one query with the shared client. Supabase failures become
        RecipeStorageError, which the app turns into a 503 like the other repositories."""
        try:
            return query(self._db.get_client())
        except (APIError, httpx.HTTPError) as error:
            raise RecipeStorageError(message) from error
