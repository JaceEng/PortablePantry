from __future__ import annotations

from math import isfinite
from uuid import uuid4

from flask import Blueprint, jsonify, request
from models.ingredient import Ingredient
from services.authService import AuthService
from services.ingredient_service import IngredientService


class PantryController:
    def __init__(self, auth_service: AuthService, ingredient_service: IngredientService) -> None:
        self._auth_service = auth_service
        self._ingredient_service = ingredient_service
        self.blueprint = Blueprint("pantry", __name__, url_prefix="/api/pantry")
        for path, handler, method in [
            ("/ingredients", self.get_ingredients, "GET"),
            ("/ingredients", self.add_ingredient, "POST"),
            ("/ingredients/<ingredient_id>", self.edit_ingredient, "PUT"),
            ("/ingredients/<ingredient_id>", self.remove_ingredient, "DELETE"),
            ("/ingredients/<ingredient_id>/favorite", self.mark_favorite, "POST"),
            ("/ingredients/<ingredient_id>/favorite", self.unmark_favorite, "DELETE"),
        ]:
            self.blueprint.add_url_rule(path, view_func=handler, methods=[method])

    def _user(self):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return None
        return self._auth_service.get_session_user(token.strip())

    @staticmethod
    def _serialize(item, favorites):
        return {"id": item.ingredient_id, "name": item.name,
                "category": item.category, "quantity": item.quantity,
                "unit": item.unit, "favorite": item.ingredient_id in favorites}

    def _list(self, user):
        favorites = {item.ingredient_id for item in self._ingredient_service.get_favorites(user)}
        # 3.1.22: favorite ingredients are moved to the top of the list (stable sort keeps the rest in order).
        items = sorted(self._ingredient_service.get_ingredients(user),
                       key=lambda item: item.ingredient_id not in favorites)
        return jsonify({"ingredients": [self._serialize(item, favorites) for item in items]})

    @staticmethod
    def _parse(ingredient_id, existing=None):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object.")
        name = data.get("name", existing.name if existing else "")
        category = data.get("category", existing.category if existing else "")
        unit = data.get("unit", existing.unit if existing else "")
        quantity = data.get("quantity", existing.quantity if existing else 0)
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Ingredient name is required.")
        if not isinstance(category, str) or not isinstance(unit, str):
            raise ValueError("Category and unit must be strings.")
        if type(quantity) not in (int, float) or not isfinite(quantity) or quantity < 0:
            raise ValueError("Quantity must be a finite non-negative number.")
        return Ingredient(ingredient_id, " ".join(name.split()), category.strip(), float(quantity), unit.strip())

    def get_ingredients(self):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        return self._list(user)

    def add_ingredient(self):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        try:
            item = self._parse(str(uuid4()))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        if any(i.name.casefold() == item.name.casefold() for i in self._ingredient_service.get_ingredients(user)):
            return jsonify(error="Ingredient already exists."), 409
        if not self._ingredient_service.add_ingredient(user, item):
            return jsonify(error="Ingredient already exists."), 409
        return self._list(user), 201

    def edit_ingredient(self, ingredient_id):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        items = self._ingredient_service.get_ingredients(user)
        existing = next((i for i in items if i.ingredient_id == ingredient_id), None)
        if existing is None:
            return jsonify(error="Ingredient not found."), 404
        try:
            item = self._parse(ingredient_id, existing)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        if any(i.ingredient_id != ingredient_id and i.name.casefold() == item.name.casefold() for i in items):
            return jsonify(error="Ingredient already exists."), 409
        if not self._ingredient_service.edit_ingredient(user, item):
            return jsonify(error="Ingredient not found."), 404
        return self._list(user)

    def remove_ingredient(self, ingredient_id):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        if not self._ingredient_service.remove_ingredient(user, ingredient_id):
            return jsonify(error="Ingredient not found."), 404
        return self._list(user)

    def _favorite(self, ingredient_id, favorite):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        if not any(i.ingredient_id == ingredient_id for i in self._ingredient_service.get_ingredients(user)):
            return jsonify(error="Ingredient not found."), 404
        if favorite:
            self._ingredient_service.mark_favorite(user, ingredient_id)
        else:
            self._ingredient_service.unmark_favorite(user, ingredient_id)
        return self._list(user)

    def mark_favorite(self, ingredient_id):
        return self._favorite(ingredient_id, True)

    def unmark_favorite(self, ingredient_id):
        return self._favorite(ingredient_id, False)
