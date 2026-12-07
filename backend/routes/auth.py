
from __future__ import annotations

from typing import Any

from flask import Blueprint, Response, jsonify, request
from services.authService import AuthService, AuthServiceError


class AuthController:
    """Handles authentication-related HTTP requests.

    POST /api/auth/signup  {"username", "email", "password"}  3.1.10 Create an Account
    POST /api/auth/login   {"email", "password"}              3.1.12 Login
    POST /api/auth/logout  (Authorization: Bearer <token>)    3.1.13 Logout
    POST /api/auth/guest                                      temporary guest user

    Login and signup answer {"access_token", "username", "userId"}, which
    frontend/js/index.js stores in Session.
    """

    def __init__(self, auth_service: AuthService) -> None:
        self._auth_service = auth_service

        self.blueprint = Blueprint(
            "auth", __name__, url_prefix="/api/auth"
        )

        self.blueprint.add_url_rule(
            "/signup", view_func=self.signup,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/login", view_func=self.login,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/logout", view_func=self.logout,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/guest", view_func=self.continue_as_guest,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/change-password", view_func=self.change_password,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/reset-password", view_func=self.reset_password,
            methods=["POST"]
        )
        self.blueprint.add_url_rule(
            "/reset-password/confirm", view_func=self.confirm_password_reset,
            methods=["POST"]
        )

        self.blueprint.register_error_handler(AuthServiceError, self._auth_error)
        self.blueprint.after_request(self._no_store)

    # 3.1.10 Create an Account (follows the Register User activity diagram)
    def signup(self) -> tuple[Response, int]:
        data = self._json_body()
        email = data.get("email")
        password = data.get("password")
        user = self._auth_service.create_account(email, data.get("username"), password)
        try:
            token = self._auth_service.login(email, password)
        except AuthServiceError as error:
            if error.status != 403:
                raise
            token = None  # The Supabase project requires a confirmed email first.
        if token is None:
            return jsonify({
                "confirmationRequired": True, "username": user.username,
                "message": "Account created. Check your email to confirm it, then log in."
            }), 201
        return jsonify({"access_token": token, "username": user.username, "userId": user.user_id}), 201

    # 3.1.12 Login (follows the Log in sequence diagram)
    def login(self) -> Response | tuple[Response, int]:
        data = self._json_body()
        token = self._auth_service.login(data.get("email"), data.get("password"))
        if token is None:
            return jsonify({"error": "Invalid email or password."}), 401
        user = self._auth_service.get_session_user(token)
        if user is None:
            return jsonify({"error": "Invalid email or password."}), 401
        return jsonify({"access_token": token, "username": user.username, "userId": user.user_id})

    # 3.1.13 Logout (follows the Log Out sequence diagram)
    def logout(self) -> Response | tuple[Response, int]:
        token = self._bearer_token()
        user = self._auth_service.get_session_user(token)
        if user is None:
            return jsonify({"error": "You are not logged in."}), 401
        if not self._auth_service.logout(user):
            return jsonify({"error": "Could not log out. Try again."}), 500
        return jsonify({"ok": True, "message": "Logged out."})

    def continue_as_guest(self) -> Response:
        """A temporary guest User. Nothing about it is saved."""
        guest = self._auth_service.create_guest()
        return jsonify({"guest": True, "userId": guest.user_id, "username": guest.username})

    # 3.1.15 Change Password
    def change_password(self) -> Response | tuple[Response, int]:
        user = self._auth_service.get_session_user(self._bearer_token())
        if user is None:
            return jsonify({"error": "You are not logged in."}), 401

        data = self._json_body()
        if not self._auth_service.change_password(user, data.get("oldPassword"), data.get("newPassword")):
            return jsonify({"error": "Your current password is incorrect."}), 400

        self._auth_service.logout(user)
        return jsonify({"ok": True, "message": "Password changed. Log in with your new password."})

    def reset_password(self) -> Response:
        data = self._json_body()
        self._auth_service.reset_password(data.get("email"))
        return jsonify({"message": "If an account matches that email, you will receive a password reset link."})

    def confirm_password_reset(self) -> Response:
        data = self._json_body()
        self._auth_service.confirm_password_reset(data.get("tokenHash"), data.get("newPassword"))
        return jsonify({"message": "Password reset. You can now log in with your new password."})

    # ----- Helpers -----

    @staticmethod
    def _bearer_token() -> str:
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        return token.strip() if scheme.lower() == "bearer" else ""

    @staticmethod
    def _json_body() -> dict[str, Any]:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise AuthServiceError("Send a JSON object with your details.", 400)
        return data

    @staticmethod
    def _auth_error(error: AuthServiceError) -> tuple[Response, int]:
        return jsonify({"error": str(error)}), error.status

    @staticmethod
    def _no_store(response: Response) -> Response:
        """Responses can carry login tokens, so browsers must not cache them."""
        response.headers["Cache-Control"] = "no-store"
        return response

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "Authentication integration is pending."
        })
        response.status_code = 501
        return response
