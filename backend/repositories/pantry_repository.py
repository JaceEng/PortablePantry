
from __future__ import annotations

from models.pantry import Pantry
from repositories.database_manager import DatabaseManager


class PantryRepository:
    """Handles persistence of user pantries."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def find_by_user_id(self, user_id: str) -> Pantry:
        """Retrieve the pantry belonging to a user."""
        raise NotImplementedError("Pantry table schema is pending.")

    def save(self, user_id: str, pantry: Pantry) -> None:
        """Save or update a user's pantry."""
        raise NotImplementedError("Pantry table schema is pending.")

    def delete_by_user_id(self, user_id: str) -> None:
        """Delete the pantry belonging to a user."""
        raise NotImplementedError("Pantry table schema is pending.")
