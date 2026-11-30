from services.ollamaClient import OllamaClient
from sources.ollama_recipe_generator import OllamaRecipeGenerator
from sources.recipe_generator import RecipeGenerator


class RecipeGeneratorFactory:
    def __init__(self, base_url: str, model: str, recipe_count: int) -> None:
        self._base_url = base_url
        self._model = model
        self._recipe_count = recipe_count

    def create_generator(self, generator_type: str) -> RecipeGenerator:
        if generator_type.casefold() == "ollama":
            client = OllamaClient(base_url=self._base_url, model=self._model, num_recipes=self._recipe_count)
            return OllamaRecipeGenerator(client)
        raise ValueError(f"Unknown recipe generator: {generator_type}")
