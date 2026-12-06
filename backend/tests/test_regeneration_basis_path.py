# Serena Sah - Test 1: Regenerate Recipes (3.1.15)
from unittest.mock import Mock

from models.recipe import Recipe
from models.recipe_query import RecipeQuery
from services.recommendationService import RecommendationService


def make_recipe(title):
    return Recipe(
        recipe_id=title.lower().replace(" ", "-"),
        title=title,
        description="Test recipe",
        category="Dinner",
        image_url=None,
        source="ollama",
        servings=2,
        calories=450,
        difficulty=1,
        spice_level=1,
        ingredients=[],
        steps=[],
    )


def make_service(titles):
    factory = Mock()
    generator = factory.create_generator.return_value
    generator.generate_recipes.return_value = [
        make_recipe(title) for title in titles
    ]
    return RecommendationService(factory, Mock()), generator


def make_query():
    return RecipeQuery([], [], 2, excluded_titles=("Roast Chicken",))


# Basis path 1: No previously shown recipes.
def test_regenerate_without_shown_recipes():
    service, generator = make_service(["Roast Chicken", "Lemon Chicken"])
    result = service.regenerate_recipes(make_query(), [])
    assert [recipe.title for recipe in result] == ["Lemon Chicken"]
    assert generator.generate_recipes.call_args.args[0].excluded_titles == (
        "Roast Chicken",
    )


# Basis path 2: Previously shown recipes are excluded.
def test_regenerate_with_shown_recipe():
    service, generator = make_service([
        "Roast Chicken", "Garlic Chicken", "Lemon Chicken"
    ])
    result = service.regenerate_recipes(make_query(), [make_recipe("Garlic Chicken")])
    assert [recipe.title for recipe in result] == ["Lemon Chicken"]
    assert generator.generate_recipes.call_args.args[0].excluded_titles == (
        "Roast Chicken", "Garlic Chicken"
    )


# Additional case: Duplicate exclusions are removed.
def test_regenerate_removes_duplicate_titles():
    service, generator = make_service(["Lemon Chicken"])
    query = make_query()
    shown = [make_recipe("Roast Chicken"), make_recipe("Garlic Chicken"),
             make_recipe("Garlic Chicken")]
    result = service.regenerate_recipes(query, shown)
    assert generator.generate_recipes.call_args.args[0].excluded_titles == (
        "Roast Chicken", "Garlic Chicken"
    )
    assert query.excluded_titles == ("Roast Chicken",)
    assert [recipe.title for recipe in result] == ["Lemon Chicken"]
