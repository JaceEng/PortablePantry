# Basis Path Testing - Kimlay Neng
# Use cases: Rate Recipe and Mark Recipe as Completed 
#
# Cyclomatic complexity V(G) = decisions + 1
# UserRecipeService.rate_recipe: 4 + 1 = 5  (S1-S5)
# UserRecipeController.rate_recipe: 5 + 1 = 6  (C1-C6)
# UserRecipeService.mark_completed: 1 + 1 = 2  (S1-S2)
# UserRecipeController.mark_completed: 3 + 1 = 4  (C1-C4)
 
import pytest
from flask.testing import FlaskClient
 
from services.user_recipe_service import UserRecipeService
from tests.test_user_recipes import (  # client and factory are fixtures
    ALICE_ID, ALICE_TOKEN, RECIPE_ID, FakePersistenceFactory, client, factory, login, make_recipe, make_user,
)
 
RATING_URL = f"/api/user-recipes/{RECIPE_ID}/rating"
COMPLETE_URL = f"/api/user-recipes/{RECIPE_ID}/complete"
SAVE_URL = f"/api/user-recipes/{RECIPE_ID}/save"
 
 
@pytest.fixture
def service(factory: FakePersistenceFactory) -> UserRecipeService:
    return UserRecipeService(factory.user_recipes)
 
 
# Rate Recipe - service
 
def test_rate_service_path_s1_stars_not_an_integer(service: UserRecipeService) -> None:
    with pytest.raises(ValueError):
        service.rate_recipe(make_user(ALICE_ID), make_recipe(), 4.5)
 
 
def test_rate_service_path_s2_stars_below_one(service: UserRecipeService) -> None:
    with pytest.raises(ValueError):
        service.rate_recipe(make_user(ALICE_ID), make_recipe(), 0)
 
 
def test_rate_service_path_s3_stars_above_five(service: UserRecipeService) -> None:
    with pytest.raises(ValueError):
        service.rate_recipe(make_user(ALICE_ID), make_recipe(), 6)
 
 
def test_rate_service_path_s4_recipe_not_saved(service: UserRecipeService,
                                               factory: FakePersistenceFactory) -> None:
    assert service.rate_recipe(make_user(ALICE_ID), make_recipe(), 5) is False
    assert factory.user_recipes.ratings == {}
 
 
def test_rate_service_path_s5_rating_saved(service: UserRecipeService,
                                           factory: FakePersistenceFactory) -> None:
    user, recipe = make_user(ALICE_ID), make_recipe()
    service.save_recipe(user, recipe)
    assert service.rate_recipe(user, recipe, 4) is True
    assert factory.user_recipes.ratings == {(ALICE_ID, RECIPE_ID): 4}
 
 
# Rate Recipe - controller
 
def test_rate_controller_path_c1_not_logged_in(client: FlaskClient) -> None:
    assert client.put(RATING_URL, json={"stars": 5}).status_code == 401
 
 
def test_rate_controller_path_c2_recipe_not_found(client: FlaskClient) -> None:
    response = client.put("/api/user-recipes/missing-recipe/rating", headers=login(ALICE_TOKEN),
                          json={"stars": 5})
    assert response.status_code == 404
 
 
def test_rate_controller_path_c3_body_not_json_object(client: FlaskClient,
                                                      factory: FakePersistenceFactory) -> None:
    client.post(SAVE_URL, headers=login(ALICE_TOKEN))
    response = client.put(RATING_URL, headers=login(ALICE_TOKEN), json=[5])
    assert response.status_code == 400
    assert factory.user_recipes.ratings == {}
 
 
def test_rate_controller_path_c4_invalid_stars(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    client.post(SAVE_URL, headers=login(ALICE_TOKEN))
    response = client.put(RATING_URL, headers=login(ALICE_TOKEN), json={"stars": 9})
    assert response.status_code == 400
    assert factory.user_recipes.ratings == {}
 
 
def test_rate_controller_path_c5_recipe_not_saved(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    response = client.put(RATING_URL, headers=login(ALICE_TOKEN), json={"stars": 5})
    assert response.status_code == 409
    assert factory.user_recipes.ratings == {}
 
 
def test_rate_controller_path_c6_rating_saved(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    client.post(SAVE_URL, headers=login(ALICE_TOKEN))
    response = client.put(RATING_URL, headers=login(ALICE_TOKEN), json={"stars": 3})
    assert response.status_code == 200
    assert factory.user_recipes.ratings == {(ALICE_ID, RECIPE_ID): 3}
 
 
# Mark Recipe as Completed - service
 
def test_complete_service_path_s1_already_completed(service: UserRecipeService,
                                                    factory: FakePersistenceFactory) -> None:
    user, recipe = make_user(ALICE_ID), make_recipe()
    service.mark_completed(user, recipe)
    assert service.mark_completed(user, recipe) is False
    assert factory.user_recipes.completed == {ALICE_ID: [RECIPE_ID]}
 
 
def test_complete_service_path_s2_marked_completed(service: UserRecipeService,
                                                   factory: FakePersistenceFactory) -> None:
    assert service.mark_completed(make_user(ALICE_ID), make_recipe()) is True
    assert factory.user_recipes.completed == {ALICE_ID: [RECIPE_ID]}
 
 
# Mark Recipe as Completed - controller
 
def test_complete_controller_path_c1_not_logged_in(client: FlaskClient, factory: FakePersistenceFactory) -> None:
    assert client.post(COMPLETE_URL).status_code == 401
    assert factory.user_recipes.completed == {}
 
 
def test_complete_controller_path_c2_recipe_not_found(client: FlaskClient) -> None:
    response = client.post("/api/user-recipes/missing-recipe/complete", headers=login(ALICE_TOKEN))
    assert response.status_code == 404
 
 
def test_complete_controller_path_c3_already_completed(client: FlaskClient,
                                                       factory: FakePersistenceFactory) -> None:
    client.post(COMPLETE_URL, headers=login(ALICE_TOKEN))
    assert client.post(COMPLETE_URL, headers=login(ALICE_TOKEN)).status_code == 409
    assert factory.user_recipes.completed == {ALICE_ID: [RECIPE_ID]}
 
 
def test_complete_controller_path_c4_marked_completed(client: FlaskClient,
                                                      factory: FakePersistenceFactory) -> None:
    response = client.post(COMPLETE_URL, headers=login(ALICE_TOKEN))
    assert response.status_code == 200
    assert response.json["completed"] is True
    assert factory.user_recipes.completed == {ALICE_ID: [RECIPE_ID]}
 