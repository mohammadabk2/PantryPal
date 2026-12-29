import uuid
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient, PantryItem, Recipe, RecipeIngredient, RecipeRating, RecipeTag
from app.recipes.cook_recipe import PantryLot, Used, cook
from app.recipes.diet import leave_out, recipe_broken_restrictions
from app.recipes.language import get_language, pick
from app.recipes.pantry_match import Needed, match
from app.recipes.recipe_lines import apply_swaps, merge_lines, needed_lines, parse_choices, plan_swaps, swap_line
from app.recipes.swaps import SwapOption
from app.recipes.units import Unit, Weights
from app.recommendations.features import NO_RATINGS, UserContext, recipe_items, recipe_values
from app.recommendations.history import learn_from_cook, undo_last_cook
from app.recommendations.scoring import Ratings, score, full_shopping_cost
from app.recommendations.tuning import UNDO_RATING_MAX
from app.recommendations.weights import (
    get_dietary_restrictions,
    get_feature_weights,
    get_pantry_stock,
    get_ratings,
    load_user_context,
)
from app.schemas.recipe import (
    CookedPantryItem,
    CookRequest,
    CookResult,
    IngredientSwapsRead,
    NotTakenIngredient,
    IngredientRead,
    RatingUpdate,
    RecipeDetail,
    RecipeIngredientRead,
    RecipeRecommendation,
    RecipeScore,
    RecipeSummary,
    RecipeSwaps,
    SwapOptionRead,
)
from app.schemas.recipe import RecipeRating as RecipeRatingRead

router = APIRouter(tags=["recipes"])
DB = Annotated[Session, Depends(get_db)]
Lang = Annotated[str, Depends(get_language)]


def _summary(recipe: Recipe, lang: str, restrictions) -> dict:
    broken = recipe_broken_restrictions(
        ((ri.ingredient.contains, ri.optional) for ri in recipe.ingredients), restrictions
    )
    return {
        "id": recipe.id,
        "slug": recipe.slug,
        "title": pick(recipe.title, lang),
        "servings": recipe.servings,
        "total_minutes": recipe.total_minutes,
        "image_url": recipe.image_url,
        "tags": sorted(t.tag for t in recipe.tags),
        "broken_restrictions": sorted(broken, key=lambda r: r.value),
        "leave_out": [
            pick(ri.ingredient.name, lang)
            for ri in recipe.ingredients
            if leave_out(ri.ingredient.contains, ri.optional, restrictions)
        ],
    }


def _get_recipe(db: Session, recipe_id: uuid.UUID) -> Recipe:
    recipe = db.scalar(
        select(Recipe)
        .where(Recipe.id == recipe_id)
        .options(selectinload(Recipe.ingredients), selectinload(Recipe.tags))
    )
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")
    return recipe


@router.get("/recipes", response_model=list[RecipeSummary])
def list_recipes(
    user: CurrentUser,
    db: DB,
    lang: Lang,
    tag: Annotated[list[str] | None, Query(description="Only recipes with all of these tags")] = None,
    fits_diet: Annotated[bool, Query(description="Only recipes that fit the user's dietary restrictions")] = True,
):
    query = select(Recipe).options(selectinload(Recipe.ingredients), selectinload(Recipe.tags))
    for t in tag or []:
        query = query.where(Recipe.tags.any(RecipeTag.tag == t.strip().lower()))
    restrictions = get_dietary_restrictions(db, user.id)
    # Dietary checks run in Python: fine for hundreds of recipes. Move them to SQL if that grows.
    summaries = [_summary(r, lang, restrictions) for r in db.scalars(query)]
    if fits_diet:
        summaries = [s for s in summaries if not s["broken_restrictions"]]
    return sorted(summaries, key=lambda s: s["title"])


def _rank(
    recipes: Iterable[Recipe],
    ratings: Mapping[uuid.UUID, Ratings],
    ctx: UserContext,
    feature_weights,
    lang: str,
    limit: int,
) -> list[RecipeRecommendation]:
    """Score each recipe for the user and return the best `limit`, highest score first.

    Pure: all the data is loaded by the caller. `ratings`: recipe id -> its ratings (unrated
    recipes may be absent). Recipes that don't fit the user's diet are dropped.
    """
    ranked = []
    for recipe in recipes:
        summary = _summary(recipe, lang, ctx.restrictions)
        if summary["broken_restrictions"]:
            continue  # recommendations only include recipes the user can actually make
        items = recipe_items(recipe, ctx)
        values = recipe_values(recipe, items, ratings.get(recipe.id, NO_RATINGS), ctx)
        result = score(values, feature_weights)
        ranked.append((result, summary, full_shopping_cost(items)))

    ranked.sort(key=lambda r: r[0].total, reverse=True)
    return [
        RecipeRecommendation(
            **summary,
            score=RecipeScore(total=result.total, contributions=result.contributions),
            estimated_cost=None if cost is None else round(cost, 2),
        )
        for result, summary, cost in ranked[:limit]
    ]


@router.get("/recipes/recommendations", response_model=list[RecipeRecommendation])
def recommend_recipes(
    user: CurrentUser,
    db: DB,
    lang: Lang,
    limit: Annotated[int, Query(ge=1, le=100, description="How many recipes to return")] = 20,
):
    """Recipes that fit the user's diet, ranked by their personalized score (highest first).

    Each result carries the score and what every factor contributed, so the UI can show why it
    was suggested. See app/recommendations/scoring.py for how the score is worked out.
    """
    recipes = db.scalars(select(Recipe).options(selectinload(Recipe.ingredients), selectinload(Recipe.tags)))
    return _rank(
        recipes,
        get_ratings(db, user.id),
        load_user_context(db, user.id, date.today()),
        get_feature_weights(db, user.id),
        lang,
        limit,
    )


@router.get("/recipes/{recipe_id}", response_model=RecipeDetail)
def get_recipe(recipe_id: uuid.UUID, user: CurrentUser, db: DB, lang: Lang):
    recipe = _get_recipe(db, recipe_id)
    restrictions = get_dietary_restrictions(db, user.id)

    stock = get_pantry_stock(db, user.id)
    ingredients = []
    for ri in recipe.ingredients:
        if leave_out(ri.ingredient.contains, ri.optional, restrictions):
            continue  # named in the recipe's leave_out instead
        unit = Unit(ri.unit) if ri.unit else None
        m = match(
            Needed(ri.ingredient_id, ri.quantity, unit, ri.ingredient.is_staple, Weights.of(ri.ingredient)),
            stock,
            date.today(),
        )
        ingredients.append(
            RecipeIngredientRead(
                ingredient=IngredientRead(
                    id=ri.ingredient.id,
                    slug=ri.ingredient.slug,
                    name=pick(ri.ingredient.name, lang),
                    default_unit=ri.ingredient.default_unit,
                ),
                quantity=ri.quantity,
                unit=unit,
                optional=ri.optional,
                note=pick(ri.note, lang),
                status=m.status,
                missing_quantity=m.missing_quantity,
                expires_on=m.expires_on,
                expires_on_estimated=m.expires_on_estimated,
            )
        )

    average, count = db.execute(
        select(func.avg(RecipeRating.rating), func.count()).where(RecipeRating.recipe_id == recipe.id)
    ).one()
    mine = db.scalar(
        select(RecipeRating.rating).where(RecipeRating.recipe_id == recipe.id, RecipeRating.user_id == user.id)
    )
    return RecipeDetail(
        **_summary(recipe, lang, restrictions),
        steps=pick(recipe.steps, lang) or [],
        ingredients=ingredients,
        rating=RecipeRatingRead(average=float(average) if average is not None else None, count=count, mine=mine),
    )


@router.get("/recipes/{recipe_id}/swaps", response_model=RecipeSwaps)
def get_recipe_swaps(
    recipe_id: uuid.UUID,
    user: CurrentUser,
    db: DB,
    lang: Lang,
    choose: Annotated[
        list[str] | None,
        Query(description="The user's picks, as original:substitute slugs, e.g. egg:tofu. egg:egg keeps the egg"),
    ] = None,
):
    """Substitutes for the ingredients that break the user's diet. Changes nothing.

    Each substitute is also compared with the user's pantry. The shopping list and cooking use the
    same picks. The logic is in app/recipes/swaps.py; the rules in app/seed/data/ingredient_swaps.json.
    """
    recipe = _get_recipe(db, recipe_id)
    restrictions = get_dietary_restrictions(db, user.id)
    swaps = plan_swaps(db, recipe, restrictions, parse_choices(choose))
    plan, by_slug = swaps.plan, swaps.by_slug
    to_use = apply_swaps(recipe, restrictions, swaps)
    stock = get_pantry_stock(db, user.id)

    def read(i: Ingredient) -> IngredientRead:
        return IngredientRead(id=i.id, slug=i.slug, name=pick(i.name, lang), default_unit=i.default_unit)

    def option(original: RecipeIngredient, o: SwapOption) -> SwapOptionRead:
        # Counted together with the rest of the recipe, like the shopping list does.
        line = swap_line(o, swaps, original.optional)
        rest = [n for ingredient_id, n in to_use.items() if ingredient_id != original.ingredient_id]
        total = merge_lines([line, *rest])[0]
        i = line.ingredient
        m = match(Needed(i.id, total.quantity, total.unit, i.is_staple, Weights.of(i)), stock, date.today())
        return SwapOptionRead(
            ingredient=read(i),
            quantity=o.quantity,
            unit=o.unit,
            note=pick(dict(o.note), lang) if o.note else None,
            status=m.status,
            missing_quantity=m.missing_quantity,
            expires_on=m.expires_on,
            expires_on_estimated=m.expires_on_estimated,
        )

    originals = {ri.ingredient.slug: ri for ri in recipe.ingredients}
    return RecipeSwaps(
        recipe_id=recipe.id,
        restrictions=sorted(restrictions, key=lambda r: r.value),
        ingredients=[
            IngredientSwapsRead(
                ingredient=read(by_slug[found.slug]),
                quantity=originals[found.slug].quantity,
                unit=originals[found.slug].unit,
                breaks=sorted(found.breaks, key=lambda r: r.value),
                options=[option(originals[found.slug], o) for o in found.options],
            )
            for found in plan.ingredients
        ],
        fits_with_swaps=plan.fits_with_swaps,
        still_broken=sorted(plan.still_broken, key=lambda r: r.value),
    )


@router.put("/me/recipes/{recipe_id}/rating", response_model=RatingUpdate)
def rate_recipe(recipe_id: uuid.UUID, body: RatingUpdate, user: CurrentUser, db: DB):
    """Set the user's 1–5 rating of a recipe, replacing any earlier one.

    A low rating (UNDO_RATING_MAX stars or fewer) also undoes what the user's latest cook of the
    recipe taught their feature weights (see undo_last_cook in app/recommendations/history.py).
    """
    if db.get(Recipe, recipe_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")
    stmt = insert(RecipeRating).values(user_id=user.id, recipe_id=recipe_id, rating=body.rating)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[RecipeRating.user_id, RecipeRating.recipe_id],
            set_={"rating": stmt.excluded.rating, "updated_at": func.now()},
        )
    )
    if body.rating <= UNDO_RATING_MAX:
        undo_last_cook(db, user.id, recipe_id)
    db.commit()
    return body


@router.delete("/me/recipes/{recipe_id}/rating", status_code=status.HTTP_204_NO_CONTENT)
def unrate_recipe(recipe_id: uuid.UUID, user: CurrentUser, db: DB):
    db.execute(delete(RecipeRating).where(RecipeRating.user_id == user.id, RecipeRating.recipe_id == recipe_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/recipes/{recipe_id}/cook", response_model=CookResult)
def cook_recipe(recipe_id: uuid.UUID, body: CookRequest, user: CurrentUser, db: DB, lang: Lang):
    """"I made this recipe": take the ingredients for `servings` servings out of the user's pantry,
    and say what was taken and what the pantry didn't have.

    Uses the same ingredients the recipe page shows: left-out optional ones aren't taken, and
    substitutes are taken instead of what breaks the user's diet (app/recipes/recipe_lines.py).
    Whatever the pantry is short of is skipped; see app/recipes/cook_recipe.py.

    Also records the cook and learns the user's feature weights from it (see
    app/recommendations/history.py), saved together with the pantry change.
    """
    recipe = _get_recipe(db, recipe_id)
    # Before the pantry changes: learning must see the pantry the user chose this recipe with.
    history = learn_from_cook(db, user.id, recipe.id, body.servings, date.today())
    restrictions = get_dietary_restrictions(db, user.id)
    lines = needed_lines(db, recipe, restrictions, body.swaps)
    ingredients = [Used(n.ingredient.id, n.quantity, n.unit, Weights.of(n.ingredient)) for n in lines]

    # Lock the user's items, so two "I made this" at once can't both take the same food.
    items = {
        p.id: p
        for p in db.scalars(
            select(PantryItem)
            .where(
                PantryItem.user_id == user.id,
                PantryItem.ingredient_id.in_({u.ingredient_id for u in ingredients}),
            )
            # Only pantry_items: the item's ingredient comes with an outer join (lazy="joined"),
            # and Postgres can't lock that side of it.
            .with_for_update(of=PantryItem)
        )
    }
    changes = cook(
        ingredients,
        [PantryLot(p.id, p.ingredient_id, p.quantity, Unit(p.unit), p.use_by) for p in items.values()],
        body.servings,
        recipe.servings,
        date.today(),
    )

    def cooked(item: PantryItem, left: Decimal) -> CookedPantryItem:
        return CookedPantryItem(
            id=item.id, name=item.name, unit=Unit(item.unit), used=item.quantity - left, left=left
        )

    pantry_items = []
    for item_id, left in changes.updated.items():
        pantry_items.append(cooked(items[item_id], left))
        items[item_id].quantity = left
    for item_id in changes.removed:
        pantry_items.append(cooked(items[item_id], Decimal(0)))
        db.delete(items[item_id])
    db.commit()

    by_id = {n.ingredient.id: n.ingredient for n in lines}
    not_taken = [
        NotTakenIngredient(
            ingredient=IngredientRead(
                id=by_id[n.ingredient_id].id,
                slug=by_id[n.ingredient_id].slug,
                name=pick(by_id[n.ingredient_id].name, lang),
                default_unit=by_id[n.ingredient_id].default_unit,
            ),
            quantity=n.quantity.quantize(Decimal("0.001")),
            unit=n.unit,
        )
        for n in changes.not_taken
    ]
    return CookResult(
        recipe_id=recipe.id,
        servings=body.servings,
        pantry_items=sorted(pantry_items, key=lambda c: c.name.lower()),
        not_taken=not_taken,
        learned=history.weight_change,
    )
