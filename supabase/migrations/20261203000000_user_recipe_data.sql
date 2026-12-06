-- Per-user recipe data for use cases 3.1.4 Save Recipes, 3.1.26 Remove Saved Recipe,
-- 3.1.20 Rate Recipe, 3.1.29 Add Personal Notes, and 3.1.30 Mark Recipe as Completed.
-- Used by backend/repositories/user_recipe_repository.py.
--
-- Each table links one Supabase Auth user to one recipe in public.portable_recipes.
-- The (user_id, recipe_id) primary key stops duplicate rows. Deleting a user's
-- account removes their rows (on delete cascade). Removing a saved recipe deletes
-- only the link row, never the shared recipe.

begin;

create table public.saved_recipes (
    user_id uuid not null references auth.users (id) on delete cascade,
    recipe_id text not null references public.portable_recipes (id) on delete cascade,
    saved_at timestamptz not null default now(),
    primary key (user_id, recipe_id)
);

create table public.completed_recipes (
    user_id uuid not null references auth.users (id) on delete cascade,
    recipe_id text not null references public.portable_recipes (id) on delete cascade,
    completed_at timestamptz not null default now(),
    primary key (user_id, recipe_id)
);

create table public.recipe_ratings (
    user_id uuid not null references auth.users (id) on delete cascade,
    recipe_id text not null references public.portable_recipes (id) on delete cascade,
    stars smallint not null check (stars between 1 and 5),
    primary key (user_id, recipe_id)
);

create table public.personal_notes (
    user_id uuid not null references auth.users (id) on delete cascade,
    recipe_id text not null references public.portable_recipes (id) on delete cascade,
    note_text text not null check (char_length(note_text) between 1 and 2000),
    updated_at timestamptz not null default now(),
    primary key (user_id, recipe_id)
);

-- Same access rule as public.portable_recipes: Row Level Security is on and
-- the browser roles (anon, authenticated) get no access at all. Only the Flask
-- backend, using the server-side key from backend/.env, reads and writes these
-- tables, and it always filters by the user id from a verified login token.
alter table public.saved_recipes enable row level security;
alter table public.completed_recipes enable row level security;
alter table public.recipe_ratings enable row level security;
alter table public.personal_notes enable row level security;

revoke all on table public.saved_recipes from public, anon, authenticated;
revoke all on table public.completed_recipes from public, anon, authenticated;
revoke all on table public.recipe_ratings from public, anon, authenticated;
revoke all on table public.personal_notes from public, anon, authenticated;

grant select, insert, update, delete on table public.saved_recipes to service_role;
grant select, insert, update, delete on table public.completed_recipes to service_role;
grant select, insert, update, delete on table public.recipe_ratings to service_role;
grant select, insert, update, delete on table public.personal_notes to service_role;

commit;
