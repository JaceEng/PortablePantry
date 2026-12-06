from typing import Any

from models.ingredient import Ingredient
from models.recipe import Recipe
from models.recipe_step import RecipeStep


def recipe_to_json(recipe: Recipe) -> dict[str, Any]:
    """Serialize both searched and generated recipes for the frontend."""
    data = {
        "id": recipe.recipe_id,
        "title": recipe.title,
        "description": recipe.description,
        "foodCategory": recipe.category,
        "imageUrl": recipe.image_url,
        "source": recipe.source,
        "servings": recipe.servings,
        "calories": recipe.calories,
        "difficulty": recipe.difficulty,
        "spiceLevel": recipe.spice_level,
        "ingredients": [
            {"name": item.name, "quantity": item.quantity, "unit": item.unit}
            for item in recipe.ingredients
        ],
        "steps": [
            {"stepNumber": step.step_number, "instructionText": step.instruction_text}
            for step in recipe.steps
        ],
    }
    if recipe.cook_method is not None:
        data["cookMethod"] = recipe.cook_method
    return data


def recipe_from_json(data: dict[str, Any]) -> Recipe:
    """Rebuild a domain recipe from storage."""
    return Recipe(
        recipe_id=data["id"],
        title=data["title"],
        description=data["description"],
        category=data["foodCategory"],
        image_url=data.get("imageUrl"),
        source=data["source"],
        servings=data["servings"],
        calories=data.get("calories"),
        difficulty=data.get("difficulty"),
        spice_level=data.get("spiceLevel"),
        ingredients=[
            Ingredient(item.get("id", ""), item["name"], item.get("category", ""), item["quantity"], item["unit"])
            for item in data["ingredients"]
        ],
        steps=[RecipeStep(step["stepNumber"], step["instructionText"]) for step in data["steps"]],
        cook_method=data.get("cookMethod"),
    )
