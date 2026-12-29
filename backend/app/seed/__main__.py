import json
import sys
from pathlib import Path

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import Ingredient, IngredientPrice, Recipe, RecipeIngredient, RecipeTag
from app.recommendations.tags import SUGGESTED_TAGS
from app.seed.schema import IngredientPriceSeed, IngredientSeed, IngredientSwapsSeed, RecipeSeed

DATA = Path(__file__).resolve().parent / "data"


def load(file: str, model):
    try:
        return TypeAdapter(list[model]).validate_python(json.loads((DATA / file).read_text(encoding="utf-8")))
    except ValidationError as e:
        sys.exit(f"{file} is invalid:\n{e}")


def seed_ingredients(db: Session, seeds: list[IngredientSeed]) -> dict[str, Ingredient]:
    existing = {i.slug: i for i in db.scalars(select(Ingredient))}
    for seed in seeds:
        ingredient = existing.get(seed.slug)
        if ingredient is None:
            ingredient = existing[seed.slug] = Ingredient(slug=seed.slug)
            db.add(ingredient)
        ingredient.name = seed.name
        ingredient.default_unit = seed.default_unit.value
        ingredient.piece_grams = seed.piece_grams
        ingredient.tsp_grams = seed.tsp_grams
        ingredient.shelf_life_days = seed.shelf_life_days
        ingredient.weekly_use = seed.weekly_use
        ingredient.contains = [c.value for c in seed.contains]
        ingredient.is_staple = seed.is_staple
    db.flush()
    return existing


def seed_ingredient_prices(
    db: Session, seeds: list[IngredientPriceSeed], ingredients: dict[str, Ingredient]
) -> None:
    existing = {p.ingredient_id: p for p in db.scalars(select(IngredientPrice))}
    for seed in seeds:
        ingredient_id = ingredients[seed.ingredient].id
        price = existing.get(ingredient_id)
        if price is None:
            price = IngredientPrice(ingredient_id=ingredient_id)
            db.add(price)
        price.price = seed.price
        price.unit = seed.unit.value
        price.source = "curated"
    db.flush()


def seed_recipes(db: Session, seeds: list[RecipeSeed], ingredients: dict[str, Ingredient]) -> None:
    existing = {r.slug: r for r in db.scalars(select(Recipe))}
    for seed in seeds:
        recipe = existing.get(seed.slug)
        if recipe is None:
            recipe = Recipe(slug=seed.slug, source="pantrypal")
            db.add(recipe)
        else:
            # Replace the ingredient list and tags. Delete first, so re-adding the same
            # (recipe, ingredient) pair doesn't collide with the old row.
            db.execute(delete(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id))
            db.execute(delete(RecipeTag).where(RecipeTag.recipe_id == recipe.id))
            db.expire(recipe, ["ingredients", "tags"])
        recipe.title = seed.title
        recipe.steps = seed.steps
        recipe.servings = seed.servings
        recipe.total_minutes = seed.total_minutes
        recipe.image_url = seed.image_url
        db.flush()  # gives a new recipe its id
        for position, item in enumerate(seed.ingredients):
            db.add(
                RecipeIngredient(
                    recipe_id=recipe.id,
                    ingredient_id=ingredients[item.slug].id,
                    position=position,
                    quantity=item.quantity,
                    unit=item.unit.value if item.unit else None,
                    optional=item.optional,
                    note=item.note,
                )
            )
        for tag in dict.fromkeys(seed.tags):
            db.add(RecipeTag(recipe_id=recipe.id, tag=tag))
        db.flush()


def main() -> None:
    ingredient_seeds = load("ingredients.json", IngredientSeed)
    recipe_seeds = load("recipes.json", RecipeSeed)
    price_seeds = load("ingredient_prices.json", IngredientPriceSeed)
    # Not stored in the database: app/recipes/swaps.py reads the file. Checked here so a typo
    # fails now, not when a user opens a recipe.
    swap_seeds = load("ingredient_swaps.json", IngredientSwapsSeed)

    # Cross-file checks, before touching the database.
    problems = []
    known = {i.slug for i in ingredient_seeds}
    for dup in {s for s in known if [i.slug for i in ingredient_seeds].count(s) > 1}:
        problems.append(f"ingredient slug used twice: {dup}")
    recipe_slugs = [r.slug for r in recipe_seeds]
    for dup in {s for s in recipe_slugs if recipe_slugs.count(s) > 1}:
        problems.append(f"recipe slug used twice: {dup}")
    for r in recipe_seeds:
        for item in r.ingredients:
            if item.slug not in known:
                problems.append(f"{r.slug}: unknown ingredient {item.slug!r}")
    priced = [p.ingredient for p in price_seeds]
    for dup in {s for s in priced if priced.count(s) > 1}:
        problems.append(f"ingredient_prices.json: {dup} priced twice")
    for slug in priced:
        if slug not in known:
            problems.append(f"ingredient_prices.json: unknown ingredient {slug!r}")
    swapped = [s.ingredient for s in swap_seeds]
    for dup in {s for s in swapped if swapped.count(s) > 1}:
        problems.append(f"ingredient_swaps.json: {dup} listed twice")
    for entry in swap_seeds:
        for slug in [entry.ingredient, *(s.with_ for s in entry.swaps)]:
            if slug not in known:
                problems.append(f"ingredient_swaps.json: unknown ingredient {slug!r}")
    if problems:
        sys.exit("Seed files have problems:\n  " + "\n  ".join(sorted(problems)))

    with SessionLocal() as db:
        ingredients = seed_ingredients(db, ingredient_seeds)
        seed_ingredient_prices(db, price_seeds, ingredients)
        seed_recipes(db, recipe_seeds, ingredients)
        db.commit()

    suggested = {t for tags in SUGGESTED_TAGS.values() for t in tags}
    used = {t for r in recipe_seeds for t in r.tags}
    print(
        f"Seeded {len(ingredient_seeds)} ingredients, {len(price_seeds)} prices "
        f"and {len(recipe_seeds)} recipes."
    )
    if suggested - used:
        print("Suggested tags no recipe uses yet:", ", ".join(sorted(suggested - used)))
    if used - suggested:
        print("Recipe tags users can't pick at signup:", ", ".join(sorted(used - suggested)))


if __name__ == "__main__":
    main()
