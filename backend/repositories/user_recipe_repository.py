
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable

import httpx
from postgrest.exceptions import APIError

from models.recipe import Recipe
from models.recipe_data import recipe_from_json
from models.recipe_rating import RecipeRating
from models.personal_note import PersonalNote
from repositories.database_manager import DatabaseManager
from repositories.recipe_repository import RecipeStorageError

if TYPE_CHECKING:
    from models.user import User


class UserRecipeRepository:
    """Handles persistence of relationships between users and recipes.

    Each kind of relationship has its own Supabase table, keyed by
    (user_id, recipe_id): saved_recipes, completed_recipes, recipe_ratings,
    and personal_notes (supabase/migrations/20261203000000_user_recipe_data.sql).
    Every query is filtered by the user id, so one user's rows are never read
    or changed for another user.
    """

    _SAVED = "saved_recipes"
    _COMPLETED = "completed_recipes"
    _RATINGS = "recipe_ratings"
    _NOTES = "personal_notes"
    _ALL_TABLES = (_SAVED, _COMPLETED, _RATINGS, _NOTES)
    _RECIPE_COLUMNS = "recipe_id, portable_recipes(recipe)"

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def add_saved(self, user_id: str, recipe_id: str) -> None:
        """Add a recipe to a user's saved recipes. A second save adds no new row."""
        self._run("Could not save the recipe to your account.", lambda client: client.table(self._SAVED).upsert(
            {"user_id": user_id, "recipe_id": recipe_id},
            on_conflict="user_id,recipe_id", ignore_duplicates=True, returning="minimal",
        ).execute())

    def remove_saved(self, user_id: str, recipe_id: str) -> None:
        """Remove a recipe from a user's saved recipes. Only the link is
        deleted; the recipe itself stays in portable_recipes."""
        self._run("Could not remove the saved recipe.", lambda client: client.table(self._SAVED).delete(
            returning="minimal",
        ).eq("user_id", user_id).eq("recipe_id", recipe_id).execute())

    def find_saved(self, user_id: str) -> list[Recipe]:
        """Retrieve all recipes saved by a user, newest first."""
        return self._find_recipes(self._SAVED, "saved_at", user_id, "Could not load your saved recipes.")

    def add_completed(self, user_id: str, recipe_id: str) -> None:
        """Mark a recipe as completed by a user. A second mark adds no new row."""
        self._run("Could not mark the recipe as completed.", lambda client: client.table(self._COMPLETED).upsert(
            {"user_id": user_id, "recipe_id": recipe_id},
            on_conflict="user_id,recipe_id", ignore_duplicates=True, returning="minimal",
        ).execute())

    def find_completed(self, user_id: str) -> list[Recipe]:
        """Retrieve all recipes completed by a user, newest first."""
        return self._find_recipes(self._COMPLETED, "completed_at", user_id,
                                  "Could not load your completed recipes.")

    def save_rating(self, rating: RecipeRating) -> None:
        """Save or update a user's recipe rating (one rating per user and recipe)."""
        row = {"user_id": rating.user.user_id, "recipe_id": rating.recipe.recipe_id, "stars": rating.stars}
        self._run("Could not save your rating.", lambda client: client.table(self._RATINGS).upsert(
            row, on_conflict="user_id,recipe_id", returning="minimal",
        ).execute())

    def find_rating(self, user: User, recipe: Recipe) -> RecipeRating | None:
        """Retrieve a user's rating for a recipe.

        Takes the User and Recipe (not their ids) because RecipeRating holds
        both objects, and there is no user table yet to rebuild a User from an id.
        """
        rows = self._find_row(self._RATINGS, "stars", user, recipe, "Could not load your rating.")
        return RecipeRating(user, recipe, rows[0]["stars"]) if rows else None

    def save_note(self, note: PersonalNote) -> None:
        """Save or update a user's personal recipe note (one note per user and recipe)."""
        row = {
            "user_id": note.user.user_id,
            "recipe_id": note.recipe.recipe_id,
            "note_text": note.note_text,
            "updated_at": note.updated_at.isoformat(),
        }
        self._run("Could not save your note.", lambda client: client.table(self._NOTES).upsert(
            row, on_conflict="user_id,recipe_id", returning="minimal",
        ).execute())

    def find_note(self, user: User, recipe: Recipe) -> PersonalNote | None:
        """Retrieve a user's personal note for a recipe (see find_rating for the parameters)."""
        rows = self._find_row(self._NOTES, "note_text, updated_at", user, recipe, "Could not load your note.")
        if not rows:
            return None
        return PersonalNote(user, recipe, rows[0]["note_text"], datetime.fromisoformat(rows[0]["updated_at"]))

    def delete_all_for_user(self, user_id: str) -> None:
        """Delete all recipe relationships belonging to a user (for Reset Account).
        The shared recipes themselves are not deleted."""
        for table in self._ALL_TABLES:
            self._run("Could not delete your recipe data.", lambda client, table=table: client.table(table).delete(
                returning="minimal",
            ).eq("user_id", user_id).execute())

    # ----- Shared helpers -----

    def _find_recipes(self, table: str, order_column: str, user_id: str, message: str) -> list[Recipe]:
        """Recipes linked to the user in one table. Uses the recipe_id foreign
        key to read each recipe from portable_recipes in the same query."""
        response = self._run(message, lambda client: client.table(table).select(self._RECIPE_COLUMNS)
                             .eq("user_id", user_id).order(order_column, desc=True).execute())
        return [recipe_from_json(row["portable_recipes"]["recipe"])
                for row in response.data if row.get("portable_recipes")]

    def _find_row(self, table: str, columns: str, user: User, recipe: Recipe, message: str) -> list[dict[str, Any]]:
        response = self._run(message, lambda client: client.table(table).select(columns)
                             .eq("user_id", user.user_id).eq("recipe_id", recipe.recipe_id).limit(1).execute())
        return response.data

    def _run(self, message: str, query: Callable[[Any], Any]) -> Any:
        """Runs one query with the shared client and reports Supabase failures
        the same way RecipeRepository does (the app turns them into a 503)."""
        try:
            return query(self._db.get_client())
        except (APIError, httpx.HTTPError) as error:
            raise RecipeStorageError(message) from error
