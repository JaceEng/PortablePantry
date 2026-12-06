"""Basis path tests for two functional requirements.
Jaythan Grant

Requirement 1: Create an Account
Requirement 2: Edit Ingredients
"""
from types import SimpleNamespace
from typing import Dict, Iterator, List, Optional

import pytest
from flask.testing import FlaskClient

from app import Application
from config import Config
from factories import supabase_persistence_factory
from models.ingredient import Ingredient
from models.pantry import Pantry
from models.user import User
from models.user_profile import UserProfile
from services.authService import AuthService, AuthServiceError
from services.ingredient_service import IngredientService
from tests.fake_supabase import SERVER_KEY, FakeSupabase

PASSWORD = "correct-horse-1"


def member(user_id: str = "u1", username: str = "Alice", email: str = "alice@example.test") -> User:
    return User(user_id, username, email, UserProfile(username, Pantry([], [], [], [], [], [])))


def ingredient(iid: str, name: str) -> Ingredient:
    return Ingredient(iid, name, "", 1.0, "")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[FlaskClient]:
    """The real app, with Supabase replaced by the in-memory FakeSupabase."""
    fake = FakeSupabase()
    monkeypatch.setattr(supabase_persistence_factory, "create_client", fake.connect)
    monkeypatch.setattr(Config, "SUPABASE_URL", "https://pantry-test.invalid")
    monkeypatch.setattr(Config, "SUPABASE_KEY", SERVER_KEY)
    yield Application().create_app().test_client()
    fake.close()


# Requirement 1: Create an Account.  AuthService.create_account(): V(G) = 5
# Decisions: username taken, email taken, sign-up returned no user,
# sign-up returned a user with no identities (email already registered).

class FakeUserRepository:
    def __init__(self, taken_username: Optional[str] = None, taken_email: Optional[str] = None) -> None:
        self.taken_username, self.taken_email = taken_username, taken_email
        self.saved: List[User] = []

    def find_by_username(self, username: str) -> Optional[User]:
        return member() if username == self.taken_username else None

    def find_by_email(self, email: str) -> Optional[User]:
        return member() if email == self.taken_email else None

    def save(self, user: User) -> None:
        self.saved.append(user)


class TestCreateAccountBasisPaths:
    def service(self, repository: FakeUserRepository, sign_up_user: Optional[SimpleNamespace],
                monkeypatch: pytest.MonkeyPatch) -> AuthService:
        service = AuthService(None, repository)
        response = SimpleNamespace(user=sign_up_user, session=None)
        monkeypatch.setattr(service, "_with_auth_client", lambda operation, message: response)
        return service

    def new_auth_user(self) -> SimpleNamespace:
        return SimpleNamespace(id="new-id", identities=[{"provider": "email"}])

    def test_path_1_username_taken(self, monkeypatch: pytest.MonkeyPatch) -> None:
        repository = FakeUserRepository(taken_username="Alice")
        with pytest.raises(AuthServiceError) as error:
            self.service(repository, self.new_auth_user(), monkeypatch).create_account(
                "alice@example.test", "Alice", PASSWORD)
        assert error.value.status == 409 and repository.saved == []

    def test_path_2_email_taken(self, monkeypatch: pytest.MonkeyPatch) -> None:
        repository = FakeUserRepository(taken_email="alice@example.test")
        with pytest.raises(AuthServiceError) as error:
            self.service(repository, self.new_auth_user(), monkeypatch).create_account(
                "alice@example.test", "Alice", PASSWORD)
        assert error.value.status == 409 and repository.saved == []

    def test_path_3_sign_up_returns_no_user(self, monkeypatch: pytest.MonkeyPatch) -> None:
        repository = FakeUserRepository()
        with pytest.raises(AuthServiceError) as error:
            self.service(repository, None, monkeypatch).create_account("alice@example.test", "Alice", PASSWORD)
        assert error.value.status == 400 and repository.saved == []

    def test_path_4_email_already_registered_hidden_by_supabase(self, monkeypatch: pytest.MonkeyPatch) -> None:
        repository = FakeUserRepository()
        hidden = SimpleNamespace(id="other-id", identities=[])
        with pytest.raises(AuthServiceError) as error:
            self.service(repository, hidden, monkeypatch).create_account("alice@example.test", "Alice", PASSWORD)
        assert error.value.status == 409 and repository.saved == []

    def test_path_5_account_created_and_profile_saved(self, monkeypatch: pytest.MonkeyPatch) -> None:
        repository = FakeUserRepository()
        user = self.service(repository, self.new_auth_user(), monkeypatch).create_account(
            " Alice@Example.TEST ", "  Alice   Smith ", PASSWORD)
        assert (user.user_id, user.username, user.email) == ("new-id", "Alice Smith", "alice@example.test")
        assert user.profile.display_name == "Alice Smith"
        assert repository.saved == [user]

    @pytest.mark.parametrize("length, expected", [(7, False), (8, True), (72, True), (73, False)])
    def test_boundaries_password_length(self, length: int, expected: bool, monkeypatch: pytest.MonkeyPatch) -> None:
        service = self.service(FakeUserRepository(), self.new_auth_user(), monkeypatch)
        try:
            service.create_account("alice@example.test", "Alice", "p" * length)
            created = True
        except AuthServiceError:
            created = False
        assert created is expected

    @pytest.mark.parametrize("email, username", [
        ("not-an-email", "Alice"), ("alice@example", "Alice"), ("", "Alice"),
        ("alice@example.test", ""), ("alice@example.test", "-Alice"), ("alice@example.test", "a" * 61),
    ])
    def test_invalid_details_are_refused(self, email: str, username: str, monkeypatch: pytest.MonkeyPatch) -> None:
        repository = FakeUserRepository()
        with pytest.raises(AuthServiceError) as error:
            self.service(repository, self.new_auth_user(), monkeypatch).create_account(email, username, PASSWORD)
        assert error.value.status == 400 and repository.saved == []

    def test_requirement_end_to_end_create_account(self, client: FlaskClient) -> None:
        details = {"username": "Alice", "email": "alice@example.test", "password": PASSWORD}
        created = client.post("/api/auth/signup", json=details)
        assert created.status_code == 201
        headers = {"Authorization": "Bearer " + created.json["access_token"]}
        assert client.get("/api/account/profile", headers=headers).json["username"] == "Alice"
        assert client.post("/api/auth/signup", json=details).status_code == 409


# Requirement 2: Edit Ingredients.  IngredientService.edit_ingredient(): V(G) = 8
# any() and both list comprehensions are expanded into loops, with each loop and
# each condition as a decision. Paths 7 and 8 are infeasible (see the doc), so
# the 6 feasible paths below are tested; together they cover every edge.

class FakePantryRepository:
    def __init__(self, pantry: Pantry) -> None:
        self.pantries: Dict[str, Pantry] = {"u1": pantry}
        self.saves = 0

    def find_by_user_id(self, user_id: str) -> Pantry:
        return self.pantries[user_id]

    def save(self, user_id: str, pantry: Pantry) -> None:
        self.pantries[user_id] = pantry
        self.saves += 1


class TestEditIngredientBasisPaths:
    def edit(self, saved: List[Ingredient], favorites: List[Ingredient], edited: Ingredient) -> Pantry:
        self.repository = FakePantryRepository(Pantry(saved, favorites, [], [], [], []))
        self.result = IngredientService(self.repository).edit_ingredient(member(), edited)
        return self.repository.pantries["u1"]

    def names(self, items: List[Ingredient]) -> List[str]:
        return [item.name for item in items]

    def test_path_1_empty_pantry(self) -> None:
        pantry = self.edit([], [], ingredient("i1", "rice"))
        assert self.result is False and self.repository.saves == 0
        assert pantry.saved_ingredients == []

    def test_path_2_ingredient_not_in_pantry(self) -> None:
        pantry = self.edit([ingredient("i1", "rice")], [], ingredient("missing", "beans"))
        assert self.result is False and self.repository.saves == 0
        assert self.names(pantry.saved_ingredients) == ["rice"]

    def test_path_3_only_ingredient_no_favorites(self) -> None:
        pantry = self.edit([ingredient("i1", "rice")], [], ingredient("i1", "brown rice"))
        assert self.result is True and self.repository.saves == 1
        assert self.names(pantry.saved_ingredients) == ["brown rice"]
        assert pantry.favorite_ingredients == []

    def test_path_4_other_ingredient_unchanged(self) -> None:
        pantry = self.edit([ingredient("i1", "chicken"), ingredient("i2", "rice")], [],
                           ingredient("i2", "brown rice"))
        assert self.result is True
        assert self.names(pantry.saved_ingredients) == ["chicken", "brown rice"]

    def test_path_5_favorite_is_not_the_edited_one(self) -> None:
        chicken = ingredient("i1", "chicken")
        pantry = self.edit([chicken, ingredient("i2", "rice")], [chicken], ingredient("i2", "brown rice"))
        assert self.result is True
        assert self.names(pantry.saved_ingredients) == ["chicken", "brown rice"]
        assert self.names(pantry.favorite_ingredients) == ["chicken"]

    def test_path_6_edited_ingredient_is_a_favorite(self) -> None:
        rice = ingredient("i2", "rice")
        pantry = self.edit([ingredient("i1", "chicken"), rice], [rice], ingredient("i2", "brown rice"))
        assert self.result is True
        assert self.names(pantry.saved_ingredients) == ["chicken", "brown rice"]
        assert self.names(pantry.favorite_ingredients) == ["brown rice"]

    def test_requirement_end_to_end_edit_ingredient(self, client: FlaskClient) -> None:
        created = client.post("/api/auth/signup", json={"username": "Alice", "email": "alice@example.test",
                                                        "password": PASSWORD})
        headers = {"Authorization": "Bearer " + created.json["access_token"]}
        for name in ["chicken", "rice"]:
            items = client.post("/api/pantry/ingredients", headers=headers, json={"name": name}).json["ingredients"]
        rice = next(item for item in items if item["name"] == "rice")
        path = f"/api/pantry/ingredients/{rice['id']}"
        client.post(path + "/favorite", headers=headers)

        assert client.put(path, headers=headers, json={"name": "  "}).status_code == 400
        assert client.put(path, headers=headers, json={"name": "CHICKEN"}).status_code == 409
        assert client.put("/api/pantry/ingredients/missing", headers=headers,
                          json={"name": "beans"}).status_code == 404
        edited = client.put(path, headers=headers, json={"name": "brown  rice"})
        assert edited.status_code == 200
        first = edited.json["ingredients"][0]
        assert (first["name"], first["favorite"]) == ("brown rice", True)
        reloaded = client.get("/api/pantry/ingredients", headers=headers).json["ingredients"]
        assert [item["name"] for item in reloaded] == ["brown rice", "chicken"]
