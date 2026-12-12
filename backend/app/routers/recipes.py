import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient, PantryItem, Recipe, RecipeRating, RecipeTag
from app.recipes.diet import leave_out, recipe_broken_restrictions
from app.recipes.language import get_language, pick
from app.recipes.pantry_match import Needed, PantryStock, match
from app.recipes.swaps import IngredientInfo, RecipeLine, suggest_swaps
from app.recipes.units import Unit
from app.recommendations.weights import get_dietary_restrictions
from app.schemas.recipe import (
    IngredientSwapsRead,
    IngredientRead,
    RatingUpdate,
    RecipeDetail,
    RecipeIngredientRead,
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


@router.get("/recipes/{recipe_id}", response_model=RecipeDetail)
def get_recipe(recipe_id: uuid.UUID, user: CurrentUser, db: DB, lang: Lang):
    recipe = _get_recipe(db, recipe_id)
    restrictions = get_dietary_restrictions(db, user.id)

    stock = [
        PantryStock(p.ingredient_id, p.quantity, Unit(p.unit), p.expiration_date)
        for p in db.scalars(
            select(PantryItem).where(PantryItem.user_id == user.id, PantryItem.ingredient_id.is_not(None))
        )
    ]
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
