
from __future__ import annotations

from flask import Blueprint, Response, jsonify, request
from models.allergy import Allergy
from models.dietary_restriction import DietaryRestriction
from services.authService import AuthService, AuthServiceError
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

    # 3.1.14 Edit Account: PUT /api/account/edit {"username", "email"}
    def edit_account(self) -> Response | tuple[Response, int]:
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Expected a JSON object."), 400
        try:
            updated = self._account_service.edit_account(
                user, data.get("username", user.username), data.get("email", user.email)
            )
        except AuthServiceError as error:
            return jsonify(error=str(error)), error.status
        return jsonify({"username": updated.username, "email": updated.email,
                        "displayName": updated.profile.display_name, "message": "Account updated."})

    # 3.1.11 Reset Account: POST /api/account/reset
    def reset_account(self) -> Response | tuple[Response, int]:
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        self._account_service.reset_account(user)
        return jsonify({"reset": True, "message": "Your account was reset. All saved data was cleared."})

    # 3.1.3 Delete Account: DELETE /api/account/delete
    def delete_account(self) -> Response | tuple[Response, int]:
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        if not self._account_service.delete_account(user):
            return jsonify(error="Could not delete the account. Try again."), 500
        return jsonify({"deleted": True, "message": "Your account was deleted."})

    def _user(self):
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            return None
        return self._auth_service.get_session_user(token.strip())

    def _profile_response(self, user):
        try:
            profile = self._profile_service.get_profile(user)
        except LookupError:
            return jsonify(error="Profile not found."), 404
        return jsonify({
            "username": user.username,
            "email": user.email,
            "displayName": profile.display_name,
            "allergies": [item.name for item in profile.pantry.allergies],
            "dietaryRestrictions": [item.name for item in profile.pantry.dietary_restrictions],
        })

    def get_profile(self):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        return self._profile_response(user)

    def update_profile(self):
        user = self._user()
        if user is None:
            return jsonify(error="Login required."), 401
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Expected a JSON object."), 400
        if "displayName" in data and (not isinstance(data["displayName"], str) or not data["displayName"].strip()):
            return jsonify(error="Display name is required."), 400
        if "displayName" in data and len(data["displayName"].strip()) > 60:
            return jsonify(error="Display name can be at most 60 characters."), 400
        for key in ("allergies", "dietaryRestrictions"):
            if key in data and (not isinstance(data[key], list) or any(not isinstance(v, str) or not v.strip() for v in data[key])):
                return jsonify(error=f"{key} must be an array of non-empty strings."), 400
        if "displayName" in data and not self._profile_service.update_display_name(user, data["displayName"]):
            return jsonify(error="Profile not found."), 404
        if "allergies" in data:
            names = list(dict.fromkeys(v.strip() for v in data["allergies"]))
            self._profile_service.update_allergies(user, [Allergy("", name) for name in names])
        if "dietaryRestrictions" in data:
            names = list(dict.fromkeys(v.strip() for v in data["dietaryRestrictions"]))
            self._profile_service.update_dietary_restrictions(user, [DietaryRestriction("", name) for name in names])
        return self._profile_response(user)

    def _not_implemented(self) -> Response:
        response = jsonify({
            "error": "Account integration is pending."
        })
        response.status_code = 501
        return response
