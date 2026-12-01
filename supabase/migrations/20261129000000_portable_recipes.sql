begin;

create table public.portable_recipes (
    id text primary key,
    recipe jsonb not null,
    constraint portable_recipe_matches_id
        check (jsonb_typeof(recipe) = 'object' and coalesce(recipe ->> 'id' = id, false))
);

alter table public.portable_recipes enable row level security;
revoke all on table public.portable_recipes from public, anon, authenticated;
grant select, insert, update on table public.portable_recipes to service_role;

commit;
