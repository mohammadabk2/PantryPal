import uuid
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient, PantryItem, Recipe, RecipeRating, RecipeTag
from app.recipes.cook_recipe import PantryLot, Used, cook
from app.recipes.diet import leave_out, recipe_broken_restrictions
from app.recipes.language import get_language, pick
from app.recipes.pantry_match import Needed, PantryStock, match
from app.recipes.swaps import IngredientInfo, RecipeLine, suggest_swaps
from app.recipes.units import Unit
from app.recommendations.scoring import (
    Ratings,
    RecipeItem,
    feature_values,
    item_buy_cost,
    score,
    shopping_cost,
)
from app.recommendations.weights import (
    get_dietary_restrictions,
    get_feature_weights,
    get_ingredient_prices,
    get_tag_weights,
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


def _pantry_stock(db: Session, user_id: uuid.UUID) -> list[PantryStock]:
    """The user's pantry items that are linked to an ingredient, ready for pantry matching."""
    return [
        PantryStock(p.ingredient_id, p.quantity, Unit(p.unit), p.expiration_date)
        for p in db.scalars(
            select(PantryItem).where(PantryItem.user_id == user_id, PantryItem.ingredient_id.is_not(None))
        )
    ]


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
    recipes_with_ratings: Iterable[tuple[Recipe, Ratings]],
    stock: list[PantryStock],
    restrictions,
    tag_weights,
    feature_weights,
    prices: dict[uuid.UUID, tuple[Decimal, Unit]],
    lang: str,
    today: date,
    limit: int,
) -> list[RecipeRecommendation]:
    """Score each recipe for the user and return the best `limit`, highest score first.

    Pure: all the data is loaded by the caller. Recipes that don't fit the user's diet are
    dropped. Keep in step with the loading in recommend_recipes.
    """
    ranked = []
    for recipe, ratings in recipes_with_ratings:
        summary = _summary(recipe, lang, restrictions)
        if summary["broken_restrictions"]:
            continue  # recommendations only include recipes the user can actually make
        items = []
        for ri in recipe.ingredients:
            if leave_out(ri.ingredient.contains, ri.optional, restrictions):
                continue
            unit = Unit(ri.unit) if ri.unit else None
            m = match(Needed(ri.ingredient_id, ri.quantity, unit, ri.ingredient.is_staple), stock, today)
            price, price_unit = prices.get(ri.ingredient_id, (None, None))
            items.append(
                RecipeItem(
                    ri.quantity,
                    ri.optional,
                    m,
                    item_buy_cost(ri.quantity, unit, m, price, price_unit),
                )
            )
        values = feature_values(items, summary["tags"], ratings, tag_weights, today)
        result = score(values, feature_weights)
        ranked.append((result, summary, shopping_cost(items)))

    ranked.sort(key=lambda r: r[0].total, reverse=True)
    return [
        RecipeRecommendation(
            **summary,
            score=RecipeScore(total=result.total, contributions=result.contributions),
            estimated_cost=round(cost, 2),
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
    today = date.today()
    restrictions = get_dietary_restrictions(db, user.id)
    feature_weights = get_feature_weights(db, user.id)
    tag_weights = get_tag_weights(db, user.id)
    prices = get_ingredient_prices(db)
    stock = _pantry_stock(db, user.id)

    # Ratings for every recipe at once, rather than a query per recipe.
    averages = {
        recipe_id: (average, count)
        for recipe_id, average, count in db.execute(
            select(RecipeRating.recipe_id, func.avg(RecipeRating.rating), func.count()).group_by(
                RecipeRating.recipe_id
            )
        )
    }
    my_ratings = {
        recipe_id: rating
        for recipe_id, rating in db.execute(
            select(RecipeRating.recipe_id, RecipeRating.rating).where(RecipeRating.user_id == user.id)
        )
    }

    query = select(Recipe).options(selectinload(Recipe.ingredients), selectinload(Recipe.tags))

    def with_ratings(recipe: Recipe) -> tuple[Recipe, Ratings]:
        average, count = averages.get(recipe.id, (None, 0))
        return recipe, Ratings(
            average=float(average) if average is not None else None,
            count=count,
            mine=my_ratings.get(recipe.id),
        )

    return _rank(
        (with_ratings(r) for r in db.scalars(query)),
        stock,
        restrictions,
        tag_weights,
        feature_weights,
        prices,
        lang,
        today,
        limit,
    )


@router.get("/recipes/{recipe_id}", response_model=RecipeDetail)
def get_recipe(recipe_id: uuid.UUID, user: CurrentUser, db: DB, lang: Lang):
    recipe = _get_recipe(db, recipe_id)
    restrictions = get_dietary_restrictions(db, user.id)

    stock = _pantry_stock(db, user.id)
    ingredients = []
    for ri in recipe.ingredients:
        if leave_out(ri.ingredient.contains, ri.optional, restrictions):
            continue  # named in the recipe's leave_out instead
        unit = Unit(ri.unit) if ri.unit else None
        m = match(Needed(ri.ingredient_id, ri.quantity, unit, ri.ingredient.is_staple), stock, date.today())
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
        Query(description="The user's picks, as original:substitute slugs, e.g. egg:tofu"),
    ] = None,
):
    """Substitutes for the ingredients that break the user's diet. Changes nothing.

    The logic is in app/recipes/swaps.py; the rules in app/seed/data/ingredient_swaps.json.
    """
    recipe = _get_recipe(db, recipe_id)
    restrictions = get_dietary_restrictions(db, user.id)
    # Every ingredient, since any of them can be a substitute. Fine for hundreds of rows.
    by_slug = {i.slug: i for i in db.scalars(select(Ingredient))}
    infos = {
        slug: IngredientInfo(slug, frozenset(i.contains), Unit(i.default_unit)) for slug, i in by_slug.items()
    }
    lines = [
        RecipeLine(
            ri.ingredient.slug,
            frozenset(ri.ingredient.contains),
            ri.quantity,
            Unit(ri.unit) if ri.unit else None,
            ri.optional,
        )
        for ri in recipe.ingredients
    ]
    choices = dict(c.split(":", 1) for c in choose or [] if ":" in c)
    plan = suggest_swaps(lines, restrictions, infos, choices=choices)

    def read(i: Ingredient) -> IngredientRead:
        return IngredientRead(id=i.id, slug=i.slug, name=pick(i.name, lang), default_unit=i.default_unit)

    amounts = {line.slug: (line.quantity, line.unit) for line in lines}
    return RecipeSwaps(
        recipe_id=recipe.id,
        restrictions=sorted(restrictions, key=lambda r: r.value),
        ingredients=[
            IngredientSwapsRead(
                ingredient=read(by_slug[found.slug]),
                quantity=amounts[found.slug][0],
                unit=amounts[found.slug][1],
                breaks=sorted(found.breaks, key=lambda r: r.value),
                options=[
                    SwapOptionRead(
                        ingredient=read(by_slug[o.slug]),
                        quantity=o.quantity,
                        unit=o.unit,
                        note=pick(dict(o.note), lang) if o.note else None,
                    )
                    for o in found.options
                ],
            )
            for found in plan.ingredients
        ],
        fits_with_swaps=plan.fits_with_swaps,
        still_broken=sorted(plan.still_broken, key=lambda r: r.value),
    )


@router.put("/me/recipes/{recipe_id}/rating", response_model=RatingUpdate)
def rate_recipe(recipe_id: uuid.UUID, body: RatingUpdate, user: CurrentUser, db: DB):
    """Set the user's 1–5 rating of a recipe, replacing any earlier one."""
    if db.get(Recipe, recipe_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")
    stmt = insert(RecipeRating).values(user_id=user.id, recipe_id=recipe_id, rating=body.rating)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=[RecipeRating.user_id, RecipeRating.recipe_id],
            set_={"rating": stmt.excluded.rating, "updated_at": func.now()},
        )
    )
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

    Uses the same ingredients the recipe page shows (left-out optional ones aren't taken).
    Whatever the pantry is short of is skipped; see app/recipes/cook_recipe.py.
    """
    recipe = _get_recipe(db, recipe_id)
    restrictions = get_dietary_restrictions(db, user.id)
    ingredients = [
        Used(ri.ingredient_id, ri.quantity, Unit(ri.unit) if ri.unit else None)
        for ri in recipe.ingredients
        if not leave_out(ri.ingredient.contains, ri.optional, restrictions)
    ]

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
        [PantryLot(p.id, p.ingredient_id, p.quantity, Unit(p.unit), p.expiration_date) for p in items.values()],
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

    by_id = {ri.ingredient_id: ri.ingredient for ri in recipe.ingredients}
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
    )
