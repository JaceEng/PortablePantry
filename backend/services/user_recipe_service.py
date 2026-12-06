
from __future__ import annotations

from datetime import datetime, timezone

from models.user import User
from models.recipe import Recipe
from models.recipe_rating import RecipeRating
from models.personal_note import PersonalNote
from repositories.user_recipe_repository import UserRecipeRepository


class UserRecipeService:
    """Manages a user's saved, completed, rated, and noted recipes.

    An action returns False when an SRS precondition is not met (for example,
    the recipe is already saved), and raises ValueError when the input itself
    is invalid. UserRecipeController turns these into HTTP responses.
    """

    MIN_STARS = 1
    MAX_STARS = 5
    MAX_NOTE_LENGTH = 2000  # matches maxlength on the recipe page's note box

    def __init__(
        self, user_recipe_repository: UserRecipeRepository
    ) -> None:
        self._user_recipe_repository = user_recipe_repository

    # 3.1.4 Save Recipes
    def save_recipe(self, user: User, recipe: Recipe) -> bool:
        """False if the recipe is already saved, so no duplicate is added."""
        if self.is_saved(user, recipe):
            return False
        self._user_recipe_repository.add_saved(
            user.user_id, recipe.recipe_id
        )
        return True

    # 3.1.26 Remove Saved Recipe
    def remove_saved_recipe(
        self, user: User, recipe: Recipe
    ) -> bool:
        """False if the recipe is not in the user's saved recipes."""
        if not self.is_saved(user, recipe):
            return False
        self._user_recipe_repository.remove_saved(
            user.user_id, recipe.recipe_id
        )
        return True

    # 3.1.20 Rate Recipe
    def rate_recipe(
        self, user: User, recipe: Recipe, stars: int
    ) -> bool:
        """Saves or replaces the user's rating. The SRS says users rate a
        saved recipe, so this returns False if the recipe is not saved."""
        # bool is a subclass of int in Python, so True/False are rejected too.
        if type(stars) is not int or not self.MIN_STARS <= stars <= self.MAX_STARS:
            raise ValueError(
                f"Rating must be a whole number from {self.MIN_STARS} to {self.MAX_STARS}."
            )
        if not self.is_saved(user, recipe):
            return False

        rating = RecipeRating(
            user=user,
            recipe=recipe,
            stars=stars
        )

        self._user_recipe_repository.save_rating(rating)
        return True

    # 3.1.29 Add Personal Notes
    def add_note(
        self, user: User, recipe: Recipe, note_text: str
    ) -> bool:
        """Saves or replaces the user's private note on the recipe."""
        if not isinstance(note_text, str) or not note_text.strip():
            raise ValueError("Write a note before saving.")
        note_text = note_text.strip()
        if len(note_text) > self.MAX_NOTE_LENGTH:
            raise ValueError(f"Notes can be at most {self.MAX_NOTE_LENGTH} characters.")

        note = PersonalNote(
            user=user,
            recipe=recipe,
            note_text=note_text,
            updated_at=datetime.now(timezone.utc)
        )

        self._user_recipe_repository.save_note(note)
        return True

    # 3.1.30 Mark Recipe as Completed (follows the sequence diagram)
    def mark_completed(
        self, user: User, recipe: Recipe
    ) -> bool:
        """False if the recipe is already completed."""
        if self.is_completed(user, recipe):
            return False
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
        return self._user_recipe_repository.find_rating(user, recipe)

    def get_note(
        self, user: User, recipe: Recipe
    ) -> PersonalNote | None:
        return self._user_recipe_repository.find_note(user, recipe)

    def is_saved(self, user: User, recipe: Recipe) -> bool:
        return self._contains(self.get_saved_recipes(user), recipe)

    def is_completed(self, user: User, recipe: Recipe) -> bool:
        return self._contains(self.get_completed_recipes(user), recipe)

    @staticmethod
    def _contains(recipes: list[Recipe], recipe: Recipe) -> bool:
        return any(item.recipe_id == recipe.recipe_id for item in recipes)
