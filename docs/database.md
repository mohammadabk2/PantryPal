# Database

PostgreSQL 17, using SQLAlchemy models (`backend/app/models/`) and Alembic migrations
(`backend/migrations/versions/`). For setup, migrations and seeding, see the
[backend README](../backend/README.md#database).

## Tables

```mermaid
erDiagram
    users ||--o{ pantry_items : has
    users ||--o{ user_dietary_restrictions : has
    users ||--o{ user_tag_weights : has
    users ||--o{ user_feature_weights : has
    users ||--o{ recipe_ratings : gives
    users ||--o{ shopping_list_items : has
    recipes ||--o{ recipe_ratings : receives
    recipes ||--o{ recipe_ingredients : uses
    recipes ||--o{ recipe_tags : has
    ingredients ||--o{ recipe_ingredients : "used in"
    ingredients |o--o{ pantry_items : "linked to"
    ingredients |o--o{ shopping_list_items : "linked to"
    ingredients ||--o| ingredient_prices : "priced at"

    users {
        uuid id PK
        string email UK
        string password_hash
        string display_name
        string preferred_language
        bool is_active
    }
    pantry_items {
        uuid id PK
        uuid user_id FK
        uuid ingredient_id FK "nullable"
        string name
        numeric quantity
        string unit
        date expiration_date "nullable"
        string barcode "nullable"
    }
    ingredients {
        uuid id PK
        string slug UK
        jsonb name
        string default_unit
        string_array contains
        bool is_staple
    }
    ingredient_prices {
        uuid ingredient_id PK,FK
        numeric price
        string unit
        string source
    }
    recipes {
        uuid id PK
        string slug UK
        jsonb title
        jsonb steps
        int servings
        int total_minutes
        string image_url "nullable"
        string source
    }
    recipe_ingredients {
        uuid recipe_id PK,FK
        uuid ingredient_id PK,FK
        int position
        numeric quantity "nullable"
        string unit "nullable"
        bool optional
        jsonb note "nullable"
    }
    recipe_tags {
        uuid recipe_id PK,FK
        string tag PK
    }
    recipe_ratings {
        uuid user_id PK,FK
        uuid recipe_id PK,FK
        int rating
    }
    user_dietary_restrictions {
        uuid user_id PK,FK
        string restriction PK
    }
    user_tag_weights {
        uuid user_id PK,FK
        string tag PK
        float weight
    }
    user_feature_weights {
        uuid user_id PK,FK
        string feature PK
        float weight
    }
    shopping_list_items {
        uuid id PK
        uuid user_id FK
        uuid ingredient_id FK "nullable"
        string name
        numeric quantity "nullable"
        string unit "nullable"
        bool purchased
        timestamp purchased_at "nullable"
    }
```

Most tables also have `created_at` and/or `updated_at`.

## What each table is for

| Table | Holds |
|---|---|
| `users` | Accounts. Emails are stored lowercase. |
| `pantry_items` | What a user has at home. Linking to an ingredient is optional, but recipe matching only sees linked items. |
| `ingredients` | Standard ingredients that recipes use, and substitutes for them (102 seeded). |
| `ingredient_prices` | One representative price per ingredient (ILS per unit), for the recommender's cost factor. Curated seed (45 seeded); an ingredient with no row just has no price. |
| `recipes` | Recipes (29 seeded, 3 of them vegan versions of other recipes). `source` is `pantrypal` for our seed file. |
| `recipe_ingredients` | A recipe's ingredient list, in `position` order. |
| `recipe_tags` | Tags such as `italian` or `quick`. |
| `recipe_ratings` | A user's 1–5 star rating of a recipe. |
| `user_dietary_restrictions` | A user's diets (vegan, halal, nut-free, ...). |
| `user_tag_weights` | How much a user likes a tag, −1 to 1. |
| `user_feature_weights` | A user's own scoring weights, only where they differ from the default (see [scoring.md](scoring.md)). |
| `shopping_list_items` | A user's shopping list. Quantity and unit are both set or both null ("bread", any amount). Lines of the same ingredient are merged in code, not by a unique index, because lines in units that can't be compared stay separate (see [shopping-list.md](shopping-list.md)). |

## Design choices

- **UUID ids**, so URLs don't reveal how many users or items exist.
- **Translated text is JSONB** (`{"en": "Egg", "he": "ביצה", "ar": "بيضة"}`). `en` is always
  present and is the fallback. Adding a language needs no migration.
- **Allowed values are checked in code, not the database:** units, diets, features and
  `contains` values are Python enums (`Unit`, `DietaryRestriction`, `Feature`, `Contains`).
  Adding one needs no migration, only a translation in each client language.
- **Units:** `g`, `kg`, `ml`, `l`, `tsp`, `tbsp`, `cup`, `pcs`. Mass, volume and count can't be
  compared with each other (`backend/app/recipes/units.py`).
- **Slugs** on ingredients and recipes let the seed run again and update rows instead of
  duplicating them.
- **One pantry row per item:** a unique index on (user, lowercase name, unit, expiration date).
  Adding the same item again increases its quantity. Two items with no expiration date count as the same.
- **Diet fit is worked out from ingredients** (`ingredients.contains`), not stored on recipes.
  See [scoring.md](scoring.md#before-scoring-diet).
- **Ingredient swaps aren't a table:** the rules are a seed file
  (`app/seed/data/ingredient_swaps.json`) that the backend reads, and which diets a substitute
  fits comes from its `contains`, like recipes. See [swaps.md](swaps.md).

## Deleting

| When this is deleted | Then |
|---|---|
| a user | all their rows go too (cascade), including their shopping list |
| a recipe | its ingredients, tags and ratings go too |
| an ingredient | blocked if a recipe uses it; pantry items and shopping list items linked to it are unlinked, not deleted |

Pantry items are also deleted when "I made this recipe" uses them up, since `quantity` must be
above 0 (see [cooking.md](cooking.md)).

## Test database

The API tests use a separate database, `pantrypal_test`, on the same PostgreSQL server.
Docker creates it with the dev database when the volume is new (`docker/postgres-init/`).

- **Same tables as dev:** the tests run `alembic upgrade head` on it before they start.
- **Never the dev data:** the tests refuse to run if the database name doesn't end in `_test`.
- **Empty for every test:** each test runs in a transaction that is rolled back at the end.
- **No seed data:** each test adds the rows it needs.

Setup and running: [backend README](../backend/README.md#tests).

## Not here yet

Per-product and per-store prices (B4) will add tables here. For now the cost factor uses a single
curated price per ingredient (`ingredient_prices`, seeded from `app/seed/data/ingredient_prices.json`),
not scraped product prices.
