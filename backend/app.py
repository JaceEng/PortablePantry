from flask import Flask, Response, jsonify
from flask_cors import CORS

from config import Config
from factories.api_factory import APIFactory
from factories.filter_factory import FilterFactory
from factories.persistence_factory import PersistenceFactory
from factories.recipe_generator_factory import RecipeGeneratorFactory
from factories.supabase_persistence_factory import SupabasePersistenceFactory
from repositories.database_manager import DatabaseManager
from repositories.pantry_repository import PantryRepository
from repositories.recipe_repository import RecipeRepository, RecipeStorageError
from repositories.user_recipe_repository import UserRecipeRepository
from repositories.user_repository import UserRepository
from routes.account import AccountController
from routes.auth import AuthController
from routes.pantry import PantryController
from routes.recommendations import RecommendationController
from routes.recipes import RecipesController
from routes.user_recipes import UserRecipeController
from services.account_service import AccountService
from services.authService import AuthService
from services.ingredient_service import IngredientService
from services.profile_service import ProfileService
from services.recommendationService import RecommendationService
from services.recipe_service import RecipeService
from services.user_recipe_service import UserRecipeService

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
            persistence_factory = SupabasePersistenceFactory(
                Config.SUPABASE_URL, Config.SUPABASE_KEY,
                user_repository_builder=UserRepository,
                pantry_repository_builder=PantryRepository,
                user_recipe_repository_builder=UserRecipeRepository,
            )
        recipe_repository = persistence_factory.create_recipe_repository() if persistence_factory else RecipeRepository()
        api_factory = APIFactory({"MEALDB_URL": Config.MEALDB_URL, "MEALDB_API_KEY": Config.MEALDB_API_KEY})
        recipe_service = RecipeService(api_factory, FilterFactory(), recipe_repository)
        recipes_controller = RecipesController(recipe_service)
        generator_factory = RecipeGeneratorFactory(Config.OLLAMA_URL, Config.OLLAMA_MODEL, Config.OLLAMA_RECIPE_COUNT)
        recommendation_service = RecommendationService(generator_factory, recipe_repository)
        recommendation_controller = RecommendationController(recommendation_service)

        self.app.register_blueprint(recipes_controller.blueprint, url_prefix="/api/recipes")
        self.app.register_blueprint(recommendation_controller.blueprint, url_prefix="/api/recipes")
        if persistence_factory is not None:
            self._register_user_recipe_routes(persistence_factory, recipe_service)
        else:
            # Guest-only development: say why accounts don't work instead of a bare 404/405.
            self.app.add_url_rule("/api/auth/<path:action>", view_func=self.accounts_unavailable,
                                  methods=["GET", "POST"])
        self.app.add_url_rule("/", view_func=self.home)
        self.app.register_error_handler(404, self.not_found)
        self.app.register_error_handler(500, self.server_error)
        self.app.register_error_handler(RecipeStorageError, self.storage_error)

    def _register_user_recipe_routes(self, persistence_factory: PersistenceFactory,
                                     recipe_service: RecipeService) -> None:
        """Account routes (/api/auth), save, remove, rate, note, complete, and
        share (/api/user-recipes), then pantry and profile routes (/api/pantry,
        /api/account). These need a signed-in user and Supabase, so guest-only
        development (no Supabase settings) skips them."""
        try:
            user_repository = persistence_factory.create_user_repository()
            user_recipe_repository = persistence_factory.create_user_recipe_repository()
        except NotImplementedError:
            return  # A factory built without the repository constructors.
        database_manager = DatabaseManager(persistence_factory.create_client())
        auth_service = AuthService(database_manager, user_repository)
        user_recipe_service = UserRecipeService(
            user_recipe_repository, Config.SMTP_HOST, Config.SMTP_PORT, Config.SMTP_FROM,
            Config.SMTP_USERNAME, Config.SMTP_PASSWORD, Config.SMTP_STARTTLS)
        user_recipe_controller = UserRecipeController(auth_service, user_recipe_service, recipe_service)
        self.app.register_blueprint(user_recipe_controller.blueprint)
        self.app.register_blueprint(AuthController(auth_service).blueprint)

        try:
            pantry_repository = persistence_factory.create_pantry_repository()
        except NotImplementedError:
            return
        ingredient_service = IngredientService(pantry_repository)
        profile_service = ProfileService(user_repository, pantry_repository)
        account_service = AccountService(database_manager, user_repository, pantry_repository,
                                         user_recipe_repository)
        self.app.register_blueprint(PantryController(auth_service, ingredient_service).blueprint)
        self.app.register_blueprint(AccountController(auth_service, account_service, profile_service).blueprint)

    def accounts_unavailable(self, action: str) -> tuple[Response, int]:
        return jsonify({"error": "Accounts are unavailable until Supabase is configured in backend/.env."}), 503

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
