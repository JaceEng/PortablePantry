"use strict";
/* Main page. One class per piece of the screen; PantryApp at the bottom wires them together.
   Keep OPTIONS the same as the SRS and OllamaClient on the backend. */

const OPTIONS = Object.freeze({
  allergies: ["Peanuts", "Tree nuts", "Dairy", "Eggs", "Wheat", "Soy", "Fish", "Shellfish"],
  diets: ["Vegetarian", "Vegan", "Gluten-free", "Dairy-free", "Halal", "Kosher"],
  cookMethod: ["Baking", "Frying", "Steaming", "Grilling", "Boiling", "No-cook"],
  mealType: ["Breakfast", "Lunch", "Dinner", "Snack", "Dessert"],
  foodCategory: ["Soup", "Salad", "Pasta", "Sandwich", "Casserole", "Stir-fry"],
  cuisine: ["American", "Chinese", "Indian", "Italian", "Japanese", "Mexican", "Other"],
  flavor: ["Sweet", "Savory", "Spicy", "Sour", "Creamy", "Crunchy"],
  spiceLevel: ["1", "2", "3", "4", "5"],
  difficulty: ["1", "2", "3", "4"]
});

const $ = (id) => document.getElementById(id);

function restoreChecks(root, name, values) {
  root.querySelectorAll(`input[name="${name}"]`).forEach((input) => {
    input.checked = values.includes(input.value);
  });
}

/* ---------- Data ---------- */

/** What gets sent to /api/recipes/generate. */
class RecipeQuery {
  constructor({ ingredients, filters, servings, exclude = [], shownRecipeIds = [] }) {
    this.ingredients = ingredients;
    this.filters = filters;
    this.servings = servings;
    this.exclude = exclude;
    this.shownRecipeIds = shownRecipeIds;
  }
  withShownRecipes(recipes) {
    return new RecipeQuery({
      ...this,
      shownRecipeIds: recipes.map((recipe) => recipe.id).filter(Boolean),
      // Keep the visible titles available if a local server has lost its cached recipes.
      exclude: recipes.map((recipe) => recipe.title).filter(Boolean)
    });
  }
  toJSON() {
    return {
      ingredients: this.ingredients,
      filters: this.filters,
      servings: this.servings,
      exclude: this.exclude,
      shownRecipeIds: this.shownRecipeIds
    };
  }
}

/** Talks to the recipe routes. */
class RecipeService {
  #api;
  constructor(api) { this.#api = api; }
  // A local AI model can take several minutes, so Generate waits up to 10.
  async generate(query) {
    return (await this.#api.post("/api/recipes/generate", query, { timeoutMs: 600000 })).recipes ?? [];
  }
  async search(ingredients) {
    return (await this.#api.get("/api/recipes/search", { ingredients: ingredients.join(",") })).recipes ?? [];
  }
  async refine(recipeIds, ingredients, filters) {
    return (await this.#api.post("/api/recipes/refine", { recipeIds, ingredients, filters })).recipes ?? [];
  }
  async saved() { return (await this.#api.get("/api/user-recipes/saved")).recipes ?? []; }
  removeSaved(recipeId) { return this.#api.delete(`/api/user-recipes/${encodeURIComponent(recipeId)}/save`); }
  // ASSUMPTION: this route does not exist yet in the backend.
  async recommended() { return (await this.#api.get("/api/recipes/recommended")).recipes ?? []; }
}

/* ---------- Screen pieces ---------- */

class RecipeCard {
  #r;
  constructor(recipe) { this.#r = recipe; }

  #dots() {
    const level = Math.min(4, Math.max(0, Math.trunc(Number(this.#r.difficulty)) || 0));
    if (!level) return null;
    const dots = document.createElement("span");
    dots.className = "dots";
    dots.title = `Difficulty ${level} of 4`;
    for (let index = 0; index < 4; index++) {
      const dot = document.createElement("i");
      dot.classList.toggle("on", index < level);
      dots.append(dot);
    }
    return dots;
  }

  element() {
    const r = this.#r;
    const card = document.createElement("article");
    card.className = "recipe";

    const recipeHref = r.id ? `recipe.html?id=${encodeURIComponent(r.id)}` : null;
    const titleText = r.title || "Untitled recipe";
    const imageUrl = recipeImageUrl(r.imageUrl);
    const header = document.createElement(imageUrl && recipeHref ? "a" : "div");
    const label = r.cuisine || r.mealType || r.foodCategory || "Recipe";
    header.className = imageUrl ? "recipe-photo" : "recipe-top";
    if (imageUrl) {
      if (recipeHref) {
        header.href = recipeHref;
        header.setAttribute("aria-label", `View ${titleText}`);
      }
      const photo = document.createElement("img");
      photo.src = imageUrl;
      photo.alt = "";
      photo.loading = "lazy";
      const caption = document.createElement("span");
      caption.textContent = label;
      header.append(photo, caption);
    } else {
      header.textContent = label;
    }

    const body = document.createElement("div");
    body.className = "recipe-body";
    const title = document.createElement("h3");
    title.textContent = titleText;
    const description = document.createElement("p");
    description.className = "desc";
    description.textContent = r.description ?? "";
    const facts = document.createElement("div");
    facts.className = "facts";
    const labels = [
      r.cookTime ? `${r.cookTime} min` : "",
      r.calories ? `~${r.calories} cal` : ""
    ];
    for (const text of labels.filter(Boolean)) {
      const fact = document.createElement("span");
      fact.textContent = text;
      facts.append(fact);
    }
    const dots = this.#dots();
    if (dots) facts.append(dots);
    body.append(title, description, facts);
    if (recipeHref) {
      const link = document.createElement("a");
      link.className = "btn small";
      link.href = recipeHref;
      link.textContent = "View recipe";
      body.append(link);
    }
    card.append(header, body);
    return card;
  }
}

/** "Your saved recipes" row for logged-in users (3.1.4 Save Recipes, 3.1.26 Remove Saved Recipe).
 *  Reuses RecipeCard and adds a Remove button to each card. */
class SavedRecipesView {
  #recipes; #panel; #row; #status;
  constructor(recipes, { panel, row, status }) {
    this.#recipes = recipes;
    this.#panel = panel;
    this.#row = row;
    this.#status = status;
  }

  async load() {
    try {
      const recipes = await this.#recipes.saved();
      this.#row.replaceChildren(...recipes.map((recipe) => this.#card(recipe)));
      this.#panel.hidden = !recipes.length;
    } catch {
      this.#panel.hidden = true; // Not available (e.g. no Supabase): leave the section hidden.
    }
  }

  #card(recipe) {
    const card = new RecipeCard(recipe).element();
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "ghost";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", `Remove ${recipe.title || "recipe"} from saved recipes`);
    remove.addEventListener("click", () => this.#remove(recipe, card, remove));
    card.querySelector(".recipe-body").append(remove);
    return card;
  }

  async #remove(recipe, card, button) {
    button.disabled = true;
    try {
      await this.#recipes.removeSaved(recipe.id);
      card.remove();
      this.#show(this.#row.children.length
        ? "Recipe removed from your saved recipes."
        : "Recipe removed. You have no saved recipes now.");
    } catch (err) {
      this.#show(err.message, true);
      button.disabled = false;
    }
  }

  #show(message, isError = false) {
    this.#status.textContent = message;
    this.#status.className = isError ? "error" : "";
    this.#status.hidden = !message;
  }
}

/** The ingredient chips, including inline editing. */
class IngredientList {
  #items = [];
  #els;
  #api = new ApiClient();
  #busy = false;
  #loaded = false;
  #onEdited;

  /** onEdited(oldName, newName) runs after an ingredient is renamed (3.1.23). */
  constructor(els, onEdited = () => {}) {
    this.#els = els;
    this.#onEdited = onEdited;
    els.form.addEventListener("submit", (event) => this.#submit(event));
    els.list.addEventListener("click", (event) => this.#onClick(event));
    this.render();
  }

  get items() { return this.#items.map(item => item.name); }
  restore(items) {
    if (!Session.isLoggedIn) this.#items = items.map(name => ({ name }));
    this.render();
  }
  async load() {
    if (!Session.isLoggedIn) return;
    await this.#run(async () => {
      this.#items = (await this.#api.get("/api/pantry/ingredients")).ingredients;
      this.#loaded = true;
    });
  }
  #status(message = "") {
    this.#els.status.textContent = message;
    this.#els.status.hidden = !message;
  }
  async #run(task) {
    if (this.#busy) return;
    this.#busy = true;
    this.render();
    this.#status();
    try { await task(); }
    catch (error) { this.#status(error.message); }
    finally { this.#busy = false; this.render(); }
  }
  #clean(value) { return value.trim().replace(/\s+/g, " "); }
  #exists(name, except = -1) {
    return this.#items.some((item, index) => index !== except && item.name.toLowerCase() === name.toLowerCase());
  }
  async #submit(event) {
    event.preventDefault();
    if (Session.isLoggedIn && !this.#loaded) return;
    const names = this.#els.input.value.split(",").map(value => this.#clean(value)).filter(Boolean);
    if (!names.length) return this.#status("Enter at least one ingredient.");
    await this.#run(async () => {
      for (const name of names) {
        if (this.#exists(name)) continue;
        if (Session.isLoggedIn) {
          this.#items = (await this.#api.post("/api/pantry/ingredients", { name })).ingredients;
        } else this.#items.push({ name });
      }
      this.#els.input.value = "";
    });
  }
  async #onClick(event) {
    const button = event.target.closest("button[data-action]");
    if (!button || this.#busy) return;
    const index = Number(button.dataset.index);
    const item = this.#items[index];
    if (!item) return;
    const path = `/api/pantry/ingredients/${encodeURIComponent(item.id)}`;
    const action = button.dataset.action;
    if (action === "edit") {
      const raw = window.prompt("Edit ingredient", item.name);
      if (raw === null) return;
      const name = this.#clean(raw);
      if (!name || this.#exists(name, index)) return this.#status("Enter a unique ingredient name.");
      const oldName = item.name;
      let edited = false;
      await this.#run(async () => {
        if (Session.isLoggedIn) this.#items = (await this.#api.put(path, { name })).ingredients;
        else item.name = name;
        edited = true;
      });
      if (edited && name !== oldName) this.#onEdited(oldName, name);
    } else if (action === "remove") {
      await this.#run(async () => {
        if (Session.isLoggedIn) this.#items = (await this.#api.delete(path)).ingredients;
        else this.#items.splice(index, 1);
      });
    } else if (action === "favorite" && Session.isLoggedIn) {
      await this.#run(async () => {
        const result = item.favorite ? await this.#api.delete(path + "/favorite") : await this.#api.post(path + "/favorite");
        this.#items = result.ingredients;
      });
    }
  }
  render() {
    const disabled = this.#busy || (Session.isLoggedIn && !this.#loaded);
    this.#els.input.disabled = disabled;
    this.#els.form.querySelector("button[type=submit]").disabled = disabled;
    this.#els.list.replaceChildren(...this.#items.map((item, index) => {
      const chip = document.createElement("li");
      chip.className = "chip";
      const button = (action, text, label, css) => {
        const el = document.createElement("button");
        el.type = "button";
        el.className = css;
        el.dataset.action = action;
        el.dataset.index = String(index);
        el.textContent = text;
        el.setAttribute("aria-label", label);
        el.disabled = disabled;
        return el;
      };
      chip.append(button("edit", item.name, `Edit ${item.name}`, "chip-text"));
      if (Session.isLoggedIn) {
        const favorite = button("favorite", item.favorite ? "★" : "☆", `Favorite ${item.name}`, "chip-text");
        favorite.setAttribute("aria-pressed", String(Boolean(item.favorite)));
        chip.append(favorite);
      }
      chip.append(button("remove", "×", `Remove ${item.name}`, "chip-x"));
      return chip;
    }));
    this.#els.empty.hidden = this.#items.length > 0;
    this.#els.findBtn.disabled = disabled || !this.#items.length;
    this.#els.count.textContent = this.#items.length || "";
  }
}

/** Dropdowns, number boxes, and the two collapsible checkbox lists. */
class FilterPanel {
  static SELECTS = ["cookMethod", "mealType", "foodCategory", "cuisine", "flavor", "spiceLevel", "difficulty"];
  static NUMBERS = ["minCalories", "maxCalories", "maxCookTime", "servings"];
  #root;

  constructor(root) {
    this.#root = root;
    FilterPanel.SELECTS.forEach((id) => {
      $(id).innerHTML = `<option value="">Any</option>` +
        OPTIONS[id].map((v) => `<option value="${v}">${v}</option>`).join("");
    });
    this.#fillChecks("allergyOptions", OPTIONS.allergies, "allergy");
    this.#fillChecks("dietOptions", OPTIONS.diets, "diet");
    root.addEventListener("change", () => this.#updateBadges());
  }

  #fillChecks(id, values, name) {
    $(id).innerHTML = values
      .map((v) => `<label><input type="checkbox" name="${name}" value="${v}"><span>${v}</span></label>`)
      .join("");
  }
  #checked(name) {
    return [...this.#root.querySelectorAll(`input[name="${name}"]:checked`)].map((c) => c.value);
  }
  #number(id) {
    const raw = $(id).value.trim();
    const n = Number(raw);
    return raw === "" || !Number.isFinite(n) ? null : n;
  }
  #updateBadges() {
    $("allergyBadge").textContent = this.#checked("allergy").length || "";
    $("dietBadge").textContent = this.#checked("diet").length || "";
  }

  get servings() { return Math.max(1, this.#number("servings") || 2); }

  read() {
    const select = (id) => $(id).value || null;
    return {
      allergies: this.#checked("allergy"),
      dietaryRestrictions: this.#checked("diet"),
      cookMethod: select("cookMethod"),
      mealType: select("mealType"),
      foodCategory: select("foodCategory"),
      cuisine: select("cuisine"),
      flavor: select("flavor"),
      spiceLevel: this.#number("spiceLevel"),
      maxDifficulty: this.#number("difficulty"),
      minCalories: this.#number("minCalories"),
      maxCalories: this.#number("maxCalories"),
      maxCookTime: this.#number("maxCookTime")
    };
  }

  restore(filters, servings) {
    const values = { ...filters, difficulty: filters.maxDifficulty, servings };
    for (const id of [...FilterPanel.SELECTS, ...FilterPanel.NUMBERS]) {
      $(id).value = values[id] ?? "";
    }
    restoreChecks(this.#root, "allergy", filters.allergies);
    restoreChecks(this.#root, "diet", filters.dietaryRestrictions);
    this.#updateBadges();
  }

  /** Returns a message if the filters don't make sense, otherwise null. */
  validate() {
    const { minCalories: lo, maxCalories: hi, maxCookTime } = this.read();
    if ((lo !== null && lo < 0) || (hi !== null && hi < 0)) return "Calories can't be negative.";
    if (lo !== null && hi !== null && lo > hi) return "Min calories must be lower than max calories.";
    if (!$("maxCookTime").validity.valid || (maxCookTime !== null && !Number.isSafeInteger(maxCookTime))) {
      return "Enter a whole number of minutes greater than zero for max cook time.";
    }
    return null;
  }

  clear() {
    this.#root.querySelectorAll("input[type=checkbox]").forEach((c) => (c.checked = false));
    FilterPanel.SELECTS.forEach((id) => ($(id).value = ""));
    ["minCalories", "maxCalories", "maxCookTime"].forEach((id) => ($(id).value = ""));
    this.#updateBadges();
  }
}

/** Filters for search results: search first, then narrow down. */
class RefinePanel {
  #els; #onChange;

  constructor(els, onChange) {
    this.#els = els;
    this.#onChange = onChange;
    this.#fillChecks(els.allergies, OPTIONS.allergies, "refineAllergy");
    this.#fillChecks(els.diets, OPTIONS.diets, "refineDiet");
    els.root.addEventListener("change", (event) => {
      this.#updateCustomLimit();
      if (els.missing.value === "custom") {
        if (event.target === els.missing) els.customMissing.focus();
        if (!els.customMissing.reportValidity()) return;
      }
      this.#onChange();
    });
    els.clear.addEventListener("click", () => { this.reset(); this.#onChange(); });
  }

  #fillChecks(el, values, name) {
    el.replaceChildren(...values.map((value) => this.#checkbox(name, value, value)));
  }

  #checkbox(name, value, text) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = name;
    input.value = value;
    const caption = document.createElement("span");
    caption.textContent = text;
    label.append(input, caption);
    return label;
  }
  #checked(name) {
    return [...this.#els.root.querySelectorAll(`input[name="${name}"]:checked`)].map((c) => c.value);
  }

  /** Show the panel for a new set of search results. Categories come from the results, with counts. */
  show(recipes) {
    const counts = new Map();
    recipes.forEach((r) => { if (r.foodCategory) counts.set(r.foodCategory, (counts.get(r.foodCategory) || 0) + 1); });
    const categories = [...counts.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([name, count]) => this.#checkbox("refineCategory", name, `${name} (${count})`));
    this.#els.categories.replaceChildren(...categories);

    this.reset();
    this.#els.root.hidden = false;
  }
  hide() { this.#els.root.hidden = true; }

  #updateCustomLimit() {
    this.#els.customLimit.hidden = this.#els.missing.value !== "custom";
  }

  reset() {
    this.#els.root.querySelectorAll("input[type=checkbox]").forEach((c) => (c.checked = false));
    this.#els.missing.value = "";
    this.#els.customMissing.value = "";
    this.#updateCustomLimit();
  }

  restore(filters) {
    restoreChecks(this.#els.root, "refineCategory", filters.categories);
    restoreChecks(this.#els.root, "refineAllergy", filters.allergies);
    restoreChecks(this.#els.root, "refineDiet", filters.dietaryRestrictions);
    const limit = filters.maxMissing === null ? "" : String(filters.maxMissing);
    const preset = [...this.#els.missing.options].some((option) => option.value === limit);
    this.#els.missing.value = preset ? limit : "custom";
    this.#els.customMissing.value = preset ? "" : limit;
    this.#updateCustomLimit();
  }

  get isEmpty() {
    const f = this.read();
    return !f.categories.length && !f.allergies.length && !f.dietaryRestrictions.length && f.maxMissing === null;
  }

  read() {
    const selected = this.#els.missing.value;
    const missing = selected === "custom" ? this.#els.customMissing.value : selected;
    return {
      categories: this.#checked("refineCategory"),
      allergies: this.#checked("refineAllergy"),
      dietaryRestrictions: this.#checked("refineDiet"),
      maxMissing: missing === "" ? null : Number(missing)
    };
  }

  count(shown, total) {
    this.#els.count.textContent = shown === total ? `${total} recipes` : `Showing ${shown} of ${total} recipes`;
  }
}

/** Status line + recipe grid + regenerate button. */
class ResultsView {
  #els;
  #view = null;
  constructor(els) { this.#els = els; }

  get view() { return this.#view; }

  status(message = "", isError = false) {
    this.#els.status.textContent = message;
    this.#els.status.className = isError ? "error" : "";
    this.#els.status.hidden = !message;
  }
  show(recipes, { canRegenerate = true, emptyMessage = "No recipes found. Try changing your ingredients or filters." } = {}) {
    this.#view = { recipes, canRegenerate, emptyMessage };
    this.#els.regenerate.hidden = !(canRegenerate && recipes.length > 0);
    this.#els.grid.replaceChildren(...recipes.map((recipe) => new RecipeCard(recipe).element()));
    this.status(recipes.length ? "" : emptyMessage);
  }
  setBusy(busy) {
    this.#els.generate.disabled = busy;
    this.#els.regenerate.disabled = busy;
  }
}

/** Top-right Menu button: Account/Log out for members, Log in/Sign up for guests. */
class MenuController {
  #button; #panel;
  constructor(button, panel, onLogout) {
    this.#button = button;
    this.#panel = panel;
    this.#panel.addEventListener("click", (e) => {
      if (e.target.id === "logoutBtn") onLogout();
      // Guests go back to the first screen, which has Log in and Create an account.
      if (e.target.id === "loginLink") { Session.logOut(); location.reload(); }
    });
    button.addEventListener("click", (e) => { e.stopPropagation(); this.#toggle(this.#panel.hidden); });
    document.addEventListener("click", () => this.#toggle(false));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") this.#toggle(false); });
  }
  #toggle(open) {
    this.#panel.hidden = !open;
    this.#button.setAttribute("aria-expanded", String(open));
  }
  render() {
    this.#panel.innerHTML = Session.isLoggedIn
      ? `<a href="account.html">Account</a><button type="button" id="logoutBtn">Log out</button>`
      : `<button type="button" id="loginLink">Log in or sign up</button>`;
  }
}

/** Shows exactly one of: landing, welcome, app. */
class ScreenManager {
  static NAMES = ["landing", "welcome", "app"];
  show(name) { ScreenManager.NAMES.forEach((n) => ($(n).hidden = n !== name)); }
}

/** The login screen shown first: log in (main), create account, or continue as guest. */
class AuthScreen {
  #api; #callbacks; #mode = "login";

  constructor(api, callbacks) {
    this.#api = api;
    this.#callbacks = callbacks;
    $("loginForm").addEventListener("submit", (e) => this.#submit(e, "login"));
    $("signupForm").addEventListener("submit", (e) => this.#submit(e, "signup"));
    $("modeBtn").addEventListener("click", () => this.#setMode(this.#mode === "login" ? "signup" : "login"));
    $("guestBtn").addEventListener("click", callbacks.onGuest);
    $("showPassword").addEventListener("change", (e) => {
      $("loginPassword").type = e.target.checked ? "text" : "password";
    });
  }

  #setMode(mode, message = "") {
    this.#mode = mode;
    $("loginForm").hidden = mode !== "login";
    $("signupForm").hidden = mode !== "signup";
    $("modeBtn").textContent = mode === "login" ? "Create an account" : "Back to log in";
    this.#status(message);
    $(mode === "login" ? "loginEmail" : "signupName").focus();
  }

  #status(message = "", isError = false) {
    const el = $("authStatus");
    el.textContent = message;
    el.className = "auth-status" + (isError ? " error" : "");
    el.hidden = !message;
  }

  #read(mode) {
    const text = (id) => $(id).value.trim();
    const email = text(mode === "login" ? "loginEmail" : "signupEmail");
    const password = $(mode === "login" ? "loginPassword" : "signupPassword").value;
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return { error: "Enter a valid email address." };
    if (!password) return { error: "Enter your password." };
    if (mode === "login") return { data: { email, password } };
    const username = text("signupName");
    if (!username) return { error: "Choose a username." };
    if (password.length < 8) return { error: "Use a password of at least 8 characters." };
    return { data: { username, email, password } };
  }

  async #submit(event, mode) {
    event.preventDefault();
    const { data: credentials, error } = this.#read(mode);
    if (error) return this.#status(error, true);

    const button = event.currentTarget.querySelector("button[type=submit]");
    button.disabled = true;
    this.#status(mode === "login" ? "Logging in..." : "Creating your account...");
    try {
      const reply = await this.#api.post(`/api/auth/${mode}`, credentials);
      if (reply.access_token) {
        const user = reply.user || {};
        Session.logIn({
          token: reply.access_token,
          username: reply.username || user.username || user.name || credentials.username || credentials.email.split("@")[0]
        });
        $("loginPassword").value = "";
        $("signupPassword").value = "";
        this.#callbacks.onAuthenticated();
      } else if (mode === "signup") {
        this.#setMode("login", reply.message || "Account created. Log in to continue.");
      } else {
        this.#status("The server accepted the login but sent no token.", true);
      }
    } catch (err) {
      this.#status(err.status === 404 ? "Accounts aren't available yet: the backend has no /api/auth routes." : err.message, true);
    } finally {
      button.disabled = false;
    }
  }
}

/* ---------- The app ---------- */

class PantryApp {
  static #viewKey = "portablePantry.recipeView";
  #api = new ApiClient();
  #recipes = new RecipeService(this.#api);
  #saved = new SavedRecipesView(this.#recipes, { panel: $("savedPanel"), row: $("savedRecipes"), status: $("savedStatus") });
  #screens = new ScreenManager();
  #auth = new AuthScreen(this.#api, {
    onGuest: () => { Session.startGuest(); this.#enter(); },
    onAuthenticated: () => this.start()
  });
  #ingredients = new IngredientList({
    form: $("ingredientForm"), input: $("ingredientInput"), list: $("ingredientList"),
    status: $("ingredientStatus"), findBtn: $("searchListBtn"),
    empty: $("ingredientEmpty"), count: $("ingredientCount")
  }, (oldName, newName) => this.#ingredientEdited(oldName, newName));
  #filters = new FilterPanel($("filtersPanel"));
  #results = new ResultsView({
    status: $("status"), grid: $("results"), regenerate: $("regenerateBtn"), generate: $("generateBtn")
  });
  #menu = new MenuController($("menuBtn"), $("menu"), () => this.#logout());
  #refine = new RefinePanel({
    root: $("refine"), categories: $("refineCategories"), allergies: $("refineAllergies"), diets: $("refineDiets"),
    missing: $("refineMissing"), customLimit: $("refineCustomLimit"), customMissing: $("refineCustomMissing"),
    clear: $("refineClear"), count: $("refineCount")
  }, () => this.#refineSearch());
  #searchResults = [];     // everything the last search returned, before filters
  #searchIngredients = [];
  #searchFilters = null;  // filters applied to the results currently shown
  #lastQuery = null;
  #profile = null;
  #busy = false;
  #requestId = 0; // only the newest request may update the screen

  constructor() {
    $("generateBtn").addEventListener("click", () => this.#generate(this.#buildQuery()));
    $("regenerateBtn").addEventListener("click", () => this.#regenerate());
    $("clearFiltersBtn").addEventListener("click", () => this.#filters.clear());
    $("searchBtn").addEventListener("click", () => this.#search());
    $("searchListBtn").addEventListener("click", () => this.#search(this.#ingredients.items));
    $("searchInput").addEventListener("keydown", (e) => { if (e.key === "Enter") this.#search(); });
    $("savePreferencesBtn").addEventListener("click", () => this.#savePreferences());
    window.addEventListener("pagehide", () => this.#saveView());
  }

  async start() {
    if (Session.isLoggedIn && !Session.hasWelcomed) {
      Session.markWelcomed();
      $("welcomeName").textContent = "Welcome, " + Session.username;
      this.#screens.show("welcome");
      await sleep(2500);
      this.#enter();
    } else if (Session.isLoggedIn || Session.isGuest) {
      this.#enter();
    } else {
      this.#screens.show("landing");
    }
  }

  #enter() {
    this.#screens.show("app");
    this.#menu.render();
    this.#restoreView();
    if (Session.isLoggedIn) {
      this.#saved.load();
      this.#ingredients.load();
      this.#loadProfile();
      this.#loadRecommended();
    }
  }

  /** 3.1.13 Logout: ends the session on the server, then forgets it in this tab. */
  async #logout() {
    try { await this.#api.post("/api/auth/logout"); }
    catch { /* Already logged out or offline: the tab still forgets the session. */ }
    Session.logOut();
    location.reload();
  }

  async #loadProfile() {
    $("profilePreferences").hidden = false;
    $("savePreferencesBtn").disabled = true;
    try {
      this.#profile = await this.#api.get("/api/account/profile");
      const filters = this.#filters.read();
      this.#filters.restore({ ...filters, allergies: this.#profile.allergies,
        dietaryRestrictions: this.#profile.dietaryRestrictions }, this.#filters.servings);
      $("savePreferencesBtn").disabled = false;
    } catch (error) { $("profileStatus").textContent = error.message; }
  }

  async #savePreferences() {
    const { allergies, dietaryRestrictions } = this.#filters.read();
    $("savePreferencesBtn").disabled = true;
    try {
      this.#profile = await this.#api.put("/api/account/profile", { allergies, dietaryRestrictions });
      $("profileStatus").textContent = "Preferences saved.";
    } catch (error) { $("profileStatus").textContent = error.message; }
    finally { $("savePreferencesBtn").disabled = false; }
  }

  #saveView() {
    if ($("app").hidden || (!Session.isGuest && !Session.isLoggedIn)) return;
    const state = {
      form: this.#buildQuery(),
      searchText: $("searchInput").value,
      searchResults: this.#searchResults,
      searchIngredients: this.#searchIngredients,
      searchFilters: this.#searchFilters,
      lastQuery: this.#lastQuery,
      view: this.#results.view
    };
    try {
      sessionStorage.setItem(PantryApp.#viewKey, JSON.stringify(state));
    } catch {
      // Browsing still works if the tab cannot save a snapshot.
    }
  }

  #restoreView() {
    let state;
    try {
      state = JSON.parse(sessionStorage.getItem(PantryApp.#viewKey));
    } catch {
      return;
    }
    if (!state) return;

    this.#ingredients.restore(state.form.ingredients);
    this.#filters.restore(state.form.filters, state.form.servings);
    $("searchInput").value = state.searchText;
    this.#searchResults = state.searchResults;
    this.#searchIngredients = state.searchIngredients;
    this.#searchFilters = state.searchFilters;
    this.#lastQuery = state.lastQuery ? new RecipeQuery(state.lastQuery) : null;

    const view = state.view;
    if (!view) return;
    this.#results.show(view.recipes, view);
    if (!view.canRegenerate && this.#searchResults.length) {
      this.#refine.show(this.#searchResults);
      if (this.#searchFilters) this.#refine.restore(this.#searchFilters);
      this.#refine.count(view.recipes.length, this.#searchResults.length);
    }
  }

  async #loadRecommended() {
    try {
      const recipes = await this.#recipes.recommended();
      if (!recipes.length) return;
      $("recommended").replaceChildren(...recipes.map((recipe) => new RecipeCard(recipe).element()));
      $("recommendedPanel").hidden = false;
    } catch { /* No recommendations yet: leave the section hidden. */ }
  }

  #buildQuery() {
    return new RecipeQuery({
      ingredients: this.#ingredients.items,
      filters: {
        ...this.#filters.read(),
        allergies: [...new Set([...(this.#profile?.allergies || []), ...this.#filters.read().allergies])],
        dietaryRestrictions: [...new Set([...(this.#profile?.dietaryRestrictions || []), ...this.#filters.read().dietaryRestrictions])]
      },
      servings: this.#filters.servings
    });
  }

  #explain(err, fallback) {
    if (err.status === 401) { this.#menu.render(); return "Your session expired. Please log in again."; }
    return `${fallback} ${err.message}`;
  }

  async #generate(query) {
    if (this.#busy) return;
    if (!query.ingredients.length) return this.#results.status("Add at least one ingredient before generating recipes.", true);
    if (Session.isLoggedIn && !this.#profile) return this.#results.status("Load your profile before generating recipes.", true);
    const problem = this.#filters.validate();
    if (problem) return this.#results.status(problem, true);

    const id = ++this.#requestId;
    this.#refine.hide();
    this.#busy = true;
    this.#results.setBusy(true);
    this.#results.status("Generating recipes with AI. This can take a minute or two...");
    try {
      const recipes = await this.#recipes.generate(query);
      if (id !== this.#requestId) return;
      this.#lastQuery = query;
      this.#results.show(recipes);
    } catch (err) {
      if (id === this.#requestId) this.#results.status(this.#explain(err, "Could not generate recipes."), true);
    } finally {
      this.#busy = false;
      this.#results.setBusy(false);
    }
  }

  #regenerate() {
    const view = this.#results.view;
    if (this.#lastQuery && view?.canRegenerate) this.#generate(this.#lastQuery.withShownRecipes(view.recipes));
  }

  /** 3.1.23 Edit Ingredients: refresh the recipe list that used the old ingredient.
      Search results are searched again with the edited list. AI recipes take
      minutes to make, so for those the user is asked to press Generate instead. */
  #ingredientEdited(oldName, newName) {
    const used = (names) => names?.some((n) => n.toLowerCase() === oldName.toLowerCase());
    const view = this.#results.view;
    if (!view || this.#busy) return;
    if (!view.canRegenerate && used(this.#searchIngredients)) {
      this.#search(this.#searchIngredients.map((n) => (n.toLowerCase() === oldName.toLowerCase() ? newName : n)));
    } else if (view.canRegenerate && used(this.#lastQuery?.ingredients)) {
      this.#results.status(`You changed ${oldName} to ${newName}. Press Generate to update these recipes.`);
    }
  }

  /** Searches TheMealDB. Uses the search box (comma-separated), or the ingredient list if it is empty. */
  async #search(fromList) {
    const typed = $("searchInput").value.split(",").map((s) => s.trim()).filter(Boolean);
    const ingredients = fromList ?? (typed.length ? typed : this.#ingredients.items);
    if (!ingredients.length) return this.#results.status("Add or type at least one ingredient to search for.", true);
    const id = ++this.#requestId;
    this.#refine.hide();
    this.#results.status("Searching...");
    try {
      const recipes = await this.#recipes.search(ingredients);
      if (id !== this.#requestId) return;
      this.#searchResults = recipes;
      this.#searchIngredients = ingredients;
      this.#searchFilters = null;
      this.#results.show(recipes, { canRegenerate: false });
      if (recipes.length) {
        this.#refine.show(recipes);
        this.#refine.count(recipes.length, recipes.length);
      }
    } catch (err) {
      if (id === this.#requestId) this.#results.status(this.#explain(err, "Search failed."), true);
    }
  }

  /** Re-filter the last search results on the server whenever a result filter changes. */
  async #refineSearch() {
    const all = this.#searchResults;
    const id = ++this.#requestId;
    if (this.#refine.isEmpty) {
      this.#searchFilters = null;
      this.#results.show(all, { canRegenerate: false });
      return this.#refine.count(all.length, all.length);
    }
    const filters = this.#refine.read();
    try {
      const recipes = await this.#recipes.refine(all.map((r) => r.id), this.#searchIngredients, filters);
      if (id !== this.#requestId) return;
      this.#searchFilters = filters;
      this.#results.show(recipes, { canRegenerate: false, emptyMessage: "No recipes match these filters. Try clearing some." });
      this.#refine.count(recipes.length, all.length);
    } catch (err) {
      if (id === this.#requestId) this.#results.status(this.#explain(err, "Could not filter the results."), true);
    }
  }
}

new PantryApp().start();
