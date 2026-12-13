# journal to documnet progress for this project

## 13-10-26
**Who** Mohammad, Raneen

- Had a meeting to workshop ideas with the project supervisor to workshop ideas
- Chose the main features to focus on

## 20-10-26
**Who:** Raneen

- Initialized the frontend project with React + TypeScript using 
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
- Designed the window and button (green/cream, phone and desktop, RTL and LTR); translated to English, Hebrew and Arabic
- Wrote [cooking.md](cooking.md)

**Problems / decisions**
- FEFO (First Expired, First Out): each ingredient is taken from the item that expires soonest. Same matching rules as recipes (only linked items, no expired, units converted)
- Cooking never fails on a short pantry; what couldn't be taken is shown as a note, not "missing" (the user had it, only the records didn't). Emptied items are removed
- The pantry rows are locked during the update so two quick presses can't take the same food twice
- Bugs fixed in testing: locking failed on the ingredient's outer join (lock only `pantry_items`); note names came in the signup language (send `?lang`)
- Still to check: the amounts taken from linked items, step by step. A warning for unlinked or unit-mismatched items would help

- C2: built the shopping list, connected to the pantry and the recipes
- Backend: `shopping_list_items` table and migration, schemas, CRUD endpoints, adding a recipe's missing ingredients, buying into the pantry, clearing bought items
- Frontend: shopping list page, item component (tick, edit, delete), "Add missing to shopping list" button and preview window on the recipe page, links from home, pantry and recipes
- Translated into English, Hebrew and Arabic; RTL, phone layout and dark mode
- 61 tests: 31 for the logic without a database, 30 for the endpoints against the real database (each rolled back)
- Wrote [shopping-list.md](shopping-list.md)

**Problems / decisions**
- What's missing comes from `pantry_match`, the same check the recipe page shows, so the two never disagree. Not enough adds only the rest; staples, optional ingredients and amounts that can't be compared are not added
- Amounts are rounded up: pieces to whole ones (half a pepper means buying one)
- Duplicates are merged in code, not with a unique index: same ingredient, or same name for unlinked items, added up in the line's unit. Lines in units that can't be compared stay separate
- Ticking an item off adds it to the pantry linked, merged with the same pantry item. Items with no amount are only marked bought, since the pantry needs an amount. Unticking doesn't remove it from the pantry
- Added a preview endpoint (`GET /me/recipes/{id}/missing`) so the user sees and chooses what to add before anything is saved
- Linked items show the ingredient's name in the current language, so their own name isn't edited
- Rows are locked with `with_for_update(of=...)` from the start: the outer join on `ingredient` breaks a plain `FOR UPDATE` (found in the "I made this recipe" work)
- Checked that the isolation tests catch a leak: removing the user filter makes them fail
- Found in testing: the dev server stopped forwarding `/api` after switching git branches, so login said "Something went wrong". Restarting `npm run dev` fixed it
- Tested in the browser: adding a recipe's missing ingredients works. Still to check there: editing, buying into the pantry, other languages and the phone layout
