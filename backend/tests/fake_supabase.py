"""An in-memory stand-in for a Supabase project, for tests and local demos.

It answers the HTTP calls the real supabase-py client makes (Supabase Auth and
the PostgREST table API), so the real repositories, services, and controllers
run unchanged. Only the parts Portable Pantry uses are implemented, and it
follows the rules of the SQL migrations: primary keys, the unique username,
foreign keys to auth.users, and on-delete-cascade when an account is deleted.

Use it by passing FakeSupabase.connect in place of supabase.create_client:
    monkeypatch.setattr(supabase_persistence_factory, "create_client", fake.connect)
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote
from uuid import uuid4

import httpx
from supabase import Client, ClientOptions, create_client

SERVER_KEY = "test-server-key"

# Table -> primary key columns (from supabase/migrations/*.sql).
PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "portable_recipes": ("id",),
    "saved_recipes": ("user_id", "recipe_id"),
    "completed_recipes": ("user_id", "recipe_id"),
    "recipe_ratings": ("user_id", "recipe_id"),
    "personal_notes": ("user_id", "recipe_id"),
    "user_profiles": ("user_id",),
    "user_pantries": ("user_id",),
}
DEFAULT_TIMESTAMPS = {"saved_recipes": "saved_at", "completed_recipes": "completed_at"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FakeSupabase:
    def __init__(self, *, confirmation_required: bool = False) -> None:
        self.confirmation_required = confirmation_required
        self.tables: dict[str, list[dict[str, Any]]] = {name: [] for name in PRIMARY_KEYS}
        self.users: dict[str, dict[str, Any]] = {}        # auth.users by id
        self.passwords: dict[str, str] = {}               # user id -> password
        self.confirmed: set[str] = set()                  # user ids with a confirmed email
        self.sessions: dict[str, str] = {}                # access token -> user id
        self.requests: list[httpx.Request] = []
        self._http_clients: list[httpx.Client] = []

    # ----- Plumbing -----

    def connect(self, url: str, key: str, *, options: ClientOptions | None = None) -> Client:
        """Drop-in replacement for supabase.create_client."""
        options = options or ClientOptions(auto_refresh_token=False, persist_session=False)
        http = httpx.Client(transport=httpx.MockTransport(self.respond))
        self._http_clients.append(http)
        options.httpx_client = http
        return create_client(url, key, options=options)

    def close(self) -> None:
        for http in self._http_clients:
            http.close()

    def respond(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path.startswith("/auth/v1/"):
            return self._auth(request, path.removeprefix("/auth/v1/"))
        if path.startswith("/rest/v1/"):
            if request.headers.get("apikey") != SERVER_KEY or \
                    request.headers.get("authorization") != f"Bearer {SERVER_KEY}":
                # The tables only allow the server key (RLS + revoke in the migrations).
                return httpx.Response(401, json={"code": "42501", "message": "permission denied"})
            return self._rest(request, path.removeprefix("/rest/v1/"))
        return httpx.Response(404, json={"message": "not found"})

    # ----- Supabase Auth -----

    def add_user(self, email: str, password: str, username: str | None = None, *, confirmed: bool = True) -> str:
        """Creates an auth user directly, like the dashboard's Add user. Like the
        create_profile_after_signup trigger in the migration, it also adds the
        user's user_profiles row."""
        user_id = str(uuid4())
        self.users[user_id] = {
            "id": user_id, "aud": "authenticated", "role": "authenticated", "email": email.lower(),
            "created_at": _now(), "app_metadata": {"provider": "email"},
            "user_metadata": {"username": username} if username else {},
            "identities": [{"id": user_id, "identity_id": str(uuid4()), "user_id": user_id,
                            "identity_data": {}, "provider": "email", "created_at": _now()}],
        }
        self.passwords[user_id] = password
        if confirmed:
            self.confirmed.add(user_id)
        wanted = ((username or "").strip() or email.split("@")[0] or "user")[:51]
        if any(r["username"].lower() == wanted.lower() for r in self.tables["user_profiles"]):
            wanted += "-" + user_id[:8]
        self.tables["user_profiles"].append({"user_id": user_id, "username": wanted, "email": email.lower(),
                                             "display_name": wanted, "created_at": _now(), "updated_at": _now()})
        return user_id

    def _session(self, user_id: str) -> httpx.Response:
        token = f"token-{uuid4()}"
        self.sessions[token] = user_id
        return httpx.Response(200, json={
            "access_token": token, "refresh_token": str(uuid4()), "token_type": "bearer",
            "expires_in": 3600, "user": self.users[user_id],
        })

    def _user_by_email(self, email: str) -> dict[str, Any] | None:
        return next((u for u in self.users.values() if u["email"] == email.lower()), None)

    @staticmethod
    def _error(status: int, code: str, message: str) -> httpx.Response:
        return httpx.Response(status, json={"code": code, "msg": message, "error_code": code})

    def _auth(self, request: httpx.Request, route: str) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        if route == "signup":
            existing = self._user_by_email(body["email"])
            if existing:
                if self.confirmation_required:  # Supabase hides that the email is taken
                    return httpx.Response(200, json={**existing, "id": str(uuid4()), "identities": []})
                return self._error(422, "user_already_exists", "User already registered")
            if len(body["password"]) < 6:
                return httpx.Response(422, json={"code": "weak_password", "msg": "Password too short",
                                                 "weak_password": {"reasons": ["length"]}})
            user_id = self.add_user(body["email"], body["password"], (body.get("data") or {}).get("username"),
                                    confirmed=not self.confirmation_required)
            self.users[user_id]["user_metadata"] = body.get("data") or {}
            if self.confirmation_required:
                return httpx.Response(200, json=self.users[user_id])
            return self._session(user_id)

        if route == "token":
            user = self._user_by_email(body.get("email", ""))
            if user is None or self.passwords[user["id"]] != body.get("password"):
                return self._error(400, "invalid_credentials", "Invalid login credentials")
            if user["id"] not in self.confirmed:
                return self._error(400, "email_not_confirmed", "Email not confirmed")
            return self._session(user["id"])

        if route.startswith("admin/users/"):
            if request.headers.get("authorization") != f"Bearer {SERVER_KEY}":
                return self._error(403, "not_admin", "User not allowed")
            user_id = route.removeprefix("admin/users/")
            if user_id not in self.users:
                return self._error(404, "user_not_found", "User not found")
            if request.method == "DELETE":
                self._delete_auth_user(user_id)
                return httpx.Response(200, json={})
            user = self.users[user_id]
            if "email" in body and body["email"].lower() != user["email"]:
                if self._user_by_email(body["email"]):
                    return self._error(422, "email_exists", "Email address already registered")
                user["email"] = body["email"].lower()
            if "user_metadata" in body:
                user["user_metadata"] = {**user["user_metadata"], **body["user_metadata"]}
            if "password" in body:
                self.passwords[user_id] = body["password"]
            return httpx.Response(200, json=user)

        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        user_id = self.sessions.get(token)
        if user_id is None:
            return self._error(403, "session_not_found", "Session not found")
        if route == "user":
            return httpx.Response(200, json=self.users[user_id])
        if route == "logout":
            del self.sessions[token]
            return httpx.Response(204)
        return httpx.Response(404, json={"msg": "unknown auth route"})

    def _delete_auth_user(self, user_id: str) -> None:
        del self.users[user_id]
        self.passwords.pop(user_id, None)
        self.sessions = {t: u for t, u in self.sessions.items() if u != user_id}
        for name, rows in self.tables.items():  # on delete cascade
            if name != "portable_recipes":
                rows[:] = [r for r in rows if r.get("user_id") != user_id]

    # ----- PostgREST -----

    @staticmethod
    def _filters(request: httpx.Request) -> list[tuple[str, str, str]]:
        found = []
        for column, value in request.url.params.multi_items():
            if column in ("select", "order", "limit", "on_conflict", "columns"):
                continue
            operator, _, operand = value.partition(".")
            found.append((column, operator, unquote(operand)))
        return found

    @staticmethod
    def _matches(row: dict[str, Any], filters: list[tuple[str, str, str]]) -> bool:
        for column, operator, operand in filters:
            value = row.get(column)
            if operator == "eq" and str(value) != operand:
                return False
            if operator == "ilike":
                pattern = operand.replace("\\%", "%").replace("\\_", "_").replace("\\\\", "\\")
                if str(value).lower() != pattern.lower():
                    return False
        return True

    def _conflict(self, code: str, message: str) -> httpx.Response:
        return httpx.Response(409, json={"code": code, "message": message, "details": None, "hint": None})

    def _rest(self, request: httpx.Request, table: str) -> httpx.Response:
        if table not in self.tables:
            return httpx.Response(404, json={"code": "42P01", "message": f"relation {table} does not exist"})
        rows = self.tables[table]
        filters = self._filters(request)

        if request.method == "DELETE":
            rows[:] = [r for r in rows if not self._matches(r, filters)]
            return httpx.Response(204)

        if request.method == "POST":
            prefer = request.headers.get("prefer", "")
            payload = json.loads(request.content)
            for row in payload if isinstance(payload, list) else [payload]:
                error = self._upsert(table, dict(row), ignore_duplicates="ignore-duplicates" in prefer)
                if error is not None:
                    return error
            return httpx.Response(201)

        found = [r for r in rows if self._matches(r, filters)]
        order = request.url.params.get("order")
        if order:
            column, _, direction = order.partition(".")
            found.sort(key=lambda r: str(r.get(column)), reverse=direction.startswith("desc"))
        if "limit" in request.url.params:
            found = found[:int(request.url.params["limit"])]
        select = unquote(request.url.params.get("select", "*"))
        return httpx.Response(200, json=[self._project(table, r, select) for r in found])

    def _upsert(self, table: str, row: dict[str, Any], *, ignore_duplicates: bool) -> httpx.Response | None:
        if "user_id" in row and row["user_id"] not in self.users:
            return self._conflict("23503", f"insert or update on table {table} violates foreign key constraint")
        if "recipe_id" in row and not any(r["id"] == row["recipe_id"] for r in self.tables["portable_recipes"]):
            return self._conflict("23503", f"insert or update on table {table} violates foreign key constraint")
        if table == "user_profiles":
            taken = any(r["username"].lower() == row["username"].lower() and r["user_id"] != row["user_id"]
                        for r in self.tables[table])
            if taken:
                return self._conflict("23505", "duplicate key value violates unique constraint "
                                               "\"user_profiles_username_key\"")
        key = PRIMARY_KEYS[table]
        rows = self.tables[table]
        existing = next((r for r in rows if all(r.get(k) == row.get(k) for k in key)), None)
        if existing is not None:
            if not ignore_duplicates:
                existing.update(row)
            return None
        if table in DEFAULT_TIMESTAMPS:
            row.setdefault(DEFAULT_TIMESTAMPS[table], _now())
        rows.append(row)
        return None

    def _project(self, table: str, row: dict[str, Any], select: str) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for part in (p.strip() for p in select.split(",")):
            if part == "*":
                result.update(row)
            elif part == "portable_recipes(recipe)":  # embedded through the recipe_id foreign key
                recipe = next((r for r in self.tables["portable_recipes"] if r["id"] == row["recipe_id"]), None)
                result["portable_recipes"] = {"recipe": recipe["recipe"]} if recipe else None
            else:
                result[part] = row.get(part)
        return result
