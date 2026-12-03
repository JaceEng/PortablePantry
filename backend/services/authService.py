from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

import httpx
from pydantic import ValidationError
from supabase import Client
from supabase_auth import SyncGoTrueClient
from supabase_auth.errors import AuthApiError, AuthError
from supabase_auth.types import AuthResponse, User as SupabaseUser


Result = TypeVar("Result")


class AuthServiceError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class AuthIdentity:
    user_id: str
    username: str
    email: str


class AuthService:
    def __init__(self, create_client: Callable[[], Client] | None) -> None:
        self._create_client = create_client

    def create_account(self, email: str, username: str, password: str) -> dict[str, str | bool]:
        response = self._call(
            lambda auth: auth.sign_up({
                "email": email,
                "password": password,
                "options": {"data": {"username": username}},
            }),
            "Could not create the account. Check your email and password.",
            400,
        )
        if response.session is None:
            return {"confirmationRequired": True}
        return self._session(response)

    def login(self, email: str, password: str) -> dict[str, str]:
        response = self._call(
            lambda auth: auth.sign_in_with_password({"email": email, "password": password}),
            "Could not sign in. Check your email and password and confirm your email if needed.",
            401,
        )
        return self._session(response)

    def current_user(self, access_token: str) -> AuthIdentity:
        response = self._call(lambda auth: auth.get_user(access_token), "Sign in to continue.", 401)
        if response is None or response.user is None:
            raise AuthServiceError("Sign in to continue.", 401)
        return self._identity(response.user)

    def logout(self, access_token: str) -> None:
        self._call(lambda auth: auth.admin.sign_out(access_token, scope="local"), "Sign in to continue.", 401)

    def _call(
        self, operation: Callable[[SyncGoTrueClient], Result], message: str, status: int,
    ) -> Result:
        if self._create_client is None:
            raise AuthServiceError("Accounts are unavailable until Supabase is configured.", 503)

        auth = self._create_client().auth
        try:
            return operation(auth)
        except AuthApiError as error:
            if error.status == 429:
                raise AuthServiceError("Too many requests. Try again in a few minutes.", 429) from error
            if error.status < 500:
                raise AuthServiceError(message, status) from error
            raise AuthServiceError("Supabase Auth is temporarily unavailable.", 503) from error
        except (AuthError, httpx.HTTPError, ValidationError) as error:
            raise AuthServiceError("Supabase Auth is temporarily unavailable.", 503) from error
        finally:
            auth.close()

    @classmethod
    def _session(cls, response: AuthResponse) -> dict[str, str]:
        if response.session is None or response.user is None:
            raise AuthServiceError("Sign in to continue.", 401)
        user = cls._identity(response.user)
        return {"access_token": response.session.access_token, "username": user.username, "userId": user.user_id}

    @staticmethod
    def _identity(user: SupabaseUser) -> AuthIdentity:
        email = user.email or ""
        username = user.user_metadata.get("username")
        if not isinstance(username, str) or not username.strip():
            username = email.partition("@")[0] or "chef"
        return AuthIdentity(str(user.id), username, email)
