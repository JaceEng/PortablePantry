
from __future__ import annotations

from flask import Blueprint, Response, jsonify
from services.authService import AuthService
from services.account_service import AccountService
from services.profile_service import ProfileService


class AccountController:
    """Handles account and profile HTTP requests."""

    def __init__(
        self,
        auth_service: AuthService,
        account_service: AccountService,
        profile_service: ProfileService
    ) -> None:
        self._auth_service = auth_service
        self._account_service = account_service
        self._profile_service = profile_service

        self.blueprint = Blueprint(
            "account", __name__, url_prefix="/api/account"
        )

        self.blueprint.add_url_rule(
            "/edit", view_func=self.edit_account,
            methods=["PUT"]
        )

        self.blueprint.add_url_rule(
            "/reset", view_func=self.reset_account,
            methods=["POST"]
        )

        self.blueprint.add_url_rule(
            "/delete", view_func=self.delete_account,
            methods=["DELETE"]
        )

        self.blueprint.add_url_rule(
            "/profile", view_func=self.get_profile,
            methods=["GET"]
        )

        self.blueprint.add_url_rule(
            "/profile", view_func=self.update_profile,
            methods=["PUT"]
        )

    def edit_account(self) -> Response:
        return self._not_implemented()

    def reset_account(self) -> Response:
        return self._not_implemented()

    def delete_account(self) -> Response:
        return self._not_implemented()

    def get_profile(self) -> Response:
        return self._not_implemented()

    def update_profile(self) -> Response:
        return self._not_implemented()

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "Account integration is pending."
        })
        response.status_code = 501
        return response
