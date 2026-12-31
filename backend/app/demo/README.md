# Feature-weight learning demo

Shows the recommender learning from what someone cooks. A made-up user presses "I made this recipe"
several times, and you can watch how much each scoring factor counts change after every cook.

## Run it

From `backend/`, with the database up, migrated and seeded (`alembic upgrade head`, `python -m app.seed`),
and the dev requirements installed (`pip install -r requirements-dev.txt`, which brings matplotlib):

```bash
python -m app.demo                                  # writes docs/reports/feature_weight_learning_pantry.pdf
python -m app.demo --persona expiring --pdf ~/demo.pdf
```

| Option | Default | What it does |
|---|---|---|
| `--persona` | `pantry` | Who is cooking (see below) |
| `--cooks` | `10` | How many times they press "I made this recipe" |
| `--pdf` | `docs/reports/feature_weight_learning_<persona>.pdf` | Where to write the report |

## Personas

| Persona | How they pick a recipe | What you'll see |
|---|---|---|
| `pantry` | Cooks from what's at home, even when food is about to expire | `pantry` and `missing` go up, `expiring` goes down. Tomorrow's top 5 changes: guacamole drops from 1st to 4th. Best one to demo. |
| `expiring` | Hates wasting food: cooks whatever uses up the most of it | `expiring` rises to the 3.0 maximum. The top 5 stays the same, because the defaults already favour expiring food. |

Each round the pantry is restocked and a different group of foods is about to expire, as if days
go by. The persona also avoids cooking the same dish every time.

## What you get

- **In the terminal:** the weights after every cook, then tomorrow's top 5 recommendations with the
  default weights next to the learned ones.
- **The PDF report** (in `docs/reports/` unless you pass `--pdf`): A4. Page 1 has one chart per factor, with the
  weight after each cook and a dashed line at the default, plus the top-5 comparison. Page 2 has a
  short "how to read this" and a table of every cook (the recipe, what was about to expire, all six
  weights). Long runs continue the table on more pages.
- **In the app:** log in as `demo@example.com`, password `demo-pantrypal`. Settings → "What we've
  learned from your cooking" shows the learned weights, and the Recommended tab ranks recipes with them.

## Good to know

- It uses the dev database (`backend/app/.env`) and only ever touches the demo user.
- Every run starts that user afresh: it clears their pantry, ratings, cook history and learned weights.
  Run it as often as you like.
- Cooks go through the real "I made this recipe" endpoint code, so the learning is exactly what the app
  does. The rules are in `app/recommendations/learning.py`, and the settings (learning rate, limits,
  what counts as makeable) are in `app/recommendations/tuning.py`.
