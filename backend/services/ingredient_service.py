
from __future__ import annotations

from models.ingredient import Ingredient
from models.pantry import Pantry
from models.user import User
from repositories.pantry_repository import PantryRepository


class IngredientService:
    """Manages ingredients and favorites in a user's pantry."""

    def __init__(
        self, pantry_repository: PantryRepository
    ) -> None:
        self._pantry_repository = pantry_repository

    def add_ingredient(
        self, user: User, ingredient: Ingredient
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        ingredients = list(pantry.saved_ingredients)

        if any(
            item.ingredient_id == ingredient.ingredient_id
            for item in ingredients
        ):
            return False

        ingredients.append(ingredient)

        self._save_pantry(
            user, pantry, ingredients,
            list(pantry.favorite_ingredients)
        )

        return True

    def remove_ingredient(
        self, user: User, ingredient_id: str
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        ingredients = [
            item for item in pantry.saved_ingredients
            if item.ingredient_id != ingredient_id
        ]

        if len(ingredients) == len(pantry.saved_ingredients):
            return False

        favorites = [
            item for item in pantry.favorite_ingredients
            if item.ingredient_id != ingredient_id
        ]

        self._save_pantry(
            user, pantry, ingredients, favorites
        )

        return True

    def edit_ingredient(
        self, user: User, ingredient: Ingredient
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        if not any(
            item.ingredient_id == ingredient.ingredient_id
            for item in pantry.saved_ingredients
        ):
            return False

        ingredients = [
            ingredient
            if item.ingredient_id == ingredient.ingredient_id
            else item
            for item in pantry.saved_ingredients
        ]

        favorites = [
            ingredient
            if item.ingredient_id == ingredient.ingredient_id
            else item
            for item in pantry.favorite_ingredients
        ]

        self._save_pantry(
            user, pantry, ingredients, favorites
        )

        return True

    def get_ingredients(
        self, user: User
    ) -> list[Ingredient]:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        return list(pantry.saved_ingredients)

    def get_favorites(self, user: User) -> list[Ingredient]:
        pantry = self._pantry_repository.find_by_user_id(user.user_id)
        return list(pantry.favorite_ingredients)

    def mark_favorite(
        self, user: User, ingredient_id: str
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        favorites = list(pantry.favorite_ingredients)

        if any(
            item.ingredient_id == ingredient_id
            for item in favorites
        ):
            return False

        for ingredient in pantry.saved_ingredients:
            if ingredient.ingredient_id == ingredient_id:
                favorites.append(ingredient)

                self._save_pantry(
                    user,
                    pantry,
                    list(pantry.saved_ingredients),
                    favorites
                )

                return True

        return False

    def unmark_favorite(
        self, user: User, ingredient_id: str
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        favorites = [
            item for item in pantry.favorite_ingredients
            if item.ingredient_id != ingredient_id
        ]

        if len(favorites) == len(pantry.favorite_ingredients):
            return False

        self._save_pantry(
            user,
            pantry,
            list(pantry.saved_ingredients),
            favorites
        )

        return True

    def _save_pantry(
        self,
        user: User,
        pantry: Pantry,
        ingredients: list[Ingredient],
        favorites: list[Ingredient]
    ) -> None:
        """Build and save a replacement Pantry object."""

        updated_pantry = Pantry(
            saved_ingredients=ingredients,
            favorite_ingredients=favorites,
            allergies=list(pantry.allergies),
            dietary_restrictions=list(
                pantry.dietary_restrictions
            ),
            saved_recipes=list(pantry.saved_recipes),
            completed_recipes=list(pantry.completed_recipes)
        )

        self._pantry_repository.save(
            user.user_id, updated_pantry
        )
