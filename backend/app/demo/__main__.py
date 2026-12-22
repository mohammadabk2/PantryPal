"""Demo of feature-weight learning: a made-up user cooks N recipes and their weights change.

    python -m app.demo                       # 10 cooks by someone who cooks from what's at home
    python -m app.demo --persona expiring --cooks 15
    python -m app.demo --pdf ~/demo.pdf      # where to write the report (default: docs/reports/)

It uses the dev database (backend/app/.env) and only touches the demo user, demo@example.com,
which it creates the first time (password: demo-pantrypal). Each run starts that user afresh:
their pantry, ratings, cook history and learned weights are cleared first.

Each round, the pantry is restocked and a different group of foods is about to expire (as if
days go by). The persona picks the recipe that suits them best, and the script presses
"I made this recipe" through the real endpoint code, so learning runs exactly as in the app.
At the end it shows tomorrow's recommendations with the default weights and with the learned
ones, and writes the same as a PDF report with a chart per factor (see report.py; needs
matplotlib from requirements-dev.txt). Log in as the demo user afterwards to see the same in
Settings and on the Recipes page.
"""

import argparse
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.database import SessionLocal
from app.demo.report import Report, Round, write_pdf
from app.models import (
    CookHistory,
    Feature,
    Ingredient,
    PantryItem,
    Recipe,
    RecipeRating,
    User,
    UserFeatureWeight,
)
from app.recommendations.features import NO_RATINGS, fits_diet, recipe_items, recipe_values
from app.recommendations.scoring import score
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS, FEATURE_WEIGHT_MAX
from app.recommendations.weights import get_feature_weights, get_ratings, load_user_context
from app.routers.recipes import _rank, cook_recipe
from app.schemas.recipe import CookRequest
from app.security import hash_password

# Reports go to the repo's docs/reports/ by default, wherever the command is run from.
REPORTS = Path(__file__).resolve().parents[3] / "docs" / "reports"

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo-pantrypal"

# Always in the pantry, far from expiring: everything for a few everyday recipes (spaghetti
# pomodoro, mujadara, hummus), so there's always an easy choice that needs no shopping.
BASE = ["spaghetti", "garlic", "canned_tomatoes", "basil", "parmesan", "brown_lentils", "onion", "white_rice",
        "cumin", "canned_chickpeas", "tahini", "lemon", "paprika"]
# Each round, one group expires tomorrow, in turn. Their recipes need a thing or two bought, so
# using them up is a real choice: buy a little, or let food go to waste.
EXPIRING_GROUPS = [
    ["egg", "milk"],  # cheese omelette, banana bread, ...
    ["tomato", "cucumber"],  # chopped salad, greek salad
    ["red_lentils", "carrot"],  # red lentil soup
    ["banana", "plain_yogurt"],  # overnight oats, banana bread
    ["avocado", "lime"],  # guacamole, black bean tacos
    ["zucchini", "potato"],  # chicken soup
]
VARIETY = 0.05
# A generous amount of each, by unit, so one cook doesn't empty the pantry.
AMOUNT = {"pcs": Decimal(12), "g": Decimal(1000), "ml": Decimal(2000)}

# How each persona picks: the recipe with the highest key wins, less VARIETY for each time it was
# already cooked (people don't eat the same dish every day). Ties go to the better-scored one.
# "pantry" goes against the defaults (which favour expiring food), so it shows the biggest change.
# "expiring" agrees with the defaults: its weights rise, but the top recipes barely move.
PERSONAS: dict[str, tuple[str, Callable[[dict[Feature, float]], float]]] = {
    "pantry": ("cooks from what's at home, even when food is about to expire",
               lambda v: v[Feature.PANTRY]),
    "expiring": ("hates wasting food and cooks whatever uses up the most of it",
                 lambda v: v[Feature.EXPIRING]),
}

SHORT = {Feature.PANTRY: "pantry", Feature.EXPIRING: "expiring", Feature.LIKES: "likes",
         Feature.RATING: "rating", Feature.MISSING: "missing", Feature.COST: "cost"}


def demo_user(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        user = User(email=DEMO_EMAIL, password_hash=hash_password(DEMO_PASSWORD), display_name="Demo")
        db.add(user)
        db.flush()
    return user


def start_afresh(db: Session, user: User) -> None:
    for model in (PantryItem, RecipeRating, CookHistory, UserFeatureWeight):
        db.execute(delete(model).where(model.user_id == user.id))
    db.commit()


def restock(db: Session, user: User, ingredients: dict[str, Ingredient], expiring: list[str], today: date) -> None:
    """Replace the pantry: the base foods keep for weeks, the `expiring` group expires tomorrow."""
    db.execute(delete(PantryItem).where(PantryItem.user_id == user.id))
    for slug, days in [(s, 20) for s in BASE] + [(s, 1) for s in expiring]:
        ingredient = ingredients[slug]
        db.add(PantryItem(
            user_id=user.id, name=slug, quantity=AMOUNT.get(ingredient.default_unit, Decimal(12)),
            unit=ingredient.default_unit, expiration_date=today + timedelta(days=days),
            ingredient_id=ingredient.id,
        ))
    db.commit()


def pick(db: Session, user: User, recipes: list[Recipe], key, cooked: Counter, today: date) -> Recipe:
    ctx = load_user_context(db, user.id, today)
    ratings = get_ratings(db, user.id)
    weights = get_feature_weights(db, user.id)

    def rank(recipe: Recipe):
        values = recipe_values(recipe, recipe_items(recipe, ctx), ratings.get(recipe.id, NO_RATINGS), ctx)
        return key(values) - VARIETY * cooked[recipe.id], score(values, weights).total

    return max((r for r in recipes if fits_diet(r, ctx.restrictions)), key=rank)


def weights_line(weights: dict[Feature, float]) -> str:
    parts = []
    for feature in Feature:
        diff = weights[feature] - DEFAULT_FEATURE_WEIGHTS[feature]
        arrow = "↑" if diff >= 0.05 else "↓" if diff <= -0.05 else " "
        parts.append(f"{SHORT[feature]} {weights[feature]:4.2f}{arrow}")
    return "  ".join(parts)


def top(db: Session, user: User, recipes: list[Recipe], weights, today: date, n: int = 5) -> list[str]:
    ranked = _rank(recipes, get_ratings(db, user.id), load_user_context(db, user.id, today), weights, "en", n)
    return [r.slug for r in ranked]


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate cooks to show feature-weight learning.")
    parser.add_argument("--persona", choices=PERSONAS, default="pantry")
    parser.add_argument("--cooks", type=int, default=10)
    parser.add_argument("--pdf", type=Path, help="where to write the report "
                        "(default: docs/reports/feature_weight_learning_<persona>.pdf)")
    args = parser.parse_args()
    if args.cooks < 1:
        parser.error("--cooks must be at least 1")
    if args.pdf is None:
        REPORTS.mkdir(parents=True, exist_ok=True)
        args.pdf = REPORTS / f"feature_weight_learning_{args.persona}.pdf"
    description, key = PERSONAS[args.persona]
    today = date.today()

    with SessionLocal() as db:
        ingredients = {i.slug: i for i in db.scalars(select(Ingredient))}
        missing = [s for s in BASE + sum(EXPIRING_GROUPS, []) if s not in ingredients]
        if missing:
            raise SystemExit(f"Seed the database first (python -m app.seed). Missing: {', '.join(missing)}")
        recipes = list(db.scalars(select(Recipe).options(selectinload(Recipe.ingredients), selectinload(Recipe.tags))))

        user = demo_user(db)
        start_afresh(db, user)
        print(f"Demo user {DEMO_EMAIL} (password {DEMO_PASSWORD}), persona '{args.persona}': {description}.\n")
        print(f"{'start':>8}  {'':24}  {weights_line(DEFAULT_FEATURE_WEIGHTS)}")
        as_json = lambda weights: {f.value: w for f, w in weights.items()}  # noqa: E731
        rounds = [Round(0, None, [], as_json(DEFAULT_FEATURE_WEIGHTS))]

        cooked: Counter = Counter()
        for n in range(args.cooks):
            expiring = EXPIRING_GROUPS[n % len(EXPIRING_GROUPS)]
            restock(db, user, ingredients, expiring, today)
            recipe = pick(db, user, recipes, key, cooked, today)
            cooked[recipe.id] += 1
            cook_recipe(recipe.id, CookRequest(servings=1), user, db, "en")  # "I made this recipe"
            weights = get_feature_weights(db, user.id)
            rounds.append(Round(n + 1, recipe.slug, expiring, as_json(weights)))
            print(f"{'cook ' + str(n + 1):>8}  {recipe.slug:24}  {weights_line(weights)}")

        # Tomorrow: the next group is about to expire. What would each set of weights suggest?
        tomorrow = EXPIRING_GROUPS[args.cooks % len(EXPIRING_GROUPS)]
        restock(db, user, ingredients, tomorrow, today)
        before = top(db, user, recipes, DEFAULT_FEATURE_WEIGHTS, today)
        after = top(db, user, recipes, get_feature_weights(db, user.id), today)
        print(f"\nTomorrow, with {', '.join(tomorrow)} about to expire:")
        print(f"  {'default weights':28}learned weights")
        for i, (b, a) in enumerate(zip(before, after), 1):
            print(f"  {i}. {b:25}{a}")
        if before == after:
            print("  (Same top 5: the default weights already suit this persona.)")

        write_pdf(args.pdf, Report(
            persona=args.persona, description=description, email=DEMO_EMAIL, password=DEMO_PASSWORD,
            defaults=as_json(DEFAULT_FEATURE_WEIGHTS), max_weight=FEATURE_WEIGHT_MAX, rounds=rounds,
            tomorrow_expiring=tomorrow, top_default=before, top_learned=after,
        ))
        print(f"\nReport written to {args.pdf.resolve()}")
        print("Log in as the demo user to see this in Settings and on the Recipes page.")


if __name__ == "__main__":
    main()
