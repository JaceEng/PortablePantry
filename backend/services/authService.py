from __future__ import annotations

import re
import threading
from collections.abc import Callable
from contextlib import suppress
from typing import TypeVar
from uuid import uuid4

import httpx
from supabase_auth import SyncGoTrueClient
from supabase_auth.errors import AuthApiError, AuthError
from supabase_auth.types import AuthResponse

from config import Config
from models.user import User
from models.user_profile import UserProfile
from models.pantry import Pantry
from repositories.database_manager import DatabaseManager
from repositories.user_repository import UserRepository

Result = TypeVar("Result")

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,59}$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 72  # Supabase Auth (bcrypt) ignores characters after 72
INVALID_RESET_LINK = "This password reset link is invalid or expired. Request a new link."


class AuthServiceError(Exception):
    """An account request that cannot be completed, with the HTTP status the
    controller should answer with (400 bad input, 403 email not confirmed,
    409 not available, 429 too many tries, 503 Supabase unreachable)."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


# Account rules shared by AuthService (sign-up) and AccountService (Edit Account).
# They are module functions, not methods, so the class design stays as listed.

def clean_email(email: object) -> str:
    if not isinstance(email, str) or not _EMAIL_PATTERN.match(email.strip()) or len(email.strip()) > 254:
        raise AuthServiceError("Enter a valid email address.", 400)
    return email.strip().lower()


def clean_username(username: object) -> str:
    cleaned = " ".join(username.split()) if isinstance(username, str) else ""
    if not _USERNAME_PATTERN.match(cleaned):
        raise AuthServiceError(
            "Usernames are 1 to 60 characters: letters, numbers, spaces, dots, dashes, "
            "and underscores, starting with a letter or number.", 400)
    return cleaned


def check_password(password: object) -> None:
    if not isinstance(password, str) or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise AuthServiceError(
            f"Use a password of {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters.", 400)


class AuthService:
    """Manages authentication and user sessions.

    Passwords and sessions belong to Supabase Auth. Sign-up and log-in run on a
    short-lived Auth client made from the shared client's settings, because
    signing in on the shared client would replace its server key with the
    user's token for every repository. The shared client itself is only used
    for admin calls, which never change its credentials.
    """

    def __init__(
        self,
        database_manager: DatabaseManager,
        user_repository: UserRepository
    ) -> None:
        self._database_manager = database_manager
        self._user_repository = user_repository
        # The token get_session_user last verified on this request's thread,
        # so logout(user) can end exactly that session.
        self._verified = threading.local()

    # 3.1.10 Create an Account (follows the Register User activity diagram)
    def create_account(
        self, email: str, username: str, password: str
    ) -> User:
        """Creates the Supabase Auth account and saves its user_profiles row.

        Raises AuthServiceError when the details are invalid (400) or the
        username or email is not available (409). If the Supabase project
        requires email confirmation, the user must confirm before logging in.
        """
        email = clean_email(email)
        username = clean_username(username)
        check_password(password)
        if self._user_repository.find_by_username(username) is not None:
            raise AuthServiceError("That username is not available.", 409)
        if self._user_repository.find_by_email(email) is not None:
            raise AuthServiceError("An account with that email already exists.", 409)

        response: AuthResponse = self._with_auth_client(
            lambda auth: auth.sign_up({
                "email": email,
                "password": password,
                "options": {"data": {"username": username}},
            }),
            "Could not create the account. Check your email and password.",
        )
        if response.user is None:
            raise AuthServiceError("Could not create the account.", 400)
        # When email confirmation is on and the email is already registered,
        # Supabase hides that fact by returning a user with no identities.
        if response.user.identities == []:
            raise AuthServiceError("An account with that email already exists.", 409)

        user = User(
            user_id=str(response.user.id),
            username=username,
            email=email,
            profile=UserProfile(display_name=username, pantry=self._empty_pantry())
        )
        self._user_repository.save(user)
        return user

    # 3.1.12 Login (follows the Log in sequence diagram)
    def login(self, email: str, password: str) -> str | None:
        """Returns a session token, or None when the email or password is wrong.

        As in the sequence diagram, the user is found by email first (None
        means "Invalid email or password"), then a session is created for them.
        Raises AuthServiceError(403) if the email is not confirmed yet.
        """
        if not isinstance(email, str) or not isinstance(password, str) or not email.strip() or not password:
            return None
        user = self._user_repository.find_by_email(email)
        if user is None:
            return None
        return self._create_session(user, password)

    # 3.1.13 Logout (follows the Log Out sequence diagram)
    def logout(self, user: User) -> bool:
        """Ends the user's current session in Supabase Auth, so its token stops
        working. The session is the one get_session_user verified for this
        request. True when the session is gone (including one already ended)."""
        token = getattr(self._verified, "token", None)
        if user is None or token is None or getattr(self._verified, "user_id", None) != user.user_id:
            return False
        try:
            self._database_manager.get_client().auth.admin.sign_out(token, scope="local")
        except AuthApiError as error:
            # 401/403/404: the session already ended, which is what logout wants.
            return error.status in (401, 403, 404)
        except (AuthError, httpx.HTTPError):
            return False
        finally:
            self._verified.token = self._verified.user_id = None
        return True

    # ----- Helpers -----

    def _create_session(self, user: User, password: str) -> str | None:
        """Signs the user in with Supabase Auth and returns the access token."""
        try:
            response: AuthResponse = self._with_auth_client(
                lambda auth: auth.sign_in_with_password({"email": user.email, "password": password}),
                "Invalid email or password.",
            )
        except AuthServiceError as error:
            if error.status == 400:
                return None
            raise
        if response.session is None:
            return None
        return response.session.access_token

    def _with_auth_client(self, operation: Callable[[SyncGoTrueClient], Result], message: str) -> Result:
        """Runs one sign-up or sign-in on its own short-lived Auth client and
        turns Supabase errors into AuthServiceError."""
        client = self._database_manager.get_client()
        shared_http = client.options.httpx_client
        auth = SyncGoTrueClient(
            url=str(client.auth_url),
            headers={"apikey": client.supabase_key, "Authorization": f"Bearer {client.supabase_key}"},
            auto_refresh_token=False,
            persist_session=False,
            http_client=shared_http,
        )
        try:
            return operation(auth)
        except AuthError as error:
            code = getattr(error, "code", None)
            status = getattr(error, "status", 500)
            if code == "weak_password":
                raise AuthServiceError("Choose a stronger password.", 400) from error
            if code in ("user_already_exists", "email_exists"):
                raise AuthServiceError("An account with that email already exists.", 409) from error
            if code == "email_not_confirmed":
                raise AuthServiceError("Confirm your email address first, using the link Supabase sent you.",
                                       403) from error
            if status == 429:
                raise AuthServiceError("Too many attempts. Try again in a few minutes.", 429) from error
            if isinstance(error, AuthApiError) and status < 500:
                raise AuthServiceError(message, 400) from error
            raise AuthServiceError("Supabase Auth is temporarily unavailable.", 503) from error
        except httpx.HTTPError as error:
            raise AuthServiceError("Supabase Auth is temporarily unavailable.", 503) from error
        finally:
            if shared_http is None:  # only close the connection pool this client made
                auth.close()

    @staticmethod
    def _empty_pantry() -> Pantry:
        return Pantry([], [], [], [], [], [])

    def create_guest(self) -> User:
        pantry = Pantry(
            saved_ingredients=[],
            favorite_ingredients=[],
            allergies=[],
            dietary_restrictions=[],
            saved_recipes=[],
            completed_recipes=[]
        )

        profile = UserProfile(
            display_name="Guest",
            pantry=pantry
        )

        return User(
            user_id=str(uuid4()),
            username="Guest",
            email="",
            profile=profile
        )

    def get_session_user(
        self, session_token: str
    ) -> User | None:
        """The user that owns this Supabase access token, or None when the
        token is missing, expired, or not valid.

        Supabase Auth checks the token on its server, so a user id sent by
        the browser is never trusted.
        """
        if not session_token:
            return None
        try:
            response = self._database_manager.get_client().auth.get_user(
                session_token
            )
        except AuthError:
            return None
        if response is None or response.user is None:
            return None

        auth_user = response.user
        self._verified.token, self._verified.user_id = session_token, auth_user.id
        email = auth_user.email or ""
        metadata = auth_user.user_metadata or {}
        username = str(metadata.get("username") or email.split("@")[0])
        # UserRepository.find_by_id is still pending, so the User is built
        # from the verified Supabase Auth user. The user-recipe features only
        # need its id. When UserRepository is done, it can load the profile.
        pantry = Pantry(
            saved_ingredients=[],
            favorite_ingredients=[],
            allergies=[],
            dietary_restrictions=[],
            saved_recipes=[],
            completed_recipes=[]
        )
        return User(
            user_id=auth_user.id,
            username=username,
            email=email,
            profile=UserProfile(display_name=username, pantry=pantry)
        )

    def change_password(
        self,
        user: User,
        old_password: str,
        new_password: str
    ) -> bool:
        if not isinstance(old_password, str) or not old_password:
            raise AuthServiceError("Enter your current password.", 400)
        check_password(new_password)
        if new_password == old_password:
            raise AuthServiceError("Choose a password different from your current password.", 400)

        return self._with_auth_client(
            lambda auth: self._update_password(auth, user, old_password, new_password),
            "Could not change your password. Check your current password and try again.",
        )

    @staticmethod
    def _update_password(auth: SyncGoTrueClient, user: User, old_password: str, new_password: str) -> bool:
        try:
            response = auth.sign_in_with_password({"email": user.email, "password": old_password})
        except AuthApiError as error:
            if error.code == "invalid_credentials":
                return False
            raise

        try:
            if response.session is None or response.user is None or response.user.id != user.user_id:
                return False
            auth.update_user({"password": new_password, "current_password": old_password})
            return True
        finally:
            # The short-lived session is used only to authorize this update.
            with suppress(AuthError, httpx.HTTPError):
                auth.sign_out({"scope": "local"})

    def reset_password(self, email: str) -> bool:
        email = clean_email(email)
        self._with_auth_client(
            lambda auth: self._send_password_reset_link(auth, email),
            "Could not request a password reset. Check the email address and try again.",
        )
        return True

    @staticmethod
    def _send_password_reset_link(auth: SyncGoTrueClient, email: str) -> None:
        try:
            auth.reset_password_for_email(email, {"redirect_to": Config.PASSWORD_RESET_REDIRECT_URL})
        except AuthApiError as error:
            # Keep the response the same for existing and unknown email addresses.
            if error.code not in ("user_not_found", "over_email_send_rate_limit"):
                raise

    def confirm_password_reset(self, token_hash: str, new_password: str) -> None:
        if not isinstance(token_hash, str) or not token_hash.strip():
            raise AuthServiceError(INVALID_RESET_LINK, 400)
        check_password(new_password)
        self._with_auth_client(
            lambda auth: self._reset_with_recovery_link(auth, token_hash, new_password),
            "Could not reset your password. Request a new link and try again.",
        )

    @staticmethod
    def _reset_with_recovery_link(auth: SyncGoTrueClient, token_hash: str, new_password: str) -> None:
        try:
            response = auth.verify_otp({"token_hash": token_hash, "type": "recovery"})
        except AuthApiError as error:
            if error.code in ("otp_expired", "invalid_credentials", "validation_failed"):
                raise AuthServiceError(INVALID_RESET_LINK, 400) from error
            raise
        if response.session is None:
            raise AuthServiceError(INVALID_RESET_LINK, 400)
        try:
            auth.update_user({"password": new_password})
        finally:
            with suppress(AuthError, httpx.HTTPError):
                auth.sign_out({"scope": "local"})
