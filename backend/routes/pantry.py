
from __future__ import annotations

from flask import Blueprint, Response, jsonify
from services.authService import AuthService
from services.ingredient_service import IngredientService


class PantryController:
    """Handles pantry ingredient and favorite HTTP requests."""

    def __init__(
        self,
        auth_service: AuthService,
        ingredient_service: IngredientService
    ) -> None:
        self._auth_service = auth_service
        self._ingredient_service = ingredient_service

        self.blueprint = Blueprint(
            "pantry", __name__, url_prefix="/api/pantry"
        )

        self.blueprint.add_url_rule(
            "/ingredients",
            view_func=self.get_ingredients,
            methods=["GET"]
        )

        self.blueprint.add_url_rule(
            "/ingredients",
            view_func=self.add_ingredient,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/ingredients/<ingredient_id>",
            view_func=self.edit_ingredient,
            methods=["PUT"]
        )

        self.blueprint.add_url_rule(
            "/ingredients/<ingredient_id>",
            view_func=self.remove_ingredient,
            methods=["DELETE"]
        )

        self.blueprint.add_url_rule(
            "/ingredients/<ingredient_id>/favorite",
            view_func=self.mark_favorite,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/ingredients/<ingredient_id>/favorite",
            view_func=self.unmark_favorite,
            methods=["DELETE"]
        )

    def get_ingredients(self) -> Response:
        return self._not_implemented()

    def add_ingredient(self) -> Response:
        return self._not_implemented()

    def edit_ingredient(
        self, ingredient_id: str
    ) -> Response:
        return self._not_implemented()

    def remove_ingredient(
        self, ingredient_id: str
    ) -> Response:
        return self._not_implemented()

    def mark_favorite(
        self, ingredient_id: str
    ) -> Response:
        return self._not_implemented()

    def unmark_favorite(
        self, ingredient_id: str
    ) -> Response:
        return self._not_implemented()

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "Pantry integration is pending."
        })
        response.status_code = 501
        return response
