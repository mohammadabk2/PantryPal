# journal to documnet progress for this project

## 13-10-26
**Who** Mohammad, Raneen

- Had a meeting to workshop ideas with the project supervisor
- Chose the main features to focus on

## 20-10-26
**Who:** Raneen

- Initialized the frontend project with React + TypeScript 
- Set up the folder structure and a basic home page; app runs locally

**Problems / decisions**
- Chose TypeScript over plain JavaScript: the app passes a lot of structured data
  (inventory items, recipes, prices) between screens and the API, and type checking
  catches mismatches early instead of at runtime. It also makes the code easier for
  both of us to work on in parallel.

## 25-10-26
**Who:** Mohammad

- Added price data collection for [Shufersal, Rami Levy]
- Parser reads the [XML] files and saves products, prices and promotions to json dict
- Collected prices for all products cleans the data to include only food items

**Problems / decisions**
- Each chain uses a different file format → wrote a separate parser per chain behind a shared interface, so adding a new chain doesn't change the rest of the code


## 29-10-26
**Who** Mohammad, Raneen

- Had a meeting to with the project supervisor to discuss next steps


## 1-11-26
**who** Raneen

- Implemented barcode scanning: the user scans a product with the camera

**Problems / decisions**
- missing

## 5-11-26
**Who:** Mohammad

- Cleaned up the project file structure
- Added translation support with i18next (react-i18next): English and Arabic for now, Hebrew will be added later

**Problems / decisions**
- Chose i18next (with react-i18next) for translations because:
  - It's the most widely used translation library for Reac.
  - Texts are kept in separate JSON files per language, so adding Hebrew means adding a new file
  - It can tell whether the current language is right-to-left (`i18next.dir()`), which we need for Arabic and Hebrew

## 8-11-26
**Who** Mohammad, Raneen

- Did market research into compotetors
- Created this Journal

## 12-11-26
**Who** Mohammad, Raneen

- Created and Merged pull requests into main
 - the frontend setup
 - Journal
 - Price Collection

## 13-11-26 - 15-11-26
**Who** Mohammad

- Cleaned project directory
- added docker for database
- Created the users, tags, weights and restrictions tables and Endpoints
- Adds basic front-end support for testing
- added Hebrew support


## 17-11-26
**Who:** Raneen

- Connected the barcode scanner and its status/error messages to the app's English and Arabic translations
- Separated the barcode scanner component from the API request logic for product lookup
- Consolidated barcode work into feature/barcode-product-lookup
- Verified the frontend with successful build and lint checks

**Problems / decisions**
- Moved hard-coded barcode texts into translation files so the scanner follows the language selected in the app

## 22-11-26
**Who:** Raneen

- Added an Open Food Facts lookup fallback when a scanned barcode is not found in the local database
- Kept external product results out of the database and displayed them the same way as local results, without a source label
- Added timeout and error handling for requests to Open Food Facts and updated the barcode documentation
- Verified the Open Food Facts response with a known barcode and passed frontend build/lint and backend TypeScript checks

## 26-11-26
**Who:** Raneen

- Replaced the barcode demo's Express backend with a Python FastAPI server while keeping the API routes used by the React frontend
- Removed database access from the barcode demo; product lookups now go directly to Open Food Facts and are not saved
- Added Python backend dependencies and updated the barcode setup instructions
- Verified the backend health endpoint and a known barcode lookup, and built the frontend successfully
- Added the `pantry_items` model with user ownership, item name, decimal quantity, unit, optional expiration date, and optional barcode
- Added an initial Alembic migration for the database schema and applied it to the local test database
- Added authenticated API endpoints to add, list, partially update, and delete pantry items
- Limited pantry item queries and changes to the logged-in user
- Adding an item with the same user, name, unit, and expiration date increases the existing quantity
- Added a basic pantry page to the frontend for listing, adding, editing, and deleting items; translated it into English, Hebrew, and Arabic

**Testing / decisions**
- Mohammad reviewed my work and assigned me the next tasks
- Verified registration, login, pantry CRUD, decimal quantities, and quantity merging through the API
- Verified a second user cannot see, update, or delete another user's pantry item
- Ran the frontend build and lint successfully

## 27-11-26
**Who** Mohammad

- moved the database managment to alembic

## 29-11-26
**Who** Mohammad

- moved the database managment to alembic
- Fixed pantry matching for expired items, units and staples
- Fixed units let us compare the pantry with what a recipe needs
- Fixed diet checks, which ignored optional ingredients 

**Problems / decisions**
- Dietary fit is worked out from a recipe's ingredients instead of set by hand
- Recipes that don't fit the user's diet are hidden by default
- Nut-, gluten- and dairy-free: optional ingredients are left out and the recipe is shown
- Vegan, vegetarian, halal and kosher: the recipe is hidden
- Recipe text is stored as JSONB with one entry per language, so adding a language doesn't change the tables


## 30-11-26
**Who** Mohammad

- Added scoring functions for recipe recommendations
- Added the recipe list and recipe pages
- Added a settings page for language, theme, diet and tastes
- Merged the recipe, barcode and settings work into main

**Problems / decisions**
- A recipe's score is the sum of six factors (pantry, expiring, likes, rating, missing, cost) times the user's weights. Cost is 0 until prices are linked
- Food counts as expiring within 7 days. Urgencies are added up, not averaged, so using more expiring food never lowers the score
- Resetting tastes keeps the user's diet, ratings and pantry
- Tested the pantry, recipes and settings on the real database

## 12-12-26
**Who** Raneen

- Added the "I made this recipe" button with a servings window that scales the amounts, taking the used ingredients out of the pantry
- Added `POST /api/me/recipes/{id}/cook` and the pantry calculation (`app/recipes/cook_recipe.py`), with 22 tests
- Built the shopping list (add, tick, edit, delete, clear bought), connected to the pantry and recipes: a recipe's missing ingredients can be added and then bought into the pantry. Backend table, migration, schemas and CRUD endpoints, with 61 tests
- Ingredient swaps: when a recipe doesn't fit the user's diet, suggest substitutes that do, with the amount to use. `swaps.py` finds what breaks the diet, picks substitutes that fit every restriction, works out the amount, and re-checks the whole recipe with `diet.py`. Rules in the seed file `ingredient_swaps.json` (38 substitutes for 24 ingredients); 18 new substitute ingredients. `GET /api/recipes/{id}/swaps` (picks re-checked with `choose=egg:tofu`), "Make it fit your diet" on the recipe page; 51 tests
- Vegan versions of recipes (A1c): vegan malabi, vegan overnight oats and a chickpea flour omelette, with titles and steps in all three languages; 26 tests in `test_vegan_recipes.py`. After seeding, a vegan user sees 11 of 29 recipes instead of 8
- Designed and translated everything to English, Hebrew and Arabic (green/cream, phone and desktop, RTL and dark mode)
- Wrote [cooking.md](features/cooking.md), [shopping-list.md](features/shopping-list.md) and [swaps.md](features/swaps.md)

**Problems / decisions**
- FEFO (First Expired, First Out): each ingredient is taken from the item that expires soonest. Same matching rules as recipes (only linked items, no expired, units converted)
- Cooking never fails on a short pantry; what couldn't be taken is shown as a note, not "missing" (the user had it, only the records didn't). Emptied items are removed
- The pantry rows are locked during the update so two quick presses can't take the same food twice. The outer join on `ingredient` breaks a plain `FOR UPDATE`, so lock only the table (`with_for_update(of=...)`)
- Shopping list: what's missing comes from `pantry_match` (same check as the recipe page), amounts rounded up, duplicates merged in code. A preview endpoint (`GET /me/recipes/{id}/missing`) lets the user choose before saving; ticking off adds to the pantry linked
- Swaps: which diets a substitute fits comes from its `contains`, not the rules. Checking substitutes one by one isn't enough (feta is kosher alone, but not instead of cheese in a beef chili), so the whole recipe is re-checked with the user's picks. A substitute whose amount can't be worked out in the recipe's unit isn't offered. The rules stay a seed file, not a table
- A vegan version is a separate recipe, not a flag on the original: diet fit stays worked out from ingredients, and the steps can differ. The recipes use no optional animal ingredients (vegans can't leave them out). Cow's milk in the pantry doesn't count as soy milk: matching is by ingredient
- Bugs fixed in testing: cook note names came in the signup language (send `?lang`); the dev server stopped forwarding `/api` after a branch switch (restart `npm run dev`)
- Still to check in the browser: the amounts taken from linked items, editing and buying into the pantry, the recipe page with swaps, other languages and the phone layout

## 13-12-26
**Who:** Raneen

- Set up automated API tests (pytest) against a separate PostgreSQL database, `pantrypal_test`, which Docker creates next to the dev one and `alembic upgrade head` migrates at the start. Settings in `backend/.env.test` (git-ignored, from `.env.test.example`)
- Added shared fixtures in `backend/tests/conftest.py` (a `TestClient`, a database session, register/login helpers) and overrode the `get_db` dependency so tests use the test database
- Wrote 44 API tests (health check 5, pantry items 39: login, add, merge, list, edit, delete, validation, user isolation); all 129 tests pass (44 API + 85 unit), also in random order

**Problems / decisions**
- A separate test database, so tests never touch the data we develop with; they refuse to run unless its name ends in `_test`. Unit tests that don't need a database still run without one
- Each test runs inside a transaction rolled back at the end, so tests don't depend on each other and leave no data behind. Routes still call `commit()`/`rollback()` as in production; in tests these only affect a savepoint
- Test data is created by each test, not taken from the seed, so the tests don't break when the seed changes

**Who** Mohammad

- Merged Raneen's branches for the day into main 
- Checked them together on a test branch: the whole backend suite (286 tests), the frontend build and lint, and the running app all pass

**Problems / decisions**
- The `pantrypal_test` database only exists on database volumes created after that branch; on older ones, make it and `backend/.env.test` (from the example) once

## 15-12-26
**Who** Mohammad

- cleaned up mistakes in the Journal
- merged recommendations into main
- Linked prices to ingredients so the recommender's cost factor works (it was 0 before).
- added tuning.py to make it easier to adjust the base values of the recommender's
- made a macos run_all script

**Problems / decisions**
- Prices are curated by hand for now. Later a loader can fill the same table from the scraped supermarket prices.
- An ingredient with no price just adds no cost, so we can price more ingredients over time without anything breaking
- Prices are stored per kg / litre / piece and converted to the recipe's unit when needed; if the units can't be compared (e.g. a price per kg against a recipe in millilitres) that ingredient is skipped, not guessed
- Cost is a gentle tie-breaker, not the main factor: a full shopping bill of about 60 shekels counts as the most expensive

## 17-12-26
**Who** Mohammad

- Showed the estimated shopping cost on each recommended recipe card.
- Brought the docs up to date.

## 17-12-26
**Who** Raneen

- Added the `products` and `prices` tables (B3), with one current price per product and chain
- Added a script that loads Rami Levy and Shufersal prices and links products to ingredients

**Problems / decisions**
- A product we aren't sure about stays unlinked: no price is better than a wrong one
- Recipe costs aren't calculated yet

## 22-12-26
**Who** Mohammad

- Feature-weight learning: "I made this recipe" now moves the user's factor weights toward what they cook, and a 1–2 star rating undoes it.
- Added a `cook_history` table, a "What we've learned" panel in Settings (reset and sliders), and a demo that writes a PDF report to `docs/reports/`.

**Problems / decisions**
- A cook is compared only with recipes the pantry half covers. Compared with every recipe, everyone drifted toward "pantry matters more".
- Learning is only from cooking, not ratings, because ratings already count in the score.
- Found that pantry matching ignored teaspoon/piece weights (cumin in grams never matched a recipe in teaspoons).

## 22-12-26
**Who** Mohammad

- Fixed: ingredients' teaspoon and piece weights are now used everywhere amounts are compared (recipe page, cooking, shopping list, swaps, cost), so cumin in grams covers a recipe's teaspoons and a 1 kg bag of onions covers "2 onions".

**Problems / decisions**
- The weights are approximate, but an approximate match beats "unknown". Ingredients with no weight still can't be compared.

## 29-12-26
**Who** Mohammad

- Fresh food (milk, eggs, fruit, vegetables, meat, ...) added without an expiration date now gets an estimated "clear by" date, from its shelf life and how fast a household normally uses it.
- After that date it's tagged "Probably expired" or "Probably finished", and the user removes it or keeps it longer.
- Added 49 recipes (now 78): 13 Arab, 12 Jewish, 12 Japanese and 12 Mediterranean, each in all three languages.
- Added the 43 ingredients they need, with prices, shelf lives for the fresh ones, and diet swaps.
- Recipe costs now use real Rami Levy and Shufersal prices instead of our estimates, which were removed. `python -m app.prices --download` runs the scraping bot and loads everything.
- Added name rules for the newer ingredients, so their products are linked too.
- Fixed: the shopping list and "I made this recipe" now use the diet swaps shown on the recipe page. They used the original ingredients before, so a vegan was told to buy eggs.
- Diet swaps: added "Keep" for each ingredient, for cooking for a guest or swapping only the meat or the dairy in a kosher dish.

**Problems / decisions**
- Nothing is removed on a guess alone, and a date the user enters always wins.
- Tagged items don't count in recipes until the user answers.
- The shelf lives and weekly amounts are approximate, set by hand in `ingredients.json`. Run the seed after migrating to load them.
- Fresh food bought on different days is now kept as separate pantry items.
- Prices are representative guesses, like the earlier ones. The new ingredients have no rules for linking supermarket products yet.
- An ingredient's price is the median of its products, so organic items and wrong package sizes don't skew it.
- If something a recipe needs has no price, its cost shows as N/A instead of a total that is too low.
- Prices come from one store per chain, without promotions.

## 31-12-26
**Who** Raneen

- Finished package sizes (D2): the scraping bot works out each product's size and unit, and the loader saves them in `products`
- When a chain lists a package as 1 piece, its size is now read from the name ("נקניקיות 500ג" is 500 g)
- Fixed: a recipe with an unpriced ingredient ranked as if that ingredient were free
- Checked with that day's real files: 99.7% of 17,009 items got a size, and 63 of 78 recipes have a full cost. All 710 backend tests pass

**Problems / decisions**
- Decision: size and unit are saved when the data is reliable, and both stay NULL when it isn't. They are needed for unit prices, recipe costs, ranking and budget meal plans
- The name can't always be trusted: "כוס 500 מ"ל" is what the cup holds, and "מפצל 1 ל 3" is 1 to 3, not a liter. Those stay 1 piece
- For ranking only, an unpriced ingredient counts as the average of what else must be bought, and at least 5 ILS. The user still sees N/A
- `ingredient_prices` was added to the migration history before `products`, so a database that already had `products` skipped it and the upgrade failed. The fix is in the [backend README](../backend/README.md#database)
- Still to do: 11 ingredients have no price, so 15 recipes show N/A

## 01-01-27
**Who** Mohammad

- Reviewed the package size work (PR #48) against the scoring and weight learning
- Fixed: with no prices loaded, cooking changed a user's `cost` weight based only on guessed prices. Cost now counts as 0 until prices are loaded

**Problems / decisions**
- Decision: keep the guess for unpriced ingredients once prices are loaded, so a missing price doesn't make a recipe look cheaper
