
from __future__ import annotations

from models.user import User
from models.user_profile import UserProfile
from models.pantry import Pantry
from models.allergy import Allergy
from models.dietary_restriction import DietaryRestriction
from repositories.user_repository import UserRepository
from repositories.pantry_repository import PantryRepository


class ProfileService:
    """Manages user profiles and dietary preferences."""

    def __init__(
        self,
        user_repository: UserRepository,
        pantry_repository: PantryRepository
    ) -> None:
        self._user_repository = user_repository
        self._pantry_repository = pantry_repository

    def get_profile(self, user: User) -> UserProfile:
        stored_user = self._user_repository.find_by_id(
            user.user_id
        )

        if stored_user is None:
            raise LookupError("User not found.")

        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        return UserProfile(
            display_name=stored_user.profile.display_name,
            pantry=pantry
        )

    def update_display_name(
        self, user: User, display_name: str
    ) -> bool:
        display_name = display_name.strip()

        if not display_name:
            return False

        stored_user = self._user_repository.find_by_id(
            user.user_id
        )

        if stored_user is None:
            return False

        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        updated_profile = UserProfile(
            display_name=display_name,
            pantry=pantry
        )

        updated_user = User(
            user_id=stored_user.user_id,
            username=stored_user.username,
            email=stored_user.email,
            profile=updated_profile
        )

        self._user_repository.save(updated_user)
        return True

    def update_allergies(
        self, user: User, allergies: list[Allergy]
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        updated_pantry = Pantry(
            saved_ingredients=list(pantry.saved_ingredients),
            favorite_ingredients=list(pantry.favorite_ingredients),
            allergies=list(allergies),
            dietary_restrictions=list(pantry.dietary_restrictions),
            saved_recipes=list(pantry.saved_recipes),
            completed_recipes=list(pantry.completed_recipes)
        )

        self._pantry_repository.save(
            user.user_id, updated_pantry
        )

        return True

    def update_dietary_restrictions(
        self,
        user: User,
        restrictions: list[DietaryRestriction]
    ) -> bool:
        pantry = self._pantry_repository.find_by_user_id(
            user.user_id
        )

        updated_pantry = Pantry(
            saved_ingredients=list(pantry.saved_ingredients),
            favorite_ingredients=list(pantry.favorite_ingredients),
            allergies=list(pantry.allergies),
            dietary_restrictions=list(restrictions),
            saved_recipes=list(pantry.saved_recipes),
            completed_recipes=list(pantry.completed_recipes)
        )

        self._pantry_repository.save(
            user.user_id, updated_pantry
        )

        return True
