from flask import Flask, Response, jsonify
from flask_cors import CORS

from config import Config
from factories.api_factory import APIFactory
from factories.filter_factory import FilterFactory
from factories.persistence_factory import PersistenceFactory
from factories.recipe_generator_factory import RecipeGeneratorFactory
from factories.supabase_persistence_factory import SupabasePersistenceFactory
from repositories.recipe_repository import RecipeRepository, RecipeStorageError
from routes.auth import AuthController
from routes.recommendations import RecommendationController
from routes.recipes import RecipesController
from services.authService import AuthService
from services.recommendationService import RecommendationService
from services.recipe_service import RecipeService
# from routes.pantry import pantry_bp
# from routes.profile import profile_bp

class Application:
    def __init__(self, persistence_factory: PersistenceFactory | None = None) -> None:
        self.app = Flask(__name__, static_folder="../frontend", static_url_path="")
        self.app.config.from_object(Config)
        CORS(self.app)

        missing = Config.missing_settings()
        if missing and persistence_factory is None:
            print("Warning: missing settings in .env:", ", ".join(missing))

        # Build each object once and pass it in through the constructor.
        if persistence_factory is None and Config.SUPABASE_URL and Config.SUPABASE_KEY:
            persistence_factory = SupabasePersistenceFactory(Config.SUPABASE_URL, Config.SUPABASE_KEY)
        recipe_repository = persistence_factory.create_recipe_repository() if persistence_factory else RecipeRepository()
        api_factory = APIFactory({"MEALDB_URL": Config.MEALDB_URL, "MEALDB_API_KEY": Config.MEALDB_API_KEY})
        recipe_service = RecipeService(api_factory, FilterFactory(), recipe_repository)
        recipes_controller = RecipesController(recipe_service)
        generator_factory = RecipeGeneratorFactory(Config.OLLAMA_URL, Config.OLLAMA_MODEL, Config.OLLAMA_RECIPE_COUNT)
        recommendation_service = RecommendationService(generator_factory, recipe_repository)
        recommendation_controller = RecommendationController(recommendation_service)
        create_auth_client = (
            persistence_factory.create_auth_client if isinstance(persistence_factory, SupabasePersistenceFactory) else None
        )
        auth_controller = AuthController(AuthService(create_auth_client))

        self.app.register_blueprint(recipes_controller.blueprint, url_prefix="/api/recipes")
        self.app.register_blueprint(recommendation_controller.blueprint, url_prefix="/api/recipes")
        self.app.register_blueprint(auth_controller.blueprint, url_prefix="/api/auth")
        self.app.add_url_rule("/", view_func=self.home)
        self.app.register_error_handler(404, self.not_found)
        self.app.register_error_handler(500, self.server_error)
        self.app.register_error_handler(RecipeStorageError, self.storage_error)

    def home(self):
        return self.app.send_static_file("index.html")

    def not_found(self, error):
        return jsonify({"error": "Not Found"}), 404

    def server_error(self, error):
        return jsonify({"error": "Something went wrong on the server"}), 500

    def storage_error(self, error: RecipeStorageError) -> tuple[Response, int]:
        return jsonify({"error": str(error)}), 503

    def create_app(self):
        return self.app


app = Application().create_app()

if __name__== "__main__":
    app.run(debug = Config.DEBUG, port=Config.PORT)
