# Basis Path Testing: Create an Account and Edit Ingredients

Jaythan Grant

Two functional requirements are unit tested with basis path testing. All tests are in
`backend/tests/test_basis_path_create_account_edit_ingredients.py`. Run them from `backend/` with
`pytest tests/test_basis_path_create_account_edit_ingredients.py -v`.

| Requirement | Function tested | V(G) | Basis paths | Tests |
| --- | --- | --- | --- | --- |
| Create an Account | `AuthService.create_account()` in `services/authService.py` | 5 | 5 | 16 |
| Edit Ingredients | `IngredientService.edit_ingredient()` in `services/ingredient_service.py` | 8 | 8 (6 feasible) | 7 |

Steps used for each function: (1) number the statements, (2) draw the flow graph, (3) compute
cyclomatic complexity V(G), (4) list V(G) independent paths, (5) write one test per path.

---

## Requirement 1: Create an Account

`create_account(email, username, password)` checks the details, makes sure the username and email are
not already used, creates the Supabase Auth account, and saves the user's profile.

```python
def create_account(self, email, username, password):
    email = clean_email(email)                                                  # 1
    username = clean_username(username)                                         # 1
    check_password(password)                                                    # 1
    if self._user_repository.find_by_username(username) is not None:            # 2 (decision)
        raise AuthServiceError("That username is not available.", 409)          # 3
    if self._user_repository.find_by_email(email) is not None:                  # 4 (decision)
        raise AuthServiceError("An account with that email already exists.", 409)  # 5
    response = self._with_auth_client(lambda auth: auth.sign_up({...}), "...")  # 6
    if response.user is None:                                                   # 7 (decision)
        raise AuthServiceError("Could not create the account.", 400)            # 8
    if response.user.identities == []:                                         # 9 (decision)
        raise AuthServiceError("An account with that email already exists.", 409)  # 10
    user = User(...)                                                            # 11
    self._user_repository.save(user)                                            # 11
    return user                                                                 # 12
```

The three checks in node 1 are calls to helper functions. An invalid value raises an error inside the
helper, so those are tested as extra cases, not as paths of this function.

### Flow graph

```mermaid
flowchart TD
    N1["1: clean and check details"] --> N2{"2: username taken?"}
    N2 -- yes --> N3["3: raise 409"]
    N2 -- no --> N4{"4: email taken?"}
    N4 -- yes --> N5["5: raise 409"]
    N4 -- no --> N6["6: sign up with Supabase Auth"]
    N6 --> N7{"7: no user returned?"}
    N7 -- yes --> N8["8: raise 400"]
    N7 -- no --> N9{"9: no identities?"}
    N9 -- yes --> N10["10: raise 409"]
    N9 -- no --> N11["11: build User and save profile"]
    N11 --> N12["12: return user"]
    N3 --> E([exit])
    N5 --> E
    N8 --> E
    N10 --> E
    N12 --> E
```

### Cyclomatic complexity

- Predicate nodes: 2, 4, 7, 9 (4 predicates). V(G) = 4 + 1 = **5**
- Edges 16, nodes 13: V(G) = E - N + 2 = 16 - 13 + 2 = **5**
- Regions (including the outside region): **5**

### Basis paths and test cases

| Path | Node sequence | Input | Expected | Test |
| --- | --- | --- | --- | --- |
| 1 | 1-2-3 | username `"Alice"` already used | error 409, nothing saved | `test_path_1_username_taken` |
| 2 | 1-2-4-5 | email `"alice@example.test"` already used | error 409, nothing saved | `test_path_2_email_taken` |
| 3 | 1-2-4-6-7-8 | Supabase returns no user | error 400, nothing saved | `test_path_3_sign_up_returns_no_user` |
| 4 | 1-2-4-6-7-9-10 | Supabase returns a user with no identities | error 409, nothing saved | `test_path_4_email_already_registered_hidden_by_supabase` |
| 5 | 1-2-4-6-7-9-11-12 | `" Alice@Example.TEST "`, `"  Alice   Smith "`, valid password | user created and saved as `"alice@example.test"`, `"Alice Smith"` | `test_path_5_account_created_and_profile_saved` |

Each path adds at least one edge the earlier paths did not use, so the 5 paths are linearly independent
and cover every edge of the graph.

Extra cases: password lengths at and just outside each boundary (7, 8, 72, 73), six invalid emails and
usernames that the helpers in node 1 refuse with error 400, and
`test_requirement_end_to_end_create_account`, which signs up through the app, reads the new profile, and
checks that signing up again with the same details is refused.

---

## Requirement 2: Edit Ingredients

`edit_ingredient(user, ingredient)` replaces the saved ingredient that has the same id. If that
ingredient is also a favorite, the favorite is replaced too. It returns `False` when the ingredient is
not in the user's pantry.

```python
def edit_ingredient(self, user, ingredient):
    pantry = self._pantry_repository.find_by_user_id(user.user_id)
    if not any(item.ingredient_id == ingredient.ingredient_id for item in pantry.saved_ingredients):
        return False
    ingredients = [ingredient if item.ingredient_id == ingredient.ingredient_id else item
                   for item in pantry.saved_ingredients]
    favorites = [ingredient if item.ingredient_id == ingredient.ingredient_id else item
                 for item in pantry.favorite_ingredients]
    self._save_pantry(user, pantry, ingredients, favorites)
    return True
```

`any()` and both comprehensions are expanded into loops with each condition as its own decision node:

| Node | Statement |
| --- | --- |
| 1 | `pantry = find_by_user_id(...)` |
| 2 | `any()` loop: another saved ingredient? (decision) |
| 3 | same id as the edited ingredient? (decision; yes means found, and `any()` stops) |
| 4 | `not found` (decision) |
| 5 | `return False` |
| 6 | ingredients loop: another saved ingredient? (decision) |
| 7 | same id as the edited ingredient? (decision) |
| 8 | add the edited ingredient |
| 9 | keep the ingredient |
| 10 | favorites loop: another favorite? (decision) |
| 11 | same id as the edited ingredient? (decision) |
| 12 | add the edited ingredient |
| 13 | keep the favorite |
| 14 | save the pantry, `return True` |

### Flow graph

```mermaid
flowchart TD
    N1["1: load pantry"] --> N2{"2: another saved ingredient?"}
    N2 -- yes --> N3{"3: same id?"}
    N3 -- no --> N2
    N3 -- yes --> N4{"4: not found?"}
    N2 -- no --> N4
    N4 -- yes --> N5["5: return False"]
    N4 -- no --> N6{"6: another saved ingredient?"}
    N6 -- yes --> N7{"7: same id?"}
    N7 -- yes --> N8["8: add edited"]
    N7 -- no --> N9["9: keep"]
    N8 --> N6
    N9 --> N6
    N6 -- no --> N10{"10: another favorite?"}
    N10 -- yes --> N11{"11: same id?"}
    N11 -- yes --> N12["12: add edited"]
    N11 -- no --> N13["13: keep"]
    N12 --> N10
    N13 --> N10
    N10 -- no --> N14["14: save, return True"]
    N5 --> E([exit])
    N14 --> E
```

### Cyclomatic complexity

- Predicate nodes: 2, 3, 4, 6, 7, 10, 11 (7 predicates). V(G) = 7 + 1 = **8**
- Edges 21, nodes 15: V(G) = E - N + 2 = 21 - 15 + 2 = **8**

### Basis paths and test cases

| Path | Node sequence | Input (saved, favorites, edited) | Expected | Test |
| --- | --- | --- | --- | --- |
| 1 | 1-2-4-5 | `[]`, `[]`, `i1 "rice"` | `False`, nothing saved | `test_path_1_empty_pantry` |
| 2 | 1-2-3-2-4-5 | `[i1 rice]`, `[]`, `missing "beans"` | `False`, nothing saved | `test_path_2_ingredient_not_in_pantry` |
| 3 | 1-2-3-4-6-7-8-6-10-14 | `[i1 rice]`, `[]`, `i1 "brown rice"` | `True`, `["brown rice"]` | `test_path_3_only_ingredient_no_favorites` |
| 4 | 1-2-3-2-3-4-6-7-9-6-7-8-6-10-14 | `[i1 chicken, i2 rice]`, `[]`, `i2 "brown rice"` | `True`, `["chicken", "brown rice"]` | `test_path_4_other_ingredient_unchanged` |
| 5 | 1-2-3-2-3-4-6-7-9-6-7-8-6-10-11-13-10-14 | `[i1 chicken, i2 rice]`, `[chicken]`, `i2 "brown rice"` | `True`, favorites `["chicken"]` | `test_path_5_favorite_is_not_the_edited_one` |
| 6 | 1-2-3-2-3-4-6-7-9-6-7-8-6-10-11-12-10-14 | `[i1 chicken, i2 rice]`, `[rice]`, `i2 "brown rice"` | `True`, favorites `["brown rice"]` | `test_path_6_edited_ingredient_is_a_favorite` |
| 7 | 1-2-3-4-5 | none | infeasible | none |
| 8 | 1-2-4-6-10-14 | none | infeasible | none |

Each of paths 1 to 6 adds at least one edge the earlier paths did not use, and together they cover all
21 edges of the graph.

Paths 7 and 8 are independent paths of the graph but cannot happen, because decision 4 depends on how
the `any()` loop ended. Leaving the loop through 3 (same id) always means the ingredient was found, so 4
goes to 6, never to 5 (path 7). Leaving it through 2 (no more ingredients) always means it was not found,
so 4 goes to 5, never to 6 (path 8). The same correlation means every path that reaches 6 also adds the
edited ingredient at 8.

Extra case: `test_requirement_end_to_end_edit_ingredient` edits an ingredient through the app. A blank
name is refused (400), a name that matches another ingredient in different capitals (`"CHICKEN"`) is
refused (409), an unknown ingredient is not found (404), and a valid edit keeps the ingredient as a
favorite at the top of the list and is still there when the list is loaded again.

---

## Result

`pytest` from `backend/`: all tests pass (the 23 basis path tests plus the existing suite).
