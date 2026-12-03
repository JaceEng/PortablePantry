
from __future__ import annotations

from flask import Blueprint, Response, jsonify
from services.authService import AuthService
from services.user_recipe_service import UserRecipeService
from services.recipe_service import RecipeService


class UserRecipeController:
    """Handles user-specific recipe HTTP requests."""

    def __init__(
        self,
        auth_service: AuthService,
        user_recipe_service: UserRecipeService,
        recipe_service: RecipeService
    ) -> None:
        self._auth_service = auth_service
        self._user_recipe_service = user_recipe_service
        self._recipe_service = recipe_service

        self.blueprint = Blueprint(
            "user_recipes",
            __name__,
            url_prefix="/api/user-recipes"
        )

        self.blueprint.add_url_rule(
            "/<recipe_id>/save",
            view_func=self.save_recipe,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/<recipe_id>/save",
            view_func=self.remove_saved_recipe,
            methods=["DELETE"]
        )

        self.blueprint.add_url_rule(
            "/<recipe_id>/rating",
            view_func=self.rate_recipe,
            methods=["PUT"]
        )

        self.blueprint.add_url_rule(
            "/<recipe_id>/note",
            view_func=self.add_note,
            methods=["PUT"]
        )

        self.blueprint.add_url_rule(
            "/<recipe_id>/complete",
            view_func=self.mark_completed,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/<recipe_id>/share",
            view_func=self.share_recipe,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/saved",
            view_func=self.get_saved_recipes,
            methods=["GET"]
        )

        self.blueprint.add_url_rule(
            "/completed",
            view_func=self.get_completed_recipes,
            methods=["GET"]
        )

    def save_recipe(self, recipe_id: str) -> Response:
        return self._not_implemented()

    def remove_saved_recipe(
        self, recipe_id: str
    ) -> Response:
        return self._not_implemented()

    def rate_recipe(self, recipe_id: str) -> Response:
        return self._not_implemented()

    def add_note(self, recipe_id: str) -> Response:
        return self._not_implemented()

    def mark_completed(self, recipe_id: str) -> Response:
        return self._not_implemented()

    def share_recipe(self, recipe_id: str) -> Response:
        return self._not_implemented()

    def get_saved_recipes(self) -> Response:
        return self._not_implemented()

    def get_completed_recipes(self) -> Response:
        return self._not_implemented()

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "User recipe integration is pending."
        })
        response.status_code = 501
        return response
