import os
from dotenv import load_dotenv

load_dotenv()


class Config:

    SUPABASE_URL = os.getenv("SUPABASE_URL")
    SUPABASE_KEY = os.getenv("SUPABASE_KEY")

    OLLAMA_URL = os.getenv("OLLAMA_URL","http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
    # How many recipes one Generate request asks for. Fewer is faster.
    OLLAMA_RECIPE_COUNT = int(os.getenv("OLLAMA_RECIPE_COUNT", 3))

    MEALDB_URL = os.getenv("MEALDB_URL", "https://www.themealdb.com/api/json/v1")
    MEALDB_API_KEY = os.getenv("MEALDB_API_KEY", "1")  # "1" is TheMealDB's free test key

    # Share Recipe (3.1.17) sends email through this SMTP server. Leave SMTP_HOST
    # empty to turn sharing off (the share route then answers 501).
    SMTP_HOST = os.getenv("SMTP_HOST", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM = os.getenv("SMTP_FROM", "") or os.getenv("SMTP_USERNAME", "")
    SMTP_STARTTLS = os.getenv("SMTP_STARTTLS", "1") == "1"

    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-only-change-me")
    DEBUG = os.getenv("FLASK_DEBUG", "0") =="1"
    PORT = int(os.getenv("PORT", 5000))
    PASSWORD_RESET_REDIRECT_URL = os.getenv("PASSWORD_RESET_REDIRECT_URL") or f"http://localhost:{PORT}/reset-password.html"

    @classmethod
    def missing_settings(cls):
        """Names of required settings that are empty."""
        required = ["SUPABASE_URL", "SUPABASE_KEY"]
        return [name for name in required if not getattr(cls,name)]
