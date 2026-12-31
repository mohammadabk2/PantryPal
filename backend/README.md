# PantryPal Backend

FastAPI server for PantryPal.

## Project layout

Inside `backend/`:

| Directory | What it holds |
| --------- | ------------- |
| `app/` | The FastAPI application (see below) |
| `migrations/` | Alembic database migrations; `versions/` has one file per schema change |
| `tests/` | The pytest suite (`conftest.py` plus `test_*.py`) |
| `utils/` | Standalone scripts, not part of the served app (`scraping_bot/` collects supermarket prices) |

Inside `app/`:

| Path | What it holds |
| ---- | ------------- |
| `main.py` | Builds the FastAPI app and wires up the routers |
| `config.py` | Settings loaded from `app/.env` |
| `database.py` | The SQLAlchemy engine/session and the `get_db` dependency |
| `dependencies.py` | Shared request dependencies, e.g. the logged-in user |
| `security.py` | Password hashing and JWT login tokens |
| `models/` | SQLAlchemy models — the database tables |
| `schemas/` | Pydantic models — the request and response shapes |
| `routers/` | API endpoints, one module per area (auth, recipes, pantry, ...) |
| `recipes/` | Recipe and pantry logic: diet checks, pantry matching, units, swaps, cooking |
| `recommendations/` | The recipe recommender: scoring, weights, tuning, tags, and learning the weights from cooks |
| `demo/` | `python -m app.demo`: simulates a user cooking and writes a PDF report of the learning (see `demo/README.md`) |
| `seed/` | Loads ingredients and recipes from `seed/data/*.json` |
| `prices/` | Loads supermarket prices, links products to ingredients and prices each ingredient |

## Setup

Run these from the `backend/` folder:

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create your environment file
cp app/.env.example app/.env
```

## Environment variables

Settings are loaded from `app/.env` (see `app/config.py`). A real environment variable with the same name overrides the value in the file.

| Variable       | Description                                        | Example                 |
| -------------- | -------------------------------------------------- | ----------------------- |
| `APP_NAME`     | Name shown in the API docs and root response       | `PantryPal`             |
| `CORS_ORIGINS` | Comma-separated list of allowed frontend origins   | `http://localhost:5173` |
| `DATABASE_URL` | SQLAlchemy URL for the Postgres database (start it with `docker compose up -d` from the repo root) | `postgresql+psycopg://pantrypal:pantrypal@localhost:5432/pantrypal` |
| `JWT_SECRET_KEY` | Secret that signs login tokens (32+ characters). Generate one with `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Changing it logs everyone out | — |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Optional. How long a login lasts (default `1440`, one day) | `1440` |

Every variable is required unless marked optional. If one is missing, the server refuses to start and the error names it.

## Database

Models live in `app/models/`; migrations live in `migrations/versions/`. With the database running (see [Docker](#docker)) and the virtual environment active:

```bash
alembic upgrade head    # create/update all tables (run after every pull)
```

Load the recipes and ingredients (safe to run again; it updates them from `app/seed/data/`). Run it after a pull that changes the seed data too: without the ingredients' shelf lives, fresh food gets no estimated dates.

```bash
python -m app.seed
```

To do both steps at once (it uses `.venv` itself, so no need to activate it), from the repo root:

```bash
bash scripts/db/update.sh
```

Download today's supermarket prices with the [scraping bot](utils/scraping_bot/README.md) and load them (run it again to update them). Until you do, every recipe that needs shopping shows its cost as N/A:

```bash
pip install -r utils/scraping_bot/requirements.txt    # once
python -m app.prices --download
```

To load a file the bot already wrote: `python -m app.prices ../dumps/merged_items.json`. A file from before the bot saved package sizes has none, so download again instead. How prices are worked out: [docs/features/prices.md](../docs/features/prices.md).

This also links each product to the ingredient it is, so run `python -m app.seed` first. The links come from rules on the product's name in `app/prices/ingredient_rules.json`. To fix a wrong or missing link, change the rules and run `python -m app.prices` without a file.

**`relation "ingredient_prices" does not exist` when upgrading:** your database got the products tables before the migration that creates `ingredient_prices` was added ahead of them, so that one was skipped. Only if `alembic current` shows `a9d3f6b1c8e4`, run the skipped migration and then the rest:

```bash
alembic stamp e5f1a3b7c902
alembic upgrade f7b2c8d4a1e3
alembic stamp a9d3f6b1c8e4
alembic upgrade head
```

After changing a model:

```bash
alembic revision --autogenerate -m "what changed"    # check the generated file before committing
alembic upgrade head
```

If `upgrade` fails with `relation "users" already exists`, your database is from before Alembic. Reset it (this deletes local data), from the repo root:

```bash
docker compose down -v && docker compose up -d
```

## Running the server

To start the database, backend and frontend together, run `bash scripts/start.sh` from the repo root (see [scripts](../scripts/README.md)).

To start only the backend, from `backend/` with the virtual environment active:

```bash
uvicorn app.main:app --reload --port 8000
```

- API: http://localhost:8000

`--reload` restarts the server whenever you save a file. Leave it off in production.

## Docker

***in root run***

- Turn on Docker
```bash
sudo docker compose up -d
```

- Turn off Docker
```bash
sudo docker compose down
```

## Endpoints

| Method | Path          | Description            |
| ------ | ------------- | ---------------------- |
| GET    | `/`           | Checks the API is up   |
| GET    | `/api/health` | Checks the API and database connection |
| GET    | `/api/products/{barcode}` | Looks up the barcode in the logged-in user's pantry (frontend fallback) |
| POST   | `/api/auth/register` | Create an account |
| POST   | `/api/auth/login` | Log in, get a token |
| GET    | `/api/auth/me` | The logged-in user |
| GET    | `/api/preferences/options` | Allowed dietary restrictions, suggested tags, and each factor's default weight and allowed range |
| GET    | `/api/me/preferences` | The user's restrictions, tag weights and factor weights |
| PUT    | `/api/me/preferences/dietary-restrictions` | Replace the restriction list, `{"restrictions": [...]}`|
| PUT    | `/api/me/preferences/tags/{tag}` | Set how much the user likes a tag, `{"weight": -1 to 1}`|
| DELETE | `/api/me/preferences/tags/{tag}` | Remove a tag opinion |
| PUT    | `/api/me/preferences/feature-weights/{feature}` | Set one factor's weight by hand, `{"weight": 0.1 to 3}`. Learning carries on from it |
| DELETE | `/api/me/preferences/feature-weights/{feature}` | Reset one factor's weight to its default |
| DELETE | `/api/me/preferences/feature-weights` | Reset all learned factor weights to defaults |
| DELETE | `/api/me/preferences/tastes` | Reset tastes: removes every tag opinion and learned factor weight. Keeps restrictions and ratings |
| POST   | `/api/me/pantry-items` | Add a pantry item, or increase the quantity of a matching item (same name, unit, expiration date and, for fresh food, estimated spoil date) |
| GET    | `/api/me/pantry-items` | List the logged-in user's pantry items, with their estimated dates and `review` tag |
| PATCH  | `/api/me/pantry-items/{item_id}` | Partially update a pantry item. Also updates its estimated dates |
| POST   | `/api/me/pantry-items/{item_id}/prolong` | Keep an item with an estimated date longer, `{"days": 1 to 365}`: counted from today, or from `clear_by` if that is later. Returns the item; 409 if it has no estimated date |
| DELETE | `/api/me/pantry-items/{item_id}` | Delete a pantry item (also the "yes, it's gone" answer for a tagged one) |
| GET    | `/api/ingredients?q=egg` | Search ingredients by name in any language (for autocomplete) |
| GET    | `/api/recipes` | List recipes. Filters: `tag=` (repeatable, all must match), `fits_diet=false` (include recipes that don't fit the user's diet, hidden by default) |
| GET    | `/api/recipes/recommendations` | Recipes that fit the user's diet, ranked by their personalized score (highest first). `limit=` caps how many (default 20, 1–100) |
| GET    | `/api/recipes/{recipe_id}` | A recipe with steps, ratings, and each ingredient compared with the user's pantry |
| GET    | `/api/recipes/{recipe_id}/swaps` | Substitutes for the ingredients that break the user's diet (changes nothing). `choose=` (repeatable) re-checks the user's picks as `original:substitute` slugs, e.g. `egg:tofu` (`egg:egg` keeps the egg). Each substitute also shows if the pantry has it |
| PUT    | `/api/me/recipes/{recipe_id}/rating` | Rate a recipe, `{"rating": 1 to 5}`. 1 or 2 stars also undoes what the latest cook of it taught |
| DELETE | `/api/me/recipes/{recipe_id}/rating` | Remove the user's rating |
| POST   | `/api/me/recipes/{recipe_id}/cook` | "I made this": take the recipe's ingredients for the given servings out of the pantry; returns what was taken and what the pantry was short of. Also records the cook and learns the user's factor weights from it (`learned`). Optional `{"swaps": {"egg": "tofu"}}`: the diet swaps used |
| GET    | `/api/me/recipes/{recipe_id}/missing` | Preview what the pantry lacks for a recipe, without adding anything. Optional `servings=` (default the recipe's own) and `choose=` (diet swaps, as for `/swaps`) |
| GET    | `/api/me/shopping-list-items` | List the shopping list: items still to buy first, then bought ones |
| POST   | `/api/me/shopping-list-items` | Add an item, merging into a matching item already on the list (not yet bought) |
| POST   | `/api/me/shopping-list-items/from-recipe/{recipe_id}` | Add what the pantry is missing for a recipe. All optional: `{"servings": 6}` sets the servings; `{"ingredient_ids": [...]}` limits which are added. `{"swaps": {"egg": "tofu"}}` gives the user's diet swaps (default: the first substitute) |
| POST   | `/api/me/shopping-list-items/purchase` | Mark ticked-off items as bought, `{"item_ids": [...], "add_to_pantry": true}`. Bought items also go into the pantry |
| PATCH  | `/api/me/shopping-list-items/{item_id}` | Partially update an item (`purchased` only ticks it; use `/purchase` to also fill the pantry) |
| DELETE | `/api/me/shopping-list-items/{item_id}` | Delete an item |
| DELETE | `/api/me/shopping-list-items/purchased` | Remove every item already bought |

Pantry item endpoints require `Authorization: Bearer <token>` and only access items belonging to the logged-in user. For `PATCH`, omitted fields remain unchanged; `expiration_date`, `barcode` and `ingredient_id` can be set to `null` to clear them. `unit` is one of `g`, `kg`, `ml`, `l`, `tsp`, `tbsp`, `cup`, `pcs`. Only pantry items with an `ingredient_id` count when recipes are compared with the pantry.

Fresh food (milk, eggs, vegetables, meat, ...) linked to an ingredient and added without an `expiration_date`, here or by `/purchase`, gets estimated dates. Every pantry item in a response has these read-only fields, `null` when there is no estimate:

| Field | Meaning |
| ----- | ------- |
| `spoils_on` | The last day it's probably still good |
| `clear_by` | The day it's probably gone, spoiled or used up |
| `review` | `null` until `clear_by` has passed, then `expired` or `finished`. The item doesn't count in recipes until the user keeps it (`/prolong`) or deletes it |

With `PATCH`, setting an `expiration_date` or unlinking the ingredient removes the estimate, and changing the quantity or unit works out `clear_by` again. See [docs/features/shelf-life.md](../docs/features/shelf-life.md).

Ingredient and recipe endpoints also require login. They return text in the user's preferred language; add `?lang=en|he|ar` to choose another. In a recipe, each ingredient's `status` is `have`, `not_enough` (with `missing_quantity`), `unknown` (in the pantry, but the amounts can't be compared: e.g. grams against pieces for an ingredient with no known piece weight), `missing`, or `staple` (salt, oil and other basics, assumed available). Expired pantry items don't count. `expires_on` is the soonest date among the matching pantry items, and `expires_on_estimated` is `true` when that date is an estimate rather than one the user entered. `leave_out` names optional ingredients removed from the recipe because the user is nut-, gluten- or dairy-free.

`/api/recipes/recommendations` ranks recipes by the sum of six factors (pantry, expiring, likes, rating, missing, cost) times the user's weights; see `app/recommendations/scoring.py`. Each result carries a `score` object with the `total` and a `contributions` map showing what each factor added (negative if it lowered the score), so the frontend can explain why a recipe was suggested. The cost factor uses each ingredient's median supermarket price. Each result also carries `estimated_cost`: the ILS to buy what the pantry is missing, `0` if there is nothing to buy, or `null` if any of it has no known price (shown as N/A). The factor weights start at defaults and are learned from what the user cooks; see [docs/features/scoring.md](../docs/features/scoring.md#learning-the-weights).

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The API tests use a separate database, `pantrypal_test`, because they empty its tables. Docker creates it together with `pantrypal` when the database volume is new (see `docker/postgres-init/`). Set it up once, from the repo root:

```bash
cp backend/.env.test.example backend/.env.test
# Only if your database volume existed before the test database was added:
docker exec pantrypal-db createdb -U pantrypal pantrypal_test
```

You don't run migrations on it yourself: the tests run `alembic upgrade head` on it at the start, so its tables always match the current branch. `backend/.env.test` is git-ignored. Its `DATABASE_URL` must name a database ending in `_test`, or the API tests refuse to run. Variables set in the shell override the file.

