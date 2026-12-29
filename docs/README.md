# PantryPal docs

New to the project? Read the [main README](../README.md) for what PantryPal is, then the
[backend README](../backend/README.md) to set it up. The docs here explain how things work and why.

## How each feature works

| Doc | What it explains |
|---|---|
| [scoring.md](features/scoring.md) | How recipes are ranked for a user, and how the app learns what they like |
| [cooking.md](features/cooking.md) | "I made this recipe": what is taken out of the pantry |
| [swaps.md](features/swaps.md) | "Make it fit your diet": substitutes for ingredients the user can't eat |
| [shopping-list.md](features/shopping-list.md) | A recipe's missing ingredients, merging items, and buying into the pantry |
| [shelf-life.md](features/shelf-life.md) | Estimated dates for fresh food that has none |
| [receipts.md](features/receipts.md) | Scanning a receipt: reading its text on the user's device |
| [prices.md](features/prices.md) | Supermarket prices, and what a recipe costs |

## The whole project

| Doc | What it explains |
|---|---|
| [database.md](database.md) | Every table, how they connect, and why they look that way |
| [journal.md](journal.md) | What was done when, by whom, and the decisions made |
| [reports/](reports/) | Generated reports, such as the test of how the app learns a user's taste |

Setting up and using the API is covered next to the code: [backend](../backend/README.md) and
[scraping bot](../backend/utils/scraping_bot/README.md). Scripts for everyday tasks are in [scripts/](../scripts/README.md).

## Adding a doc

A new feature gets its own file in `features/` and a line in the table above. Say what it does for the
user, the rules, where the code is, and what isn't done yet.
