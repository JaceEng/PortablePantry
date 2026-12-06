"""Basis path tests for two functional requirements.
Nathan Lopez

Requirement 1: Filter by Allergy      
Requirement 2: Filter by Calories
"""
from typing import List, Optional

import pytest

from filters.allergy_filter import AllergyFilter
from filters.calorie_filter import CalorieFilter
from filters.food_groups import in_group
from models.allergy import Allergy
from models.ingredient import Ingredient
from models.recipe import Recipe


def recipe(rid: str, ingredients: List[str], calories: Optional[int] = None) -> Recipe:
    return Recipe(rid, rid, "", "Test", None, "test", 4, calories, None, None,
                [Ingredient("", n, "", 1.0, "") for n in ingredients], [])


# Requirement 1: Filter by Allergy.

class TestInGroupBasisPaths:
    def test_path_1_known_group_no_match(self) -> None:
        assert in_group("chicken breast", "dairy") is False

    def test_path_2_unknown_group_no_match(self) -> None:
        assert in_group("white rice", "sesame") is False

    def test_path_3_unknown_group_match_loop_skipped(self) -> None:
        assert in_group("toasted sesame oil", "sesame") is True

    def test_path_4_known_group_match_loop_entered(self) -> None:
        assert in_group("peanut butter and cream", "dairy") is True

    def test_path_4_variant_excluded_phrase_removes_match(self) -> None:
        assert in_group("peanut butter", "dairy") is False

    def test_requirement_end_to_end_allergy_filter(self) -> None:
        safe = recipe("safe", ["rice", "chicken"])
        unsafe = recipe("unsafe", ["rice", "whole milk"])
        result = AllergyFilter([Allergy("a1", "Dairy")]).apply([safe, unsafe])
        assert [r.recipe_id for r in result] == ["safe"]


# Requirement 2: Filter by Calories.  CalorieFilter.apply(): V(G) = 7

class TestCalorieFilterBasisPaths:
    def kept(self, low: Optional[int], high: Optional[int], calories: Optional[int]) -> bool:
        return len(CalorieFilter(low, high).apply([recipe("r", ["rice"], calories)])) == 1

    def test_path_1_empty_list(self) -> None:
        assert CalorieFilter(100, 500).apply([]) == []

    def test_path_2_no_calorie_data_is_kept(self) -> None:
        assert self.kept(100, 500, None) is True

    def test_path_3_no_min_no_max(self) -> None:
        assert self.kept(None, None, 900) is True

    def test_path_4_no_min_under_max(self) -> None:
        assert self.kept(None, 500, 400) is True

    def test_path_5_no_min_over_max(self) -> None:
        assert self.kept(None, 500, 600) is False

    def test_path_6_below_min(self) -> None:
        assert self.kept(300, None, 200) is False

    def test_path_7_min_met_no_max(self) -> None:
        assert self.kept(300, None, 400) is True

    @pytest.mark.parametrize("calories, expected", [(300, True), (450, True), (500, True), (299, False), (501, False)])
    def test_boundaries_with_both_limits(self, calories: int, expected: bool) -> None:
        assert self.kept(300, 500, calories) is expected

    def test_keeps_order_and_filters_a_mixed_list(self) -> None:
        recipes = [recipe("a", ["x"], 100), recipe("b", ["x"], 400), recipe("c", ["x"], None), recipe("d", ["x"], 900)]
        result = CalorieFilter(200, 600).apply(recipes)
        assert [r.recipe_id for r in result] == ["b", "c"]
