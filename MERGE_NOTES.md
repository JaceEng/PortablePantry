# Merge notes: Kimlay's five user-recipe use cases

Use cases: 3.1.4 Save Recipes, 3.1.26 Remove Saved Recipe, 3.1.20 Rate Recipe, 3.1.29 Add Personal Notes, 3.1.30 Mark Recipe as Completed.

**Base:** the latest GitHub `main` you uploaded (commit `7123901`, "Merge pull request #9 … remaining-oop-classes"). The changes are left **uncommitted** in the working tree, so `git status` / `git diff` show exactly what was merged. Nothing was committed or pushed.

**Tests (actually run, Python 3.13, pytest 9.2):** `pytest` in `backend/` → **125 passed** (77 existing + 48 for these use cases). The recipe page and the home page were also driven in headless Chrome against a test backend (save, rate, note, complete, reload, remove from the saved list, expired login). Not tested against a live Supabase project, because I don't have the team's keys.

---

## 1. What changed on GitHub since my previous version

PR #9 (Serena) added skeleton classes, and four of them are the same classes my earlier version created: `UserRecipeRepository`, `UserRecipeService`, `UserRecipeController` and `AuthService`. It also added `UserRepository`, `PantryRepository`, `AccountService`, `IngredientService`, `ProfileService`, `AuthController`, `AccountController` and `PantryController`. Most of their methods still raise `NotImplementedError` or return 501. `app.py`, the frontend and the migrations did not change.

## 2. How the conflicts were resolved

The rule I followed: **keep the teammates' classes, method names, constructor parameters, and routes, and fill in their bodies.** I did not create any second copy of a class.

| Conflict | My old version | Teammate's version (kept) | Resolution |
| --- | --- | --- | --- |
| Repository method names | `save_recipe, remove_saved_recipe, find_saved_recipes, mark_completed, find_completed_recipes` | `add_saved, remove_saved, find_saved, add_completed, find_completed` (class list v3) | Kept the teammate's names and implemented them against Supabase. |
| Repository constructor | `database_manager` | `db` | Kept `db`. |
| `find_rating` / `find_note` | `(user, recipe)` | `(user_id, recipe_id)` | **The one signature I changed**, to `(user: User, recipe: Recipe)`. `RecipeRating` and `PersonalNote` hold a `User` and a `Recipe`, and `UserRepository.find_by_id` is still pending, so with ids alone the repository can't build the object it must return. Only `UserRecipeService.get_rating/get_note` call these, and they already had both objects. |
| `delete_all_for_user` | not present | stub | Implemented (deletes the user's rows from the 4 tables, never the recipes). It is ready for AccountService's Reset Account. |
| Service validation | invalid input raises `ValueError`; precondition fails return `False` | invalid stars / empty note returned `False` | Kept my rule, because the controller needs to tell "bad input" (400) apart from "already saved / not saved / already completed" (409/404). Also added the SRS rules the skeleton lacked: no duplicate saves, rate only saved recipes, no double completion, note at most 2000 characters. |
| `share_recipe` | not mine | `NotImplementedError` / 501 | Left exactly as it was (Share Recipe is a different use case). |
| `AuthService` | constructor `(database_manager)` | `(database_manager, user_repository)` and `create_guest()` implemented | Kept the teammate's constructor and every other method. I only filled in `get_session_user`. |
| Routes | `/api/recipes/{id}/rating`, `/api/pantry/recipes/{id}` … | `/api/user-recipes/...` (matches class list v3) | Kept the teammate's routes and HTTP verbs. I added one route, `GET /api/user-recipes/<id>/status`, so the recipe page can show the saved state. The frontend now calls these URLs. |

## 3. Files changed (all relative to the repo root)

| File | Change |
| --- | --- |
| `backend/repositories/user_recipe_repository.py` | Teammate's skeleton, now implemented with Supabase. |
| `backend/services/user_recipe_service.py` | Teammate's skeleton plus the business rules. Also adds `is_saved` and `is_completed`. |
| `backend/routes/user_recipes.py` | Teammate's skeleton and routes, now implemented. Adds the `/status` route. `share` still returns 501. |
| `backend/services/authService.py` | Only `get_session_user` implemented: it verifies the token with Supabase Auth. |
| `backend/app.py` | Passes `UserRepository` and `UserRecipeRepository` to `SupabasePersistenceFactory`. It builds `AuthService`, `UserRecipeService` and `UserRecipeController` and registers the controller. |
| `frontend/js/core.js` | `ApiClient.put()` (one line), because the teammate's routes use PUT for rating and note. |
| `frontend/js/recipe.js` | Calls `/api/user-recipes/...` and loads the user's status when the page opens. Shows the server's error messages. A 409 on Complete still shows the Done state. |
| `frontend/js/index.js`, `frontend/index.html` | A "Your saved recipes" row (new `SavedRecipesView` class reusing `RecipeCard`) with Remove buttons. |
| `frontend/css/styles.css` | 8 lines appended: filled stars show the saved rating, plus the note box width and error colour. |
| `supabase/migrations/20261203000000_user_recipe_data.sql` | **New.** Four tables, explained in section 5. |
| `backend/tests/test_user_recipes.py` | **New.** 48 tests. |
| `README.md` | Setup step 4 now also mentions the new migration. |
| `MERGE_NOTES.md` | This file. |

Not touched: every other teammate file, including `AuthController`, `AccountController`, `PantryController`, the other services and repositories, the models, the factories, and every existing test.

## 4. Endpoints (UserRecipeController, prefix `/api/user-recipes`)

All of them need `Authorization: Bearer <Supabase access token>`, which `core.js` `ApiClient` already sends. The user always comes from the verified token. A user id in the request body is ignored.

| Method and path | Use case | Success | Errors |
| --- | --- | --- | --- |
| `POST /<id>/save` | Save | 200 | 401, 404 recipe, 409 already saved |
| `DELETE /<id>/save` | Remove saved | 200 | 401, 404 recipe or not saved |
| `PUT /<id>/rating` `{"stars": 1-5}` | Rate | 200 | 400 invalid, 401, 404, 409 not saved |
| `PUT /<id>/note` `{"text": "..."}` | Note | 200 | 400 empty or over 2000, 401, 404 |
| `POST /<id>/complete` | Mark completed | 200 | 401, 404, 409 already completed |
| `GET /<id>/status` | Page state | 200 `{saved, completed, userRating, userNote, noteUpdatedAt}` | 401, 404 |
| `GET /saved`, `GET /completed` | Lists | 200 `{recipes}` | 401 |
| `POST /<id>/share` | (not mine) | 501 pending | |

## 5. Supabase migration

`supabase/migrations/20261203000000_user_recipe_data.sql` creates `saved_recipes`, `completed_recipes`, `recipe_ratings` and `personal_notes`.
- Each table's primary key is `(user_id, recipe_id)`, so duplicates are impossible.
- `user_id` references `auth.users` and `recipe_id` references `portable_recipes`, both with cascade delete.
- `stars` must be 1 to 5, and a note must be 1 to 2000 characters.
- Row Level Security follows `portable_recipes` exactly: RLS is on, `anon` and `authenticated` have no access, and only the backend's `service_role` key can read or write.

**Apply it once** in the team's Supabase project, after `20261129000000_portable_recipes.sql`:
- **Dashboard:** SQL Editor → New query → paste the file → Run. The four tables then appear in the Table Editor.
- **Or the CLI:** run `supabase db push` from the repo root on a linked project.

## 6. Running the application

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt   # no new packages were added
cp .env.example .env              # then fill in SUPABASE_URL, SUPABASE_KEY (server key), FLASK_SECRET_KEY
python app.py                     # http://localhost:5000
```
The ZIP contains no `.env` and no `venv`. Create both yourself, and never commit `.env`. Without Supabase settings the app still runs for guests, but the user-recipe routes are not registered, because they need a logged-in user.

## 7. Manual testing

**Logging in.** `AuthController.login` is still a 501 stub, owned by a teammate. Until it works, use a test token:
1. In the Supabase dashboard, go to Authentication → Users → Add user, and tick "Auto Confirm User".
2. In `backend/` with the venv active, run:
   ```bash
   python -c "from config import Config; from supabase import create_client; c = create_client(Config.SUPABASE_URL, Config.SUPABASE_KEY); print(c.auth.sign_in_with_password({'email': 'YOUR_TEST_EMAIL', 'password': 'YOUR_TEST_PASSWORD'}).session.access_token)"
   ```
3. In the browser at `http://localhost:5000`, open DevTools → Console and run `sessionStorage.setItem("token","PASTE_TOKEN"); sessionStorage.setItem("username","tester"); sessionStorage.setItem("welcomed","1");`, then reload. Tokens expire after about an hour.

When the team's login works, it must return the Supabase session `access_token` as `access_token`, which is what the frontend already stores. After that you can simply log in.

Search for a recipe (for example `chicken`), open it, and then check each row below:

| Check | Expected |
| --- | --- |
| Click a star before saving | "Save this recipe before rating it." |
| Save recipe | "Recipe saved." The button becomes "Remove from saved recipes", and a row appears in `saved_recipes` |
| Click 4 stars, reload; then click 2 stars | 4 stars stay filled after the reload. Clicking 2 stars updates the same `recipe_ratings` row |
| Type a note, Save note, reload; edit it and save again | The note is still there after the reload. Saving again updates the same `personal_notes` row |
| Save an empty note | "Write a note before saving." |
| Mark as completed, then reload | "Recipe marked as completed." The button shows "Completed ✓", and a row appears in `completed_recipes` |
| Mark it again from a second tab opened earlier | "This recipe is already marked as completed." |
| Home page | "Your saved recipes" shows the card. Click Remove: the card disappears and the recipe still opens |
| `sessionStorage.setItem("token","bad")`, then reload a recipe | The guest "Log in or sign up" panel is shown |
| `curl -X POST http://localhost:5000/api/user-recipes/RECIPE_ID/complete` | 401 `{"error": "Log in to mark this recipe as completed."}` |
| `curl -X POST -H "Authorization: Bearer TOKEN" http://localhost:5000/api/user-recipes/nope/complete` | 404 `{"error": "Recipe not found."}` |
| Log in as a second test user and open the same recipe | Nothing is saved, rated, noted or completed for that user |

## 8. Automated tests

```bash
cd backend
source venv/bin/activate                          # Windows: venv\Scripts\activate
pytest                                            # everything: 125 tests
pytest tests/test_user_recipes.py -v              # these use cases: 48 tests
pytest tests/test_user_recipes.py -k "rate_recipe_saves or completed_saves" -v   # the two main test cases
```
**VS Code:** install the Python extension. Choose the `backend/venv` interpreter (Cmd/Ctrl+Shift+P → "Python: Select Interpreter"). Then run "Python: Configure Tests" → pytest → `backend`, or open the `backend` folder directly, because `pytest.ini` lives there. Run the tests from the flask-icon Testing panel.

The tests use the real `Application`, `AuthService`, `UserRecipeController`, `UserRecipeService`, `RecipeService` and the teammate's `UserRepository`. Only Supabase is replaced, by a fake Auth API with two test logins and an in-memory repository. One test runs the real `UserRecipeRepository` against a fake Supabase REST server. No network, Supabase or Ollama is needed.
- **Test Case 1:** `test_rate_recipe_saves_the_rating`.
- **Test Case 2:** `test_mark_recipe_completed_saves_the_status`.
- **Other cases covered:** invalid ratings, rating an unsaved recipe, completing twice (409), requests without a valid login (401 on 7 routes × 3 bad headers), missing recipe (404), one user's data hidden from another, duplicate save and removal, note validation, `delete_all_for_user`, and share still returning 501.

## 9. Sequence diagram (Mark Recipe as Completed): updates after the merge

Because the team's code now uses the class-list names, change these on your diagram:
- `find_completed_recipes(userId)` → **`find_completed(userId)`**
- `mark_completed(userId, recipeId)` on UserRecipeRepository → **`add_completed(userId, recipeId)`** (the service method stays `mark_completed(user, recipe)`)
- RecipePage → controller: label it **`POST /api/user-recipes/{recipeId}/complete` (Bearer token)**, and fix the typos "UserReciperController" and "markCompeleted"
- `getSessionUser(sessionToken)` is correct (`AuthService.get_session_user`)
- Add the step `RecipeService.get_recipe(recipeId)` after the login check, with an alt branch `[recipe not found]` → 404

## 10. Remaining dependencies and limitations

- **Login and signup** (`AuthService.login/create_account`, `AuthController`) are still stubs owned by a teammate. My `get_session_user` works with any real Supabase access token, so their login only needs to return `session.access_token`.
- `AuthController`, `AccountController` and `PantryController` exist but are not registered in `app.py`, because they only return 501. I left that decision to their owners.
- `get_session_user` builds the `User` from Supabase Auth with an empty pantry, because `UserRepository.find_by_id` is pending. It can call that method once it is written.
- The SRS says users rate a **saved** recipe, so rating an unsaved recipe returns 409. If the team disagrees, remove the `is_saved` check in `UserRecipeService.rate_recipe` and `test_rate_recipe_requires_a_saved_recipe`.
- Reading note timestamps from Supabase uses `datetime.fromisoformat`, so it needs Python 3.11 or newer.
