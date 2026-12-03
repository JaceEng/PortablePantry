
from __future__ import annotations

from models.recipe import Recipe
from models.recipe_rating import RecipeRating
from models.personal_note import PersonalNote
from repositories.database_manager import DatabaseManager


class UserRecipeRepository:
    """Handles persistence of relationships between users and recipes."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def add_saved(self, user_id: str, recipe_id: str) -> None:
        """Add a recipe to a user's saved recipes."""
        raise NotImplementedError("User-recipe table schema is pending.")

    def remove_saved(self, user_id: str, recipe_id: str) -> None:
        """Remove a recipe from a user's saved recipes."""
        raise NotImplementedError("User-recipe table schema is pending.")

    def find_saved(self, user_id: str) -> list[Recipe]:
        """Retrieve all recipes saved by a user."""
        raise NotImplementedError("User-recipe table schema is pending.")

    def add_completed(self, user_id: str, recipe_id: str) -> None:
        """Mark a recipe as completed by a user."""
        raise NotImplementedError("User-recipe table schema is pending.")

    def find_completed(self, user_id: str) -> list[Recipe]:
        """Retrieve all recipes completed by a user."""
        raise NotImplementedError("User-recipe table schema is pending.")

    def save_rating(self, rating: RecipeRating) -> None:
        """Save or update a user's recipe rating."""
        raise NotImplementedError("Recipe rating storage is pending.")

    def find_rating(
        self, user_id: str, recipe_id: str
    ) -> RecipeRating | None:
        """Retrieve a user's rating for a recipe."""
        raise NotImplementedError("Recipe rating storage is pending.")

    def save_note(self, note: PersonalNote) -> None:
        """Save or update a user's personal recipe note."""
        raise NotImplementedError("Personal note storage is pending.")

    def find_note(
        self, user_id: str, recipe_id: str
    ) -> PersonalNote | None:
        """Retrieve a user's personal note for a recipe."""
        raise NotImplementedError("Personal note storage is pending.")

    def delete_all_for_user(self, user_id: str) -> None:
        """Delete all recipe relationships belonging to a user."""
        raise NotImplementedError("User-recipe table schema is pending.")
