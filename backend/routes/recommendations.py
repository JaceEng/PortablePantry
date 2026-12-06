from flask import Blueprint, Response, jsonify, request
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)
from pydantic.alias_generators import to_camel

from models.ingredient import Ingredient
from models.recipe import CookMethod, Recipe
from models.recipe_data import recipe_to_json
from models.recipe_query import RecipeQuery
from services.recommendationService import RecommendationService
from sources.recipe_generator import RecipeGenerationError


class GenerationFilters(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        allow_inf_nan=False,
    )

    allergies: list[str] | None = None
    dietary_restrictions: list[str] | None = None
    max_cook_time: int | None = Field(default=None, ge=1, strict=True)
    cook_method: CookMethod | None = None
    meal_type: str | None = None
    food_category: str | None = None
    cuisine: str | None = None
    flavor: str | None = None
    spice_level: int | None = Field(default=None, ge=1, le=5)
    max_difficulty: int | None = Field(default=None, ge=1, le=4)
    min_calories: int | float | None = Field(default=None, ge=0)
    max_calories: int | float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_calorie_range(self):
        if (
            self.min_calories is not None
            and self.max_calories is not None
            and self.min_calories > self.max_calories
        ):
            raise ValueError(
                "Minimum calories cannot exceed maximum calories."
            )
        return self


class GenerationRequest(BaseModel):
    ingredients: list[str] | None = None
    filters: GenerationFilters | None = None
    servings: int | None = Field(default=None, ge=1)
    exclude: list[str] | None = None
    shown_recipe_ids: list[str] | None = Field(
        default=None,
        alias="shownRecipeIds",
    )


class RecommendationController:
    def __init__(
        self,
        recommendations: RecommendationService,
    ) -> None:
        self._recommendations = recommendations
        self.blueprint = Blueprint("recommendations", __name__)
        self.blueprint.post("/generate")(self.generate)

    def generate_recipes(
        self,
        query: RecipeQuery,
    ) -> list[Recipe]:
        return self._recommendations.generate_recipes(query)

    def regenerate_recipes(
        self,
        query: RecipeQuery,
        shown: list[Recipe],
    ) -> list[Recipe]:
        return self._recommendations.regenerate_recipes(
            query,
            shown,
        )

    def generate(self) -> Response | tuple[Response, int]:
        body = request.get_data() if request.is_json else b""

        try:
            data = GenerationRequest.model_validate_json(
                body or b"{}"
            )
        except ValidationError as error:
            issue = error.errors(include_input=False)[0]
            field = (
                ".".join(str(part) for part in issue["loc"])
                or "request body"
            )

            return jsonify({
                "error": f"Invalid {field}: {issue['msg']}"
            }), 400

        names = [
            name.strip()
            for name in data.ingredients or []
            if name.strip()
        ]

        if not names:
            return jsonify({
                "error": "Add at least one ingredient before generating recipes."
            }), 400

        ingredients = [
            Ingredient("", name, "", 0.0, "")
            for name in names
        ]

        settings = (
            data.filters.model_dump(
                by_alias=True,
                exclude_none=True,
            )
            if data.filters
            else {}
        )

        query = RecipeQuery(
            ingredients,
            [],
            data.servings or 2,
            generation_settings=settings,
            excluded_titles=tuple(data.exclude or ()),
        )

        try:
            if data.shown_recipe_ids:
                shown = self._recommendations.find_shown_recipes(
                    data.shown_recipe_ids
                )
                recipes = self.regenerate_recipes(query, shown)
            else:
                recipes = self.generate_recipes(query)

        except RecipeGenerationError as error:
            return jsonify({"error": str(error)}), 500

        return jsonify({
            "recipes": [
                recipe_to_json(recipe)
                for recipe in recipes
            ]
        })
