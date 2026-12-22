"""Recording what a user cooks, and learning their feature weights from it (database side).

The rules themselves are in learning.py; this loads the data, applies them and stores the result.
Nothing here commits: the caller commits together with the rest of its work (e.g. the pantry
change of "I made this"), so a cook and what it taught are saved together or not at all.
"""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import CookHistory, Feature, Recipe
from app.recommendations.features import NO_RATINGS, fits_diet, recipe_items, recipe_values
from app.recommendations.learning import apply_change, makeable, negate, weight_change
from app.recommendations.weights import (
    get_feature_weights,
    get_ratings,
    load_user_context,
    lock_feature_weights,
    save_feature_weights,
)


def learn_from_cook(db: Session, user_id: uuid.UUID, recipe_id: uuid.UUID, servings: int, today: date) -> CookHistory:
    """Record that the user cooked the recipe, and move their weights toward what it says about them.

    Call it BEFORE taking the ingredients out of the pantry: the feature values must describe the
    pantry the user chose with (afterwards, the food they just used is gone). The cooked recipe is
    compared with the other recipes that fit the user's diet and that they could have made (see
    makeable in learning.py).
    """
    lock_feature_weights(db, user_id)
    ctx = load_user_context(db, user_id, today)
    ratings = get_ratings(db, user_id)
    recipes = db.scalars(select(Recipe).options(selectinload(Recipe.ingredients), selectinload(Recipe.tags))).all()

    def values(recipe: Recipe):
        return recipe_values(recipe, recipe_items(recipe, ctx), ratings.get(recipe.id, NO_RATINGS), ctx)

    cooked = next(r for r in recipes if r.id == recipe_id)
    alternatives = makeable([values(r) for r in recipes if r.id != recipe_id and fits_diet(r, ctx.restrictions)])
    weights, applied = apply_change(get_feature_weights(db, user_id), weight_change(values(cooked), alternatives))
    save_feature_weights(db, user_id, {feature: weights[feature] for feature in applied})

    entry = CookHistory(
        user_id=user_id,
        recipe_id=recipe_id,
        servings=servings,
        weight_change={feature.value: delta for feature, delta in applied.items()},
    )
    db.add(entry)
    return entry


def undo_last_cook(db: Session, user_id: uuid.UUID, recipe_id: uuid.UUID) -> CookHistory | None:
    """Undo what the user's latest cook of the recipe taught (they rated it low, so it wasn't a
    choice to learn from). Returns that cook, or None if there was nothing to undo.

    Only the latest cook counts, since that's the one the rating is about, and each cook is undone
    at most once: rating low again, or rating high afterwards, changes nothing. The cook itself
    stays in the history, marked reverted.
    """
    lock_feature_weights(db, user_id)
    latest = db.scalar(
        select(CookHistory)
        .where(CookHistory.user_id == user_id, CookHistory.recipe_id == recipe_id)
        .order_by(CookHistory.cooked_at.desc(), CookHistory.id)
        .limit(1)
    )
    if latest is None or latest.reverted:
        return None

    # Features removed from the code since the cook are skipped, like their weight rows.
    change = {Feature(f): d for f, d in latest.weight_change.items() if f in Feature._value2member_map_}
    if change:
        weights, applied = apply_change(get_feature_weights(db, user_id), negate(change))
        save_feature_weights(db, user_id, {feature: weights[feature] for feature in applied})
    latest.reverted = True
    return latest
