
from __future__ import annotations

from datetime import datetime, timezone

from models.user import User
from models.recipe import Recipe
from models.recipe_rating import RecipeRating
from models.personal_note import PersonalNote
from repositories.user_recipe_repository import UserRecipeRepository


class UserRecipeService:
    """Manages a user's saved, completed, rated, and noted recipes."""

    def __init__(
        self, user_recipe_repository: UserRecipeRepository
    ) -> None:
        self._user_recipe_repository = user_recipe_repository

    def save_recipe(self, user: User, recipe: Recipe) -> bool:
        self._user_recipe_repository.add_saved(
            user.user_id, recipe.recipe_id
        )
        return True

    def remove_saved_recipe(
        self, user: User, recipe: Recipe
    ) -> bool:
        self._user_recipe_repository.remove_saved(
            user.user_id, recipe.recipe_id
        )
        return True

    def rate_recipe(
        self, user: User, recipe: Recipe, stars: int
    ) -> bool:
        if type(stars) is not int or not 1 <= stars <= 5:
            return False

        rating = RecipeRating(
            user=user,
            recipe=recipe,
            stars=stars
        )

        self._user_recipe_repository.save_rating(rating)
        return True

    def add_note(
        self, user: User, recipe: Recipe, note_text: str
    ) -> bool:
        note_text = note_text.strip()

        if not note_text:
            return False

        note = PersonalNote(
            user=user,
            recipe=recipe,
            note_text=note_text,
            updated_at=datetime.now(timezone.utc)
        )

        self._user_recipe_repository.save_note(note)
        return True

    def mark_completed(
        self, user: User, recipe: Recipe
    ) -> bool:
        self._user_recipe_repository.add_completed(
            user.user_id, recipe.recipe_id
        )
        return True

    def share_recipe(
        self, recipe: Recipe, email: str
    ) -> bool:
        raise NotImplementedError(
            "Recipe email sharing is pending."
        )

    def get_saved_recipes(self, user: User) -> list[Recipe]:
        return self._user_recipe_repository.find_saved(
            user.user_id
        )

    def get_completed_recipes(self, user: User) -> list[Recipe]:
        return self._user_recipe_repository.find_completed(
            user.user_id
        )

    def get_rating(
        self, user: User, recipe: Recipe
    ) -> RecipeRating | None:
        return self._user_recipe_repository.find_rating(
            user.user_id, recipe.recipe_id
        )

    def get_note(
        self, user: User, recipe: Recipe
    ) -> PersonalNote | None:
        return self._user_recipe_repository.find_note(
            user.user_id, recipe.recipe_id
        )

