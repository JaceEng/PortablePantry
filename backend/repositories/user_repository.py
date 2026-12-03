
from __future__ import annotations

from models.user import User
from repositories.database_manager import DatabaseManager


class UserRepository:
    """Handles persistence of users and their profiles."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def find_by_id(self, user_id: str) -> User | None:
        """Find a user by their unique ID."""
        raise NotImplementedError("User table schema is pending.")

    def find_by_email(self, email: str) -> User | None:
        """Find a user by their email address."""
        raise NotImplementedError("User table schema is pending.")

    def save(self, user: User) -> None:
        """Save or update a user and their profile."""
        raise NotImplementedError("User table schema is pending.")

    def delete(self, user_id: str) -> None:
        """Delete a user by their unique ID."""
        raise NotImplementedError("User table schema is pending.")
