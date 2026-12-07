# Portable Pantry

Portable Pantry is a web-based recipe recommendation app. Instead of finding a recipe first and then checking whether you have the ingredients, you start with what you already have and get recipes that match. Results can be narrowed by allergies, dietary restrictions, cook time, cook method, meal type, cuisine, calories, spice level, flavor, and difficulty.

This is a class project for IT 326 (Team A) and is not intended for public release.

## Features

**Everyone (no account needed)**
- Enter, edit, and remove ingredients
- Generate and regenerate recipes
- Filter by allergy, dietary restriction, cook time, cook method, meal type, food category, cuisine, flavor, spice level, calories, and difficulty
- Search recipes by name, view recipe details, and adjust portion size

**Registered users (account required)**
- Create an account, log in, log out, change password, manage account
- Save ingredients and favorites to a Pantry
- Save and remove recipes
- Rate recipes (1 to 5 stars), add personal notes, mark recipes as completed
- Adjust profile

## Tech Stack

| Part                        | Technology |
| Frontend                    | JavaScript, HTML, CSS |
| Backend                     | Python with Flask |
| Database and authentication | Supabase |
| Recipe generation           | Ollama |


## Prerequisites

- [Python](https://www.python.org/downloads/) 3.10 or newer
- [Git](https://git-scm.com/)
- [Ollama](https://ollama.com/download) installed and running
- Access to the team's Supabase project (ask a teammate for the URL and key)

## Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/JaceEng/PortablePantry.git
   cd PortablePantry
   ```

2. **Create a virtual environment and install the backend packages**
   ```bash
   cd backend
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate

   pip install -r requirements.txt
   ```

3. **Create your `.env` file**

   Copy `.env.example` to `.env` (in the folder `config.py` reads from) and fill in the values:
   ```bash
   cp .env.example .env
   ```
   Set `SUPABASE_URL`, `SUPABASE_KEY`, and `FLASK_SECRET_KEY`. Use a Supabase secret key or the legacy service-role key for `SUPABASE_KEY` and keep it in the backend's untracked `.env`. Guest development can leave the Supabase settings blank and use the in-memory recipe store. [Supabase API keys](https://supabase.com/docs/guides/getting-started/api-keys)

4. **Set up recipe persistence**

   Apply [the recipe migration](supabase/migrations/20261129000000_portable_recipes.sql) in the team's Supabase project before running Flask with Supabase configured. It creates `public.portable_recipes`, whose text primary key is the ID returned by the existing recipe routes.

   Then apply [the user recipe migration](supabase/migrations/20261203000000_user_recipe_data.sql). It creates `saved_recipes`, `completed_recipes`, `recipe_ratings`, and `personal_notes` for saving, rating, noting, and completing recipes.

   Then apply [the profile and pantry migration](supabase/migrations/20261204000000_user_profiles_and_pantries.sql). It creates `user_profiles` (username, email, display name) and `user_pantries` (saved and favorite ingredients, allergies, dietary restrictions) for accounts and the pantry. Passwords stay in Supabase Auth.

   Optional: to let users share recipes by email, fill in the `SMTP_*` settings in `.env` (see `.env.example`). Without them the Share button answers that sharing is not set up.

5. **Download the Ollama model**
   ```bash
   ollama pull llama3.1
   ```
   Use the same model name you set as `OLLAMA_MODEL` in `.env`. Make sure Ollama is running before you generate recipes.

## Running the App

1. Start Ollama (it usually runs in the background after installing).
2. Start the backend from the `backend` folder:
   ```bash
   python app.py
   ```
   The server runs at `http://localhost:5000` by default.
3. Open the frontend by opening `frontend/index.html` in a browser, or by going to the address Flask serves if the frontend is served by the backend.

For member accounts, configure the Supabase settings above and enable email sign-up in the team's project. If the project requires email confirmation, confirm the address before logging in. Member APIs can use `GET /api/auth/me` with the login bearer token to look up the current user.

### Password reset

1. Set `PASSWORD_RESET_REDIRECT_URL` in `backend/.env` if you use a custom address. The default is `http://localhost:5000/reset-password.html`.
2. Add that exact URL to the Supabase Auth redirect allow list. In the project's **Reset password** email template, use the following link.

   ```html
   <a href="{{ .RedirectTo }}#token_hash={{ .TokenHash }}">Reset password</a>
   ```

3. Open **Forgot password?** on the login page and test with a confirmed account that can receive Supabase Auth email. Password reset uses Supabase Auth email settings separately from the SMTP settings for sharing recipes. [Supabase email templates](https://supabase.com/docs/guides/auth/auth-email-templates)

## Running Tests

From the `backend` folder with the virtual environment active:
```bash
pytest
```
Tests use mock Ollama and Supabase responses, so they run without credentials or a model.

## Adding a repository

Give each new repository a constructor that takes `DatabaseManager`. Pass that constructor to `SupabasePersistenceFactory` in `app.py` using the matching argument, such as `pantry_repository_builder=PantryRepository`. Call `create_pantry_repository()` and pass the repository to its service. This gives all repositories the same server-side client.

Use the shared client for repository queries. Use a request-scoped Auth client for sign-in and sign-out so user sessions do not change the shared database client's credentials.

## Team

Team A: Jace Engbert, Jaythan Grant, Nathan J. Lopez, Kimlay Neng, Serena Sah, Arthur Corey Shih

## Notes

- Recipes and calorie values are generated by an AI model and are estimates. Allergen filtering is not a substitute for checking ingredients. Portable Pantry does not provide medical or nutritional advice.
- Do not commit API keys, passwords, or the real `.env` file. If a key is committed by mistake, rotate it in Supabase.
