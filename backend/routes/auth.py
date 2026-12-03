from typing import Annotated

from flask import Blueprint, Response, jsonify, request
from pydantic import BaseModel, StringConstraints, ValidationError

from services.authService import AuthService, AuthServiceError


Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]


class LoginRequest(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=256)]


class SignupRequest(LoginRequest):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    password: Annotated[str, StringConstraints(min_length=8, max_length=256)]


def bearer_token() -> str:
    authorization = request.authorization
    if authorization is None or authorization.type != "bearer" or not authorization.token:
        raise AuthServiceError("Sign in to continue.", 401)
    return authorization.token


class AuthController:
    def __init__(self, auth: AuthService) -> None:
        self._auth = auth
        self.blueprint = Blueprint("auth", __name__)
        self.blueprint.post("/signup")(self.create_account)
        self.blueprint.post("/login")(self.login)
        self.blueprint.post("/logout")(self.logout)
        self.blueprint.get("/me")(self.me)
        self.blueprint.register_error_handler(ValidationError, self.invalid_credentials)
        self.blueprint.register_error_handler(AuthServiceError, self.auth_error)
        self.blueprint.after_request(self.no_store)

    def create_account(self) -> tuple[Response, int]:
        body = SignupRequest.model_validate(request.get_json(silent=True))
        return jsonify(self._auth.create_account(body.email, body.username, body.password)), 201

    def login(self) -> Response:
        body = LoginRequest.model_validate(request.get_json(silent=True))
        return jsonify(self._auth.login(body.email, body.password))

    def logout(self) -> Response:
        self._auth.logout(bearer_token())
        return jsonify({"ok": True})

    def me(self) -> Response:
        user = self._auth.current_user(bearer_token())
        return jsonify({"userId": user.user_id, "username": user.username, "email": user.email})

    @staticmethod
    def invalid_credentials(error: ValidationError) -> tuple[Response, int]:
        fields = {
            "email": "Enter a valid email address.",
            "username": "Enter a username of up to 60 characters.",
            "password": "Enter a valid password. New passwords must be at least 8 characters.",
        }
        location = error.errors(include_input=False)[0]["loc"]
        message = fields.get(location[0] if location else None, "Send a JSON object with your credentials.")
        return jsonify({"error": message}), 400

    @staticmethod
    def auth_error(error: AuthServiceError) -> tuple[Response, int]:
        return jsonify({"error": str(error)}), error.status

    @staticmethod
    def no_store(response: Response) -> Response:
        response.headers["Cache-Control"] = "no-store"
        return response
