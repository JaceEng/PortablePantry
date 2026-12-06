-- Account and pantry data for use cases 3.1.10 Create an Account, 3.1.12 Login,
-- 3.1.14 Edit Account, 3.1.11 Reset Account, 3.1.3 Delete Account,
-- 3.1.5 Save Dietary Restrictions to Profile, 3.1.21 Save Allergies to Profile,
-- 3.1.7 Enter Ingredients, 3.1.8 Remove Ingredients, 3.1.18 Save Ingredients to Profile,
-- 3.1.22 Favorite Ingredients, and 3.1.23 Edit Ingredients.
-- Used by backend/repositories/user_repository.py and backend/repositories/pantry_repository.py.
--
-- Apply after 20261129000000_portable_recipes.sql and 20261203000000_user_recipe_data.sql.
-- Passwords are never stored here: Supabase Auth (auth.users) keeps them.
-- Deleting the Supabase Auth user removes both rows (on delete cascade).
-- A trigger creates the profile row for every new Supabase Auth user.

begin;

-- One row per account: the User and UserProfile fields that Supabase Auth does not keep.
create table public.user_profiles (
    user_id uuid primary key references auth.users (id) on delete cascade,
    username text not null check (char_length(btrim(username)) between 1 and 60),
    email text not null default '' check (email = lower(email)),
    display_name text not null check (char_length(btrim(display_name)) between 1 and 60),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Usernames are unique regardless of case ("email or username is not available").
create unique index user_profiles_username_key on public.user_profiles (lower(username));
create index user_profiles_email_idx on public.user_profiles (email);

-- One row per account: the Pantry. Each list is a JSON array so one upsert
-- replaces the whole pantry at once (PantryRepository.save).
--   saved_ingredients:       [{"id", "name", "category", "quantity", "unit"}, ...]
--   favorite_ingredient_ids: ["<ingredient id>", ...] (each one is in saved_ingredients)
--   allergies:               [{"id", "name"}, ...]
--   dietary_restrictions:    [{"id", "name"}, ...]
-- Saved and completed recipes stay in saved_recipes and completed_recipes.
create table public.user_pantries (
    user_id uuid primary key references auth.users (id) on delete cascade,
    saved_ingredients jsonb not null default '[]'::jsonb
        check (jsonb_typeof(saved_ingredients) = 'array'),
    favorite_ingredient_ids jsonb not null default '[]'::jsonb
        check (jsonb_typeof(favorite_ingredient_ids) = 'array'),
    allergies jsonb not null default '[]'::jsonb
        check (jsonb_typeof(allergies) = 'array'),
    dietary_restrictions jsonb not null default '[]'::jsonb
        check (jsonb_typeof(dietary_restrictions) = 'array'),
    updated_at timestamptz not null default now()
);

-- Same access rule as the other tables: Row Level Security is on and the browser
-- roles get no access. Only the Flask backend's server-side key reads and writes,
-- and it always filters by the user id from a verified login token.
alter table public.user_profiles enable row level security;
alter table public.user_pantries enable row level security;

revoke all on table public.user_profiles from public, anon, authenticated;
revoke all on table public.user_pantries from public, anon, authenticated;

grant select, insert, update, delete on table public.user_profiles to service_role;
grant select, insert, update, delete on table public.user_pantries to service_role;

-- Every Supabase Auth user gets a profile row, including users added from the
-- dashboard (Authentication > Users > Add user), so they can log in too.
-- The username comes from the sign-up metadata, or else the part of the email
-- before the @. If that username is taken, the first 8 characters of the user
-- id are added to it. AuthService.create_account then saves the same row again.
create function public.create_profile_for_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    wanted text := left(btrim(coalesce(
        nullif(btrim(new.raw_user_meta_data ->> 'username'), ''),
        nullif(split_part(coalesce(new.email, ''), '@', 1), ''),
        'user')), 51);
begin
    if exists (select 1 from public.user_profiles where lower(username) = lower(wanted)) then
        wanted := wanted || '-' || left(new.id::text, 8);
    end if;
    insert into public.user_profiles (user_id, username, email, display_name)
    values (new.id, wanted, lower(coalesce(new.email, '')), wanted)
    on conflict (user_id) do nothing;
    return new;
end;
$$;

revoke all on function public.create_profile_for_new_user() from public, anon, authenticated;

create trigger create_profile_after_signup
    after insert on auth.users
    for each row execute function public.create_profile_for_new_user();

-- Users that already existed before this migration get their profile row now.
insert into public.user_profiles (user_id, username, email, display_name)
select u.id, names.username, lower(coalesce(u.email, '')), names.username
from auth.users u
cross join lateral (
    select left(btrim(coalesce(
        nullif(btrim(u.raw_user_meta_data ->> 'username'), ''),
        nullif(split_part(coalesce(u.email, ''), '@', 1), ''),
        'user')), 51) || '-' || left(u.id::text, 8) as username
) names
on conflict (user_id) do nothing;

commit;
