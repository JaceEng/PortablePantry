from flask import Blueprint, Response, jsonify, request

from models.ingredient import Ingredient
from models.pantry import Pantry
from models.recipe_data import recipe_to_json
from services.recipe_service import RecipeService
from sources.recipe_searcher import RecipeSearchError

class RecipesController:
    def __init__(self, recipe_service: RecipeService):
        self.blueprint = Blueprint("recipes", __name__)
        self.recipe_service = recipe_service
        self.blueprint.add_url_rule("/search", endpoint="search", view_func=self.search, methods=["GET"])
        self.blueprint.add_url_rule("/refine", endpoint="refine", view_func=self.refine, methods=["POST"])
        self.blueprint.add_url_rule("/<recipe_id>", endpoint="get_recipe", view_func=self.get_recipe, methods=["GET"])

    def error(self, message, status):
        return jsonify({"error": message}), status

    def getCurrentUser(self):
        pass

    def search(self):
        """GET /api/recipes/search?ingredients=chicken,garlic (TheMealDB)."""
        names = [n.strip() for n in request.args.get("ingredients", "").split(",") if n.strip()]
        if not names:
            return self.error("Enter at least one ingredient to search for.", 400)

        ingredients = [Ingredient("", name, "", 0.0, "") for name in names]
        try:
            recipes = self.recipe_service.search_recipes(ingredients)
        except RecipeSearchError as problem:
            return self.error(str(problem), 502)
        return jsonify({"recipes": [recipe_to_json(r) for r in recipes]})

    def refine(self) -> Response | tuple[Response, int]:
        """POST /api/recipes/refine
        Body: {"recipeIds": [...], "ingredients": [...], "filters": {"categories": [...],
               "allergies": [...], "dietaryRestrictions": [...], "maxMissing": 2}}
        Filters recipes the search already returned."""
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return self.error("Request body must be a JSON object.", 400)

        raw_ids = data.get("recipeIds", [])
        raw_ingredients = data.get("ingredients", [])
        settings = data.get("filters", {})
        if not isinstance(raw_ids, list):
            return self.error("recipeIds must be an array.", 400)
        if not isinstance(raw_ingredients, list):
            return self.error("ingredients must be an array.", 400)
        if not isinstance(settings, dict):
            return self.error("filters must be an object.", 400)

        max_missing = settings.get("maxMissing")
        if max_missing is not None and (type(max_missing) is not int or max_missing < 0):
            return self.error("maxMissing must be a non-negative integer.", 400)

        recipe_ids = [str(recipe_id) for recipe_id in raw_ids if str(recipe_id).strip()]
        names = [name.strip() for name in raw_ingredients if isinstance(name, str) and name.strip()]

        # Until accounts exist, everyone is a guest: build a temporary pantry
        # from the ingredients the page sends.
        available = [Ingredient("", name, "", 0.0, "") for name in names]
        pantry = Pantry(available, [], [], [], [], [])

        recipes = self.recipe_service.refine_results(recipe_ids, settings, pantry)
        return jsonify({"recipes": [recipe_to_json(r) for r in recipes]})

    def get_recipe(self, recipe_id: str) -> Response | tuple[Response, int]:
        recipe = self.recipe_service.get_recipe(recipe_id)
        if recipe is None:
            return self.error("Recipe not found.", 404)
        return jsonify(recipe_to_json(recipe))
