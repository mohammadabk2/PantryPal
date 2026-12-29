"""Learning a user's feature weights from what they cook.

When a user presses "I made this", the cooked recipe is compared with the other recipes they
could realistically have made: those that fit their diet and that the pantry covers at least
MAKEABLE_PANTRY_MIN (see makeable). For each factor:

    gap    = cooked recipe's value − average value of the alternatives
    change = LEARNING_RATE × gap        (× −1 for NEGATIVE_FEATURES, which lower the score)

So if they keep cooking recipes that use up more expiring food than their alternatives would,
their `expiring` weight goes up. A factor every recipe scores the same on doesn't move.
Comparing with the alternatives, rather than an absolute bar, is what makes this work.

Weights stay within [FEATURE_WEIGHT_MIN, FEATURE_WEIGHT_MAX]. The change actually applied (after
those limits) is stored with the cook in cook_history, so a later low rating can undo exactly it.

Nothing here touches the database: callers work out the feature values (see features.py) and
store the result.
"""

from collections.abc import Mapping, Sequence

from app.models import Feature
from app.recommendations.tuning import (
    FEATURE_WEIGHT_MAX,
    FEATURE_WEIGHT_MIN,
    LEARNING_RATE,
    MAKEABLE_PANTRY_MIN,
    NEGATIVE_FEATURES,
)

# Changes smaller than this are dropped, so a cook that teaches nothing stores nothing.
_EPSILON = 1e-9
# Weights are rounded to this many decimals, to keep stored values and changes tidy.
_DECIMALS = 6


def makeable(
    alternatives: Sequence[Mapping[Feature, float]], pantry_min: float = MAKEABLE_PANTRY_MIN
) -> list[Mapping[Feature, float]]:
    """The alternatives the user could realistically have made: the pantry covers at least `pantry_min`.

    If none qualify (e.g. a nearly empty pantry), all are kept, so the cook still teaches something.
    The cooked recipe itself isn't filtered: cooking something you had to shop for is a choice too.
    """
    kept = [a for a in alternatives if a[Feature.PANTRY] >= pantry_min]
    return kept or list(alternatives)


def weight_change(
    cooked: Mapping[Feature, float],
    alternatives: Sequence[Mapping[Feature, float]],
    rate: float = LEARNING_RATE,
) -> dict[Feature, float]:
    """How much cooking a recipe with feature values `cooked` should move each weight.

    `alternatives`: the feature values of the other recipes the user could have made. With none,
    there is nothing to compare with, so nothing is learned. Features that wouldn't move are left out.
    """
    if not alternatives:
        return {}
    change = {}
    for feature, value in cooked.items():
        average = sum(a[feature] for a in alternatives) / len(alternatives)
        sign = -1.0 if feature in NEGATIVE_FEATURES else 1.0
        delta = rate * (value - average) * sign
        if abs(delta) > _EPSILON:
            change[feature] = delta
    return change


def apply_change(
    weights: Mapping[Feature, float], change: Mapping[Feature, float]
) -> tuple[dict[Feature, float], dict[Feature, float]]:
    """Add `change` to `weights`, keeping each weight within the allowed range.

    Returns (new weights, the change actually applied). The applied change can be smaller than
    asked when a weight hits a limit; store that one, since it's what an undo must reverse.
    To undo, pass the stored change negated.
    """
    new = dict(weights)
    applied = {}
    for feature, delta in change.items():
        old = weights[feature]
        value = round(min(FEATURE_WEIGHT_MAX, max(FEATURE_WEIGHT_MIN, old + delta)), _DECIMALS)
        if abs(value - old) > _EPSILON:
            new[feature] = value
            applied[feature] = round(value - old, _DECIMALS)
    return new, applied


def negate(change: Mapping[Feature, float]) -> dict[Feature, float]:
    """The change that undoes `change`."""
    return {feature: -delta for feature, delta in change.items()}
