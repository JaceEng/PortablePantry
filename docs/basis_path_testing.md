# Basis Path Testing

Two functional requirements are unit tested with basis path testing. All tests are in
`backend/tests/test_basis_path.py`. Run them from `backend/` with `pytest tests/test_basis_path.py -v`.

| Requirement | Function tested | V(G) | Basis paths | Tests |
| --- | --- | --- | --- | --- |
| Filter by Allergy (use case 2) | `in_group()` in `filters/food_groups.py` | 4 | 4 | 6 |
| Filter by Calories (use case 24) | `CalorieFilter.apply()` in `filters/calorie_filter.py` | 7 | 7 | 13 |

Steps used for each function: (1) number the statements, (2) draw the flow graph, (3) compute
cyclomatic complexity V(G), (4) list V(G) independent paths, (5) write one test per path.

---

## Requirement 1: Filter by Allergy

`AllergyFilter` removes a recipe when any ingredient belongs to an allergen group. The decision
logic is in `in_group(ingredient_name, group)`.

```python
def in_group(ingredient_name: str, group: str) -> bool:
    name = ingredient_name.lower()                                              # 1
    pattern, excludes = _COMPILED.get(group) or (_single_word_pattern(group), [])  # 2 (decision), 3, 4
    if not pattern.search(name):                                                # 5 (decision)
        return False                                                            # 6
    for phrase in excludes:                                                     # 7 (decision)
        name = name.replace(phrase, " ")                                        # 8
    return bool(pattern.search(name))                                           # 9
```

### Flow graph

```mermaid
flowchart TD
    N1["1: name = lower()"] --> N2{"2: group known?"}
    N2 -- yes --> N3["3: use group pattern"]
    N2 -- no --> N4["4: use single word pattern"]
    N3 --> N5{"5: pattern matches?"}
    N4 --> N5
    N5 -- no --> N6["6: return False"]
    N5 -- yes --> N7{"7: more excluded phrases?"}
    N7 -- yes --> N8["8: remove phrase"]
    N8 --> N7
    N7 -- no --> N9["9: return bool(match)"]
    N6 --> E([exit])
    N9 --> E
```

### Cyclomatic complexity

- Predicate nodes: 2, 5, 7 (3 predicates). V(G) = 3 + 1 = **4**
- Edges 12, nodes 10: V(G) = E - N + 2 = 12 - 10 + 2 = **4**
- Regions (including the outside region): **4**

### Basis paths and test cases

| Path | Node sequence | Input (name, group) | Expected | Test |
| --- | --- | --- | --- | --- |
| 1 | 1-2-3-5-6 | `"chicken breast"`, `"dairy"` | `False` | `test_path_1_known_group_no_match` |
| 2 | 1-2-4-5-6 | `"white rice"`, `"sesame"` | `False` | `test_path_2_unknown_group_no_match` |
| 3 | 1-2-4-5-7-9 | `"toasted sesame oil"`, `"sesame"` | `True` | `test_path_3_unknown_group_match_loop_skipped` |
| 4 | 1-2-3-5-7-8-7-9 | `"peanut butter and cream"`, `"dairy"` | `True` | `test_path_4_known_group_match_loop_entered` |

Extra cases: `"peanut butter"` with `"dairy"` follows path 4 but returns `False`, because the excluded phrase
removes the only match. `test_requirement_end_to_end_allergy_filter` checks the full `AllergyFilter.apply`.

---

## Requirement 2: Filter by Calories

`CalorieFilter(min_calories, max_calories).apply(recipes)` keeps recipes inside a calorie range.
Either limit may be empty, and recipes with no calorie data (TheMealDB) are kept.

```python
def apply(self, recipes):
    return [r for r in recipes if r.calories is None or (
        (self._min_calories is None or r.calories >= self._min_calories)
        and (self._max_calories is None or r.calories <= self._max_calories))]
```

The comprehension is expanded into a loop with each condition as its own decision node:

| Node | Statement |
| --- | --- |
| 1 | `for r in recipes` (decision: another recipe?) |
| 2 | `r.calories is None` (decision) |
| 3 | `self._min_calories is None` (decision) |
| 4 | `r.calories >= self._min_calories` (decision) |
| 5 | `self._max_calories is None` (decision) |
| 6 | `r.calories <= self._max_calories` (decision) |
| K | keep the recipe (append to result) |
| D | drop the recipe |
| R | return the result list |

### Flow graph

```mermaid
flowchart TD
    N1{"1: another recipe?"} -- no --> R(["R: return list"])
    N1 -- yes --> N2{"2: calories is None?"}
    N2 -- yes --> K["K: keep"]
    N2 -- no --> N3{"3: min is None?"}
    N3 -- yes --> N5{"5: max is None?"}
    N3 -- no --> N4{"4: calories >= min?"}
    N4 -- yes --> N5
    N4 -- no --> D["D: drop"]
    N5 -- yes --> K
    N5 -- no --> N6{"6: calories <= max?"}
    N6 -- yes --> K
    N6 -- no --> D
    K --> N1
    D --> N1
```

### Cyclomatic complexity

- Predicate nodes: 1, 2, 3, 4, 5, 6 (6 predicates). V(G) = 6 + 1 = **7**
- Edges 14, nodes 9: V(G) = E - N + 2 = 14 - 9 + 2 = **7**

### Basis paths and test cases

Each path processes one recipe (path 1 processes none), then returns.

| Path | Node sequence | Input (min, max, calories) | Expected | Test |
| --- | --- | --- | --- | --- |
| 1 | 1-R | `[]` (empty list) | `[]` | `test_path_1_empty_list` |
| 2 | 1-2-K-1-R | `100, 500, None` | kept | `test_path_2_no_calorie_data_is_kept` |
| 3 | 1-2-3-5-K-1-R | `None, None, 900` | kept | `test_path_3_no_min_no_max` |
| 4 | 1-2-3-5-6-K-1-R | `None, 500, 400` | kept | `test_path_4_no_min_under_max` |
| 5 | 1-2-3-5-6-D-1-R | `None, 500, 600` | dropped | `test_path_5_no_min_over_max` |
| 6 | 1-2-3-4-D-1-R | `300, None, 200` | dropped | `test_path_6_below_min` |
| 7 | 1-2-3-4-5-K-1-R | `300, None, 400` | kept | `test_path_7_min_met_no_max` |

Each path adds at least one edge the earlier paths did not use, so the 7 paths are linearly independent
and cover every edge of the graph.

Extra cases: both limits set with calories at and just outside each boundary (299, 300, 450, 500, 501), and a
mixed list that checks order is kept.

---

## Result

`pytest` from `backend/`: all tests pass (the 19 basis path tests plus the existing suite).
