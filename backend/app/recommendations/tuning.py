"""The knobs that decide how recipes are ranked, gathered in one place to tune.

These are fixed product decisions, the same for every user (per-user feature weights live in the
database and override DEFAULT_FEATURE_WEIGHTS). They are read by scoring.py and weights.py. For
deployment settings that change per environment (database URL, secrets, ...) see app/config.py.
"""

from app.models import Feature

# --- Feature weights ---------------------------------------------------------

# These lower the score instead of raising it.
NEGATIVE_FEATURES = frozenset({Feature.MISSING, Feature.COST})

# Starting guesses for everyone (the rule-based baseline). Tune these as you test.
# Expiring is highest because reducing food waste is the app's main goal.
DEFAULT_FEATURE_WEIGHTS: dict[Feature, float] = {
    Feature.PANTRY: 1.0,
    Feature.EXPIRING: 1.5,
    Feature.LIKES: 1.0,
    Feature.RATING: 0.8,
    Feature.MISSING: 0.5,
    Feature.COST: 0.3,
}

# --- Learning the feature weights (see learning.py) ----------------------------

# How far one "I made this" moves a weight: rate × (cooked recipe's value − average of the
# alternatives). Typical gaps are 0.2–0.5, so a cook moves a weight by about 0.05–0.1 and a
# habit shows after roughly 5–10 cooks.
LEARNING_RATE = 0.2
# Learned weights stay in this range: a factor never switches off, and none takes over.
FEATURE_WEIGHT_MIN = 0.1
FEATURE_WEIGHT_MAX = 3.0
# A cooked recipe is compared only with recipes the pantry covers at least this much (pantry value):
# the ones the user could realistically have made instead. Compared with every recipe, almost any
# cook looks like "loves using the pantry", so pantry and missing would creep up for everyone.
MAKEABLE_PANTRY_MIN = 0.5
# A cooked recipe rated this many stars or fewer undoes what that cook taught.
UNDO_RATING_MAX = 2

# Allowed range for a user's tag weight (matches the database check).
TAG_WEIGHT_MIN = -1.0
TAG_WEIGHT_MAX = 1.0

# --- Feature values ----------------------------------------------------------

# Food expiring in this many days or more isn't urgent.
EXPIRING_WINDOW_DAYS = 7
# Needing this many ingredients or more counts as fully missing.
MAX_MISSING = 5
# A shopping bill (ILS) this large or more counts as fully expensive.
MAX_COST = 60.0
# In the ranking only, an ingredient to buy that has no known price counts as at least this much
# (ILS): about the average for one ingredient in the seed recipes. As 0, not knowing a price would
# make a recipe look cheaper.
UNPRICED_COST = 5.0
# Other users' ratings are averaged with this many imaginary ratings of 3, so that a single
# 5-star rating doesn't beat many ratings of 4.5.
NEUTRAL_RATING = 3
NEUTRAL_RATING_COUNT = 5
