"""Whether a recipe fits a user's dietary restrictions, worked out from its ingredients.

Each ingredient lists what it contains (Ingredient.contains). A restriction forbids some of
those values; kosher also forbids meat and dairy in the same recipe. Optional ingredients
count too, except that nut-, gluten- and dairy-free users get the recipe without them.
"""

from collections.abc import Iterable

from app.models import Contains, DietaryRestriction

_ANIMAL_FLESH = frozenset({Contains.MEAT, Contains.POULTRY, Contains.PORK, Contains.FISH, Contains.SHELLFISH})

# Restriction -> what a recipe for it must not contain.
FORBIDDEN: dict[DietaryRestriction, frozenset[Contains]] = {
    DietaryRestriction.VEGETARIAN: _ANIMAL_FLESH,
    DietaryRestriction.VEGAN: _ANIMAL_FLESH | {Contains.DAIRY, Contains.EGG, Contains.HONEY},
    DietaryRestriction.GLUTEN_FREE: frozenset({Contains.GLUTEN}),
    DietaryRestriction.DAIRY_FREE: frozenset({Contains.DAIRY}),
    DietaryRestriction.NUT_FREE: frozenset({Contains.NUTS}),
    # Simplified: we can't know whether the meat itself is halal/kosher certified.
    DietaryRestriction.HALAL: frozenset({Contains.PORK, Contains.ALCOHOL}),
    DietaryRestriction.KOSHER: frozenset({Contains.PORK, Contains.SHELLFISH}),
}

# Kosher: meat or poultry together with dairy isn't allowed (fish with dairy is fine).
_KOSHER_MEAT = frozenset({Contains.MEAT, Contains.POULTRY})


# Restrictions met by leaving an optional ingredient out. For the others, a recipe that only
# fits without an optional ingredient doesn't fit (a vegan version is a separate recipe).
CAN_LEAVE_OUT = frozenset(
    {DietaryRestriction.NUT_FREE, DietaryRestriction.GLUTEN_FREE, DietaryRestriction.DAIRY_FREE}
)


def recipe_contains(ingredient_contains: Iterable[Iterable[str]]) -> set[Contains]:
    """Everything a recipe contains, from each ingredient's `contains` list.

    Unknown values (removed from Contains since) are ignored.
    """
    result: set[Contains] = set()
    for values in ingredient_contains:
        result.update(Contains(v) for v in values if v in Contains._value2member_map_)
    return result


def broken_restrictions(
    contains: set[Contains], restrictions: Iterable[DietaryRestriction]
) -> set[DietaryRestriction]:
    """The restrictions a recipe that contains `contains` breaks. Empty means it fits."""
    broken = set()
    for restriction in restrictions:
        if contains & FORBIDDEN[restriction]:
            broken.add(restriction)
        elif restriction == DietaryRestriction.KOSHER and contains & _KOSHER_MEAT and Contains.DAIRY in contains:
            broken.add(restriction)
    return broken


def leave_out(contains: Iterable[str], optional: bool, restrictions: Iterable[DietaryRestriction]) -> bool:
    """Whether a user with these restrictions should cook the recipe without this ingredient."""
    return optional and bool(
        broken_restrictions(recipe_contains([contains]), CAN_LEAVE_OUT & set(restrictions))
    )


def recipe_broken_restrictions(
    ingredients: Iterable[tuple[Iterable[str], bool]], restrictions: Iterable[DietaryRestriction]
) -> set[DietaryRestriction]:
    """The restrictions a recipe breaks. `ingredients`: each one's (contains, optional)."""
    ingredients = list(ingredients)
    restrictions = set(restrictions)
    everything = recipe_contains(contains for contains, _ in ingredients)
    kept = recipe_contains(c for c, optional in ingredients if not leave_out(c, optional, restrictions))
    return broken_restrictions(everything, restrictions - CAN_LEAVE_OUT) | broken_restrictions(
        kept, restrictions & CAN_LEAVE_OUT
    )


def fits(contains: set[Contains], restrictions: Iterable[DietaryRestriction]) -> bool:
    return not broken_restrictions(contains, restrictions)
