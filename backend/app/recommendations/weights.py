"""Reading a user's personalized recommendation values from the database.

A recipe's score for a user is roughly:
    score = Σ weight[feature] × feature_value(recipe, user)
The factors themselves are listed in Feature (app/models/user_feature_weight.py); the fixed
weights and other knobs live in app/recommendations/tuning.py.
"""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DietaryRestriction,
    Feature,
    IngredientPrice,
    UserDietaryRestriction,
    UserFeatureWeight,
    UserTagWeight,
)
from app.recipes.units import Unit
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS


def get_feature_weights(db: Session, user_id: uuid.UUID) -> dict[Feature, float]:
    """The user's weights: defaults, with any personalized values on top."""
    weights = dict(DEFAULT_FEATURE_WEIGHTS)
    rows = db.execute(
        select(UserFeatureWeight.feature, UserFeatureWeight.weight).where(UserFeatureWeight.user_id == user_id)
    )
    for feature, weight in rows:
        try:
            weights[Feature(feature)] = weight
        except ValueError:
            continue  # a feature that was removed from the code; ignore its old rows
    return weights


def get_tag_weights(db: Session, user_id: uuid.UUID) -> dict[str, float]:
    """Tag -> weight. Tags the user has no opinion on are missing (treat as 0)."""
    rows = db.execute(select(UserTagWeight.tag, UserTagWeight.weight).where(UserTagWeight.user_id == user_id))
    return dict(rows.tuples().all())


def get_ingredient_prices(db: Session) -> dict[uuid.UUID, tuple[Decimal, Unit]]:
    """Ingredient id -> (price, unit): the curated price of one `unit` of it, for the cost factor.

    The same for every user. Ingredients with no price are absent, so the cost factor just
    leaves them out (see cost_value in scoring.py).
    """
    rows = db.execute(select(IngredientPrice.ingredient_id, IngredientPrice.price, IngredientPrice.unit))
    return {ingredient_id: (price, Unit(unit)) for ingredient_id, price, unit in rows}


def get_dietary_restrictions(db: Session, user_id: uuid.UUID) -> set[DietaryRestriction]:
    rows = db.scalars(
        select(UserDietaryRestriction.restriction).where(UserDietaryRestriction.user_id == user_id)
    )
    return {DietaryRestriction(r) for r in rows if r in DietaryRestriction._value2member_map_}
