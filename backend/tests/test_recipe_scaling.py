# Serena Sah - Test 2: Adjust Portion Sizes (3.1.16)
from unittest.mock import Mock

import pytest

from models.ingredient import Ingredient
from models.recipe import Recipe
from models.recipe_step import RecipeStep
from services.recipe_service import RecipeService


@pytest.fixture
def service():
    return RecipeService(Mock(), Mock(), Mock())


def make_recipe(servings):
    return Recipe(
        recipe_id="test-recipe",
        title="Chicken and Rice",
        description="A simple meal.",
        category="Dinner",
        image_url=None,
        source="ollama",
        servings=servings,
        calories=450,
        difficulty=2,
        spice_level=1,
        ingredients=[
            Ingredient("1", "Chicken", "Meat", 200.0, "g"),
            Ingredient("2", "Rice", "Grain", 100.0, "g"),
        ],
        steps=[
            RecipeStep(1, "Cook the chicken and rice."),
        ],
    )


# Basis path: Valid servings with ingredients.
@pytest.mark.parametrize(
    "original, requested, chicken, rice",
    [
        (2, 4, 400.0, 200.0),
        (4, 2, 100.0, 50.0),
        (2, 2, 200.0, 100.0),
        (2, 3, 300.0, 150.0),
        (2, 1, 100.0, 50.0),
    ],
)
def test_scale_recipe(
    service, original, requested, chicken, rice
):
    recipe = make_recipe(original)
    scaled = service.scale_recipe(recipe, requested)

    assert scaled.servings == requested
    assert scaled.ingredients[0].quantity == pytest.approx(chicken)
    assert scaled.ingredients[1].quantity == pytest.approx(rice)

    assert scaled.recipe_id == recipe.recipe_id
    assert scaled.title == recipe.title
    assert scaled.calories == recipe.calories
    assert scaled.difficulty == recipe.difficulty
    assert scaled.spice_level == recipe.spice_level
    assert scaled.steps == recipe.steps

    assert recipe.servings == original
    assert recipe.ingredients[0].quantity == 200.0
    assert recipe.ingredients[1].quantity == 100.0


# Basis path: Invalid requested servings.
@pytest.mark.parametrize("requested", [0, -1])
def test_scale_recipe_invalid_requested_servings(
    service, requested
):
    recipe = make_recipe(2)

    with pytest.raises(ValueError, match="Servings must be at least 1"):
        service.scale_recipe(recipe, requested)


# Basis path: Invalid original servings.
@pytest.mark.parametrize("original", [0, -1])
def test_scale_recipe_invalid_original_servings(
    service, original
):
    recipe = make_recipe(original)

    with pytest.raises(ValueError, match="Servings must be at least 1"):
        service.scale_recipe(recipe, 2)

# Basis path: Valid servings with an empty ingredient list.
def test_scale_recipe_empty_ingredients(service):
    recipe = make_recipe(2)
    recipe.ingredients.clear()
    scaled = service.scale_recipe(recipe, 4)
    assert scaled.servings == 4
    assert scaled.ingredients == []
