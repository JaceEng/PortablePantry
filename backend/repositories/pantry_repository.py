from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

import httpx
from postgrest.exceptions import APIError

from models.allergy import Allergy
from models.dietary_restriction import DietaryRestriction
from models.ingredient import Ingredient
from models.pantry import Pantry
from repositories.database_manager import DatabaseManager
from repositories.recipe_repository import RecipeStorageError


class PantryRepository:
    """Handles persistence of user pantries.

    One row per user in public.user_pantries
    (supabase/migrations/20261204000000_user_profiles_and_pantries.sql). The
    ingredients, favorites, allergies, and dietary restrictions are JSON arrays,
    so save() replaces the whole pantry with one upsert. Saved and completed
    recipes are stored by UserRecipeRepository (saved_recipes and
    completed_recipes), so a Pantry loaded here has those two lists empty.
    """

    _TABLE = "user_pantries"
    _COLUMNS = "saved_ingredients, favorite_ingredient_ids, allergies, dietary_restrictions"

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def find_by_user_id(self, user_id: str) -> Pantry:
        """Retrieve the pantry belonging to a user. A user with no row yet
        has an empty pantry."""
        response = self._run("Could not load your pantry.", lambda client: client.table(self._TABLE)
                             .select(self._COLUMNS).eq("user_id", user_id).limit(1).execute())
        if not response.data:
            return Pantry([], [], [], [], [], [])
        return self._to_pantry(response.data[0])

    def save(self, user_id: str, pantry: Pantry) -> None:
        """Save or update a user's pantry."""
        saved_ids = {item.ingredient_id for item in pantry.saved_ingredients}
        row = {
            "user_id": user_id,
            "saved_ingredients": [self._ingredient_to_json(item) for item in pantry.saved_ingredients],
            # A favorite must be one of the saved ingredients.
            "favorite_ingredient_ids": list(dict.fromkeys(
                item.ingredient_id for item in pantry.favorite_ingredients if item.ingredient_id in saved_ids
            )),
            "allergies": [{"id": item.allergy_id, "name": item.name} for item in pantry.allergies],
            "dietary_restrictions": [
                {"id": item.restriction_id, "name": item.name} for item in pantry.dietary_restrictions
            ],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._run("Could not save your pantry.", lambda client: client.table(self._TABLE).upsert(
            row, on_conflict="user_id", returning="minimal",
        ).execute())

    def delete_by_user_id(self, user_id: str) -> None:
        """Delete the pantry belonging to a user."""
        self._run("Could not delete your pantry.", lambda client: client.table(self._TABLE).delete(
            returning="minimal",
        ).eq("user_id", user_id).execute())

    # ----- Helpers -----

    @classmethod
    def _to_pantry(cls, row: dict[str, Any]) -> Pantry:
        ingredients = [cls._ingredient_from_json(item) for item in row.get("saved_ingredients") or []]
        favorite_ids = set(row.get("favorite_ingredient_ids") or [])
        return Pantry(
            saved_ingredients=ingredients,
            favorite_ingredients=[item for item in ingredients if item.ingredient_id in favorite_ids],
            allergies=[Allergy(str(item.get("id", "")), item["name"]) for item in row.get("allergies") or []],
            dietary_restrictions=[
                DietaryRestriction(str(item.get("id", "")), item["name"])
                for item in row.get("dietary_restrictions") or []
            ],
            saved_recipes=[],
            completed_recipes=[],
        )

    @staticmethod
    def _ingredient_to_json(item: Ingredient) -> dict[str, Any]:
        return {
            "id": item.ingredient_id,
            "name": item.name,
            "category": item.category,
            "quantity": item.quantity,
            "unit": item.unit,
        }

    @staticmethod
    def _ingredient_from_json(item: dict[str, Any]) -> Ingredient:
        return Ingredient(
            ingredient_id=str(item["id"]),
            name=item["name"],
            category=item.get("category") or "",
            quantity=float(item.get("quantity") or 0),
            unit=item.get("unit") or "",
        )

    def _run(self, message: str, query: Callable[[Any], Any]) -> Any:
        try:
            return query(self._db.get_client())
        except (APIError, httpx.HTTPError) as error:
            raise RecipeStorageError(message) from error
