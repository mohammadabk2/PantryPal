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
    users ||--o{ cook_history : cooks
    recipes ||--o{ cook_history : "cooked in"
    recipes ||--o{ recipe_ratings : receives
    recipes ||--o{ recipe_ingredients : uses
    recipes ||--o{ recipe_tags : has
    ingredients ||--o{ recipe_ingredients : "used in"
    ingredients |o--o{ pantry_items : "linked to"
    ingredients |o--o{ shopping_list_items : "linked to"
    ingredients ||--o| ingredient_prices : "priced at"
    ingredients |o--o{ products : "linked to"
    products ||--o{ prices : "costs, per chain"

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
        date spoils_on "nullable"
        date clear_by "nullable"
        string barcode "nullable"
    }
    ingredients {
        uuid id PK
        string slug UK
        jsonb name
        string default_unit
        numeric piece_grams "nullable"
        numeric tsp_grams "nullable"
        int shelf_life_days "nullable"
        numeric weekly_use "nullable"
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
    cook_history {
        uuid id PK
        uuid user_id FK
        uuid recipe_id FK
        int servings
        timestamp cooked_at
        jsonb weight_change
        bool reverted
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
    products {
        uuid id PK
        string barcode UK
        string name
        numeric quantity "nullable"
        string unit "nullable"
        uuid ingredient_id FK "nullable"
    }
    prices {
        uuid id PK
        uuid product_id FK "UK with chain"
        string chain
        numeric price
        timestamp updated_at
    }
```

Most tables also have `created_at` and/or `updated_at`.

## What each table is for

| Table | Holds |
|---|---|
| `users` | Accounts. Emails are stored lowercase. |
| `pantry_items` | What a user has at home. Linking to an ingredient is optional, but recipe matching only sees linked items. |
| `ingredients` | Standard ingredients that recipes use, and substitutes for them (145 seeded). |
| `ingredient_prices` | What each ingredient costs, in ILS per kg, litre or piece: the median of its supermarket products. Replaced on every price load, never set by hand. An ingredient with no row has no known price (see [prices.md](features/prices.md)). |
| `recipes` | Recipes (78 seeded, 3 of them vegan versions of other recipes). `source` is `pantrypal` for our seed file. |
| `recipe_ingredients` | A recipe's ingredient list, in `position` order. |
| `recipe_tags` | Tags such as `italian` or `quick`. |
| `recipe_ratings` | A user's 1–5 star rating of a recipe. |
| `user_dietary_restrictions` | A user's diets (vegan, halal, nut-free, ...). |
| `user_tag_weights` | How much a user likes a tag, −1 to 1. |
| `user_feature_weights` | A user's own scoring weights, only where they differ from the default. Learned from cooking or set by hand (see [scoring.md](features/scoring.md#learning-the-weights)). |
| `cook_history` | Every "I made this recipe": who, which recipe, how many servings, when, and how much it moved each weight (`weight_change`, e.g. `{"expiring": 0.07}`), so a 1–2 star rating can undo exactly that. `reverted` once undone. |
| `shopping_list_items` | A user's shopping list. Quantity and unit are both set or both null ("bread", any amount). Lines of the same ingredient are merged in code, not by a unique index, because lines in units that can't be compared stay separate (see [shopping-list.md](features/shopping-list.md)). |
| `products` | Products sold in supermarkets, one row per barcode, shared by all chains. `quantity` and `unit` are the package size (both set or both null), worked out by the scraping bot in `g`, `ml` or `pcs`; the linker may change it for linked products. A later file without a size doesn't clear it. Linking to an ingredient is optional, but only linked products can be used to price recipes. |
| `prices` | What a product costs now in each chain (`rami_levy`, `shufersal`), in ILS per package. `updated_at` is how fresh the price is. |

## Design choices

- **UUID ids**, so URLs don't reveal how many users or items exist.
- **Translated text is JSONB** (`{"en": "Egg", "he": "ביצה", "ar": "بيضة"}`). `en` is always
  present and is the fallback. Adding a language needs no migration.
- **Allowed values are checked in code, not the database:** units, diets, features,
  `contains` values and supermarket chains are Python enums (`Unit`, `DietaryRestriction`,
  `Feature`, `Contains`, `Chain`). Adding one needs no migration, only a translation in each
  client language if the app shows it.
- **Units:** `g`, `kg`, `ml`, `l`, `tsp`, `tbsp`, `cup`, `pcs`. Mass, volume and count can't be
  compared with each other (`backend/app/recipes/units.py`), except through an ingredient's
  approximate weights: `piece_grams`, one piece (an onion 150 g, a garlic clove 5 g), and
  `tsp_grams`, a level teaspoon (honey 7 g). Pantry matching, cooking, the shopping list, swaps
  and the cost factor all use them (`Weights` in `units.py`), so cumin kept in grams covers a
  recipe's teaspoons.
- **Slugs** on ingredients and recipes let the seed run again and update rows instead of
  duplicating them.
- **One pantry row per item:** a unique index on (user, lowercase name, unit, expiration date, `spoils_on`).
  Adding the same item again increases its quantity. Two items with no expiration date count as the
  same, unless they are fresh food bought on different days: each batch keeps its own estimate.
- **Estimated dates are separate columns** (`spoils_on`, `clear_by`), so a guess is never mistaken for
  a date the user entered. See [shelf-life.md](features/shelf-life.md).
- **One current price per product and chain:** a unique constraint on (product, chain). A new
  price replaces the old one; there is no price history. A product missing from a newer file keeps its last price, with an old
  `updated_at`.
- **Chains' own codes aren't barcodes:** codes `729000000xxxx` (mostly loose produce) mean
  different products in each chain, so they are stored with the chain,
  `rami_levy:7290000000107`, as a separate product per chain (`backend/app/prices/loader.py`).
- **Products are linked to ingredients by rules on their name**
  (`backend/app/prices/ingredient_rules.json`), not by hand: every load links all products again, so
  fix a wrong link in the rules. Most products (snacks, cleaning, ...) aren't a recipe ingredient and
  stay unlinked.
- **A package size can be missing.** `products.quantity` and `unit` are nullable: the size is saved when
  the chain's file gives it reliably, and both stay NULL when it doesn't, because no size is better than a
  wrong one. Sizes are needed for unit prices, recipe costs, ranking and, later, meal plans on a budget.
  Checks in the database reject one without the other, and a size of 0 or less.
  See [prices.md](features/prices.md#package-size).
- **Package sizes of linked products are what's inside.** Chains list a dozen eggs and a bunch of
  parsley as 1 piece; the linker stores 12 `pcs` and 80 `g`, from the name or from the usual weight
  (`pack_grams` in the rules), or NULL if neither says. `piece_grams` and `pack_grams` are approximate.
- **Diet fit is worked out from ingredients** (`ingredients.contains`), not stored on recipes.
  See [scoring.md](features/scoring.md#before-scoring-diet).
- **Ingredient swaps aren't a table:** the rules are a seed file
  (`app/seed/data/ingredient_swaps.json`) that the backend reads, and which diets a substitute
  fits comes from its `contains`, like recipes. See [swaps.md](features/swaps.md).

## Deleting

| When this is deleted | Then |
|---|---|
| a user | all their rows go too (cascade), including their shopping list and cook history |
| a recipe | its ingredients, tags, ratings and cook history go too |
| an ingredient | blocked if a recipe uses it; pantry items, shopping list items and products linked to it are unlinked, not deleted |
| a product | its prices go too |

Pantry items are also deleted when "I made this recipe" uses them up, since `quantity` must be
above 0 (see [cooking.md](features/cooking.md)).

## Test database

The API tests use a separate database, `pantrypal_test`, on the same PostgreSQL server.
Docker creates it with the dev database when the volume is new (`docker/postgres-init/`).

- **Same tables as dev:** the tests run `alembic upgrade head` on it before they start.
- **Never the dev data:** the tests refuse to run if the database name doesn't end in `_test`.
- **Empty for every test:** each test runs in a transaction that is rolled back at the end.
- **No seed data:** each test adds the rows it needs.

Setup and running: [backend README](../backend/README.md#tests).

## Not here yet

- **Branches:** prices are per chain, not per store.
