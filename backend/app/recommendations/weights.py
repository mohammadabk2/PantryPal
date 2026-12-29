"""Reading a user's personalized recommendation values from the database.

A recipe's score for a user is roughly:
    score = Σ weight[feature] × feature_value(recipe, user)
The factors themselves are listed in Feature (app/models/user_feature_weight.py); the fixed
weights and other knobs live in app/recommendations/tuning.py.
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    DietaryRestriction,
    Feature,
    IngredientPrice,
    PantryItem,
    RecipeRating,
    UserDietaryRestriction,
    UserFeatureWeight,
    User,
    UserTagWeight,
)
from app.recipes.pantry_match import PantryStock
from app.recipes.units import Unit
from app.recommendations.features import UserContext
from app.recommendations.scoring import Ratings
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS

# Weights closer than this to their default count as the default (no row stored).
_SAME_AS_DEFAULT = 1e-6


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


def lock_feature_weights(db: Session, user_id: uuid.UUID) -> None:
    """Make every other change to the user's feature weights wait until this transaction ends.

    Call it before reading weights you will change (learning, an undo, a slider). A new user has
    no weight rows to lock, so the user's own row is locked instead. Without it, two quick
    "I made this" could both read the same weights and one update would be lost.
    """
    db.execute(select(User.id).where(User.id == user_id).with_for_update())


def save_feature_weights(db: Session, user_id: uuid.UUID, weights: dict[Feature, float]) -> None:
    """Store the given weights (pass only the ones that changed), keeping the rule that only
    non-default weights have a row.

    A weight equal to its default (e.g. learned back to it) has its row deleted. Doesn't commit.
    """
    for feature, weight in weights.items():
        if abs(weight - DEFAULT_FEATURE_WEIGHTS[feature]) < _SAME_AS_DEFAULT:
            db.execute(
                delete(UserFeatureWeight).where(
                    UserFeatureWeight.user_id == user_id, UserFeatureWeight.feature == feature.value
                )
            )
        else:
            stmt = insert(UserFeatureWeight).values(user_id=user_id, feature=feature.value, weight=weight)
            db.execute(
                stmt.on_conflict_do_update(
                    index_elements=[UserFeatureWeight.user_id, UserFeatureWeight.feature],
                    set_={"weight": stmt.excluded.weight, "updated_at": func.now()},
                )
            )


def get_tag_weights(db: Session, user_id: uuid.UUID) -> dict[str, float]:
    """Tag -> weight. Tags the user has no opinion on are missing (treat as 0)."""
    rows = db.execute(select(UserTagWeight.tag, UserTagWeight.weight).where(UserTagWeight.user_id == user_id))
    return dict(rows.all())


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


def get_pantry_stock(db: Session, user_id: uuid.UUID) -> list[PantryStock]:
    """The user's pantry items that are linked to an ingredient, ready for pantry matching."""
    return [
        PantryStock(p.ingredient_id, p.quantity, Unit(p.unit), p.use_by, p.expiration_date is None)
        for p in db.scalars(
            select(PantryItem).where(PantryItem.user_id == user_id, PantryItem.ingredient_id.is_not(None))
        )
    ]


def get_ratings(db: Session, user_id: uuid.UUID) -> dict[uuid.UUID, Ratings]:
    """Recipe id -> its ratings, for every rated recipe at once (rather than a query per recipe).

    Recipes nobody rated are absent: use NO_RATINGS from features.py for them.
    """
    mine = dict(
        db.execute(
            select(RecipeRating.recipe_id, RecipeRating.rating).where(RecipeRating.user_id == user_id)
        ).all()
    )
    return {
        recipe_id: Ratings(average=float(average), count=count, mine=mine.get(recipe_id))
        for recipe_id, average, count in db.execute(
            select(RecipeRating.recipe_id, func.avg(RecipeRating.rating), func.count()).group_by(
                RecipeRating.recipe_id
            )
        )
    }


def load_user_context(db: Session, user_id: uuid.UUID, today: date) -> UserContext:
    return UserContext(
        stock=get_pantry_stock(db, user_id),
        restrictions=get_dietary_restrictions(db, user_id),
        tag_weights=get_tag_weights(db, user_id),
        prices=get_ingredient_prices(db),
        today=today,
    )
