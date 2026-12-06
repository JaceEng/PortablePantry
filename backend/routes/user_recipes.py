
from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, jsonify, request
from services.authService import AuthService
from services.user_recipe_service import UserRecipeService
from services.recipe_service import RecipeService
from models.recipe import Recipe
from models.recipe_data import recipe_to_json
from models.user import User


class RequestRejected(Exception):
    """Stops a request with an error message and HTTP status."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


class UserRecipeController:
    """Handles user-specific recipe HTTP requests.

    Routes under /api/user-recipes (frontend/js/recipe.js and index.js call these):
      POST   /<recipe_id>/save       save                      (3.1.4)
      DELETE /<recipe_id>/save       remove saved              (3.1.26)
      PUT    /<recipe_id>/rating     {"stars": 1-5}            (3.1.20)
      PUT    /<recipe_id>/note       {"text": "..."}           (3.1.29)
      POST   /<recipe_id>/complete   mark completed            (3.1.30)
      GET    /<recipe_id>/status     saved, completed, rating, and note for the recipe page
      GET    /saved                  saved recipes
      GET    /completed              completed recipes
      POST   /<recipe_id>/share      {"email": "..."} Share Recipe (3.1.17)

    The user always comes from the verified login token, never from the request body.
    """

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
        self.blueprint.register_error_handler(RequestRejected, self._rejected)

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
            "/<recipe_id>/status",
            view_func=self.get_recipe_status,
            methods=["GET"]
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

    def save_recipe(self, recipe_id: str) -> Response | tuple[Response, int]:
        user = self._require_user("save recipes")
        recipe = self._require_recipe(recipe_id)
        if not self._user_recipe_service.save_recipe(user, recipe):
            return self._error("This recipe is already in your saved recipes.", 409)
        return jsonify({"recipeId": recipe.recipe_id, "saved": True, "message": "Recipe saved."})

    def remove_saved_recipe(
        self, recipe_id: str
    ) -> Response | tuple[Response, int]:
        user = self._require_user("remove saved recipes")
        recipe = self._require_recipe(recipe_id)
        if not self._user_recipe_service.remove_saved_recipe(user, recipe):
            return self._error("This recipe is not in your saved recipes.", 404)
        return jsonify({"recipeId": recipe.recipe_id, "saved": False,
                        "message": "Recipe removed from your saved recipes."})

    def rate_recipe(self, recipe_id: str) -> Response | tuple[Response, int]:
        user = self._require_user("rate recipes")
        recipe = self._require_recipe(recipe_id)
        body = self._json_body()
        try:
            rated = self._user_recipe_service.rate_recipe(user, recipe, body.get("stars"))
        except ValueError as error:
            return self._error(str(error), 400)
        if not rated:
            return self._error("Save this recipe before rating it.", 409)
        return jsonify({"recipeId": recipe.recipe_id, "stars": body["stars"], "message": "Rating saved."})

    def add_note(self, recipe_id: str) -> Response | tuple[Response, int]:
        user = self._require_user("add personal notes")
        recipe = self._require_recipe(recipe_id)
        try:
            self._user_recipe_service.add_note(user, recipe, self._json_body().get("text"))
        except ValueError as error:
            return self._error(str(error), 400)
        note = self._user_recipe_service.get_note(user, recipe)
        return jsonify({"recipeId": recipe.recipe_id, "userNote": note.note_text if note else None,
                        "message": "Note saved."})

    def mark_completed(self, recipe_id: str) -> Response | tuple[Response, int]:
        """Use case 3.1.30, following the sequence diagram."""
        user = self._require_user("mark this recipe as completed")
        recipe = self._require_recipe(recipe_id)
        if not self._user_recipe_service.mark_completed(user, recipe):
            return self._error("This recipe is already marked as completed.", 409)
        return jsonify({"recipeId": recipe.recipe_id, "completed": True,
                        "message": "Recipe marked as completed."})

    def share_recipe(self, recipe_id: str) -> Response | tuple[Response, int]:
        """Use case 3.1.17: emails the recipe's details to the address given."""
        self._require_user("share recipes")
        recipe = self._require_recipe(recipe_id)
        body = request.get_json(silent=True)
        email = body.get("email") if isinstance(body, dict) else None
        try:
            self._user_recipe_service.share_recipe(recipe, email)
        except NotImplementedError:
            return self._error("Sharing by email is not set up on this server yet.", 501)
        except ValueError as error:
            return self._error(str(error), 400)
        except ConnectionError:
            return self._error("Could not send the email. Try again later.", 502)
        return jsonify({"recipeId": recipe.recipe_id, "sharedWith": email.strip(),
                        "message": f"Recipe sent to {email.strip()}."})

    def get_recipe_status(self, recipe_id: str) -> Response:
        """What the recipe page shows for this user: saved, completed, stars, and note."""
        user = self._require_user("see your recipe data")
        recipe = self._require_recipe(recipe_id)
        rating = self._user_recipe_service.get_rating(user, recipe)
        note = self._user_recipe_service.get_note(user, recipe)
        return jsonify({
            "recipeId": recipe.recipe_id,
            "saved": self._user_recipe_service.is_saved(user, recipe),
            "completed": self._user_recipe_service.is_completed(user, recipe),
            "userRating": rating.stars if rating else None,
            "userNote": note.note_text if note else None,
            "noteUpdatedAt": note.updated_at.isoformat() if note else None,
        })

    def get_saved_recipes(self) -> Response:
        user = self._require_user("see your saved recipes")
        recipes = self._user_recipe_service.get_saved_recipes(user)
        return jsonify({"recipes": [recipe_to_json(recipe) for recipe in recipes]})

    def get_completed_recipes(self) -> Response:
        user = self._require_user("see your completed recipes")
        recipes = self._user_recipe_service.get_completed_recipes(user)
        return jsonify({"recipes": [recipe_to_json(recipe) for recipe in recipes]})

    # ----- Helpers -----

    def _require_user(self, action: str) -> User:
        """The signed-in user from the 'Authorization: Bearer <token>' header
        that core.js ApiClient sends. Guests and bad tokens get 401."""
        header = request.headers.get("Authorization", "")
        token = header[len("Bearer "):].strip() if header.startswith("Bearer ") else ""
        user = self._auth_service.get_session_user(token)
        if user is None:
            raise RequestRejected(f"Log in to {action}.", 401)
        return user

    def _require_recipe(self, recipe_id: str) -> Recipe:
        recipe = self._recipe_service.get_recipe(recipe_id)
        if recipe is None:
            raise RequestRejected("Recipe not found.", 404)
        return recipe

    @staticmethod
    def _json_body() -> dict[str, Any]:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise RequestRejected("Request body must be a JSON object.", 400)
        return data

    @staticmethod
    def _error(message: str, status: int) -> tuple[Response, int]:
        return jsonify({"error": message}), status

    def _rejected(self, error: RequestRejected) -> tuple[Response, int]:
        return self._error(str(error), error.status)

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "User recipe integration is pending."
        })
        response.status_code = 501
        return response
