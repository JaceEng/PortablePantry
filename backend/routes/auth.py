
from __future__ import annotations

from flask import Blueprint, Response, jsonify
from services.authService import AuthService


class AuthController:
    """Handles authentication-related HTTP requests."""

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

    def signup(self) -> Response:
        return self._not_implemented()

    def login(self) -> Response:
        return self._not_implemented()

    def logout(self) -> Response:
        return self._not_implemented()

    def continue_as_guest(self) -> Response:
        return self._not_implemented()

    def change_password(self) -> Response:
        return self._not_implemented()

    def reset_password(self) -> Response:
        return self._not_implemented()

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "Authentication integration is pending."
        })
        response.status_code = 501
        return response
