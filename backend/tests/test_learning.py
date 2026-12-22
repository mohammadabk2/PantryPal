"""The pure weight-learning rules in app/recommendations/learning.py."""

import random

import pytest

from app.models import Feature
from app.recommendations.learning import apply_change, makeable, negate, weight_change
from app.recommendations.scoring import score
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS, FEATURE_WEIGHT_MAX, FEATURE_WEIGHT_MIN

AVERAGE = {f: 0.5 for f in Feature}


def values(**overrides):
    """Feature values: 0.5 everywhere except the ones given, e.g. values(expiring=1.0)."""
    return AVERAGE | {Feature(name): v for name, v in overrides.items()}


def test_nothing_learned_without_alternatives():
    assert weight_change(values(expiring=1.0), []) == {}


def test_nothing_learned_when_cooked_recipe_is_average():
    assert weight_change(AVERAGE, [AVERAGE, AVERAGE]) == {}


def test_positive_feature_above_average_goes_up():
    change = weight_change(values(expiring=0.9), [values(expiring=0.1), values(expiring=0.3)], rate=0.2)
    assert change == {Feature.EXPIRING: pytest.approx(0.2 * (0.9 - 0.2))}


def test_positive_feature_below_average_goes_down():
    change = weight_change(values(pantry=0.2), [values(pantry=0.8)], rate=0.2)
    assert change[Feature.PANTRY] == pytest.approx(-0.12)


@pytest.mark.parametrize("feature", [Feature.MISSING, Feature.COST])
def test_negative_feature_sign_is_flipped(feature):
    # Cooking something that needs less shopping than usual means shopping matters more.
    cheaper = weight_change(values(**{feature.value: 0.0}), [values(**{feature.value: 0.6})], rate=0.2)
    assert cheaper[feature] == pytest.approx(0.12)
    pricier = weight_change(values(**{feature.value: 0.6}), [values(**{feature.value: 0.0})], rate=0.2)
    assert pricier[feature] == pytest.approx(-0.12)


def test_apply_change_adds_and_reports_applied_change():
    new, applied = apply_change(DEFAULT_FEATURE_WEIGHTS, {Feature.EXPIRING: 0.1})
    assert new[Feature.EXPIRING] == pytest.approx(DEFAULT_FEATURE_WEIGHTS[Feature.EXPIRING] + 0.1)
    assert applied == {Feature.EXPIRING: pytest.approx(0.1)}
    assert {f: w for f, w in new.items() if f != Feature.EXPIRING} == {
        f: w for f, w in DEFAULT_FEATURE_WEIGHTS.items() if f != Feature.EXPIRING
    }


def test_apply_change_does_not_modify_input():
    weights = dict(DEFAULT_FEATURE_WEIGHTS)
    apply_change(weights, {Feature.PANTRY: 0.5})
    assert weights == DEFAULT_FEATURE_WEIGHTS


def test_apply_change_stops_at_limits_and_reports_only_what_was_applied():
    weights = DEFAULT_FEATURE_WEIGHTS | {Feature.PANTRY: FEATURE_WEIGHT_MAX - 0.05, Feature.COST: FEATURE_WEIGHT_MIN}
    new, applied = apply_change(weights, {Feature.PANTRY: 0.2, Feature.COST: -0.2})
    assert new[Feature.PANTRY] == FEATURE_WEIGHT_MAX
    assert applied == {Feature.PANTRY: pytest.approx(0.05)}  # cost was already at the minimum


def test_undo_restores_the_weights():
    start = dict(DEFAULT_FEATURE_WEIGHTS)
    change = weight_change(values(expiring=1.0, cost=0.0), [values(expiring=0.0, cost=0.5)])
    learned, applied = apply_change(start, change)
    restored, _ = apply_change(learned, negate(applied))
    assert restored == pytest.approx(start)


def test_undo_after_hitting_a_limit_restores_the_weights():
    start = DEFAULT_FEATURE_WEIGHTS | {Feature.EXPIRING: FEATURE_WEIGHT_MAX - 0.01}
    learned, applied = apply_change(start, {Feature.EXPIRING: 0.5})
    restored, _ = apply_change(learned, negate(applied))
    assert restored == pytest.approx(start)


def test_repeated_cooks_push_the_weight_steadily():
    weights = dict(DEFAULT_FEATURE_WEIGHTS)
    for _ in range(10):
        change = weight_change(values(expiring=0.8), [values(expiring=0.3)] * 5)
        weights, _ = apply_change(weights, change)
    assert weights[Feature.EXPIRING] == pytest.approx(DEFAULT_FEATURE_WEIGHTS[Feature.EXPIRING] + 10 * 0.2 * 0.5)


def test_makeable_keeps_recipes_the_pantry_mostly_covers():
    covered, half, barely = values(pantry=1.0), values(pantry=0.5), values(pantry=0.2)
    assert makeable([covered, half, barely], pantry_min=0.5) == [covered, half]


def test_makeable_falls_back_to_all_when_none_qualify():
    alternatives = [values(pantry=0.1), values(pantry=0.3)]
    assert makeable(alternatives, pantry_min=0.5) == alternatives


def test_comparing_with_makeable_recipes_removes_the_pantry_drift():
    """Cooking something half-covered that uses up expiring food: compared with every recipe it
    looks like a pantry lover; compared with what they could have made, it isn't one."""
    cooked = values(pantry=0.5, expiring=1.0)
    alternatives = [values(pantry=1.0, expiring=0.0)] * 3 + [values(pantry=0.0, expiring=0.0)] * 9
    assert weight_change(cooked, alternatives)[Feature.PANTRY] > 0
    assert weight_change(cooked, makeable(alternatives))[Feature.PANTRY] < 0


# --- Simulation: many cooks by a made-up user --------------------------------
# Each "day" offers random recipes; the persona picks one and the weights learn from it, exactly as
# learn_from_cook does (makeable alternatives, weight_change, apply_change). Seeded, so repeatable.


def random_day(rng: random.Random, recipes: int = 15) -> list[dict[Feature, float]]:
    days = []
    for _ in range(recipes):
        pantry = rng.random()
        days.append({
            Feature.PANTRY: pantry,
            # Most recipes use nothing that's about to expire; some use a lot.
            Feature.EXPIRING: rng.random() if rng.random() < 0.3 else 0.0,
            Feature.LIKES: 0.5,
            Feature.RATING: 0.5,
            # The less the pantry covers, the more there is to buy.
            Feature.MISSING: min(1.0, (1 - pantry) * rng.uniform(0.8, 1.2)),
            Feature.COST: min(1.0, (1 - pantry) * rng.uniform(0.3, 0.9)),
        })
    return days


def simulate(pick, cooks: int = 20, seed: int = 0, compare=makeable) -> dict[Feature, float]:
    """The persona's weights after `cooks` days. `compare` picks the alternatives from the others."""
    rng = random.Random(seed)
    weights = dict(DEFAULT_FEATURE_WEIGHTS)
    for _ in range(cooks):
        day = random_day(rng)
        cooked = pick(day, rng)
        alternatives = compare([r for r in day if r is not cooked])
        weights, _ = apply_change(weights, weight_change(cooked, alternatives))
    return weights


def test_simulated_waste_hater_learns_expiring_matters_most():
    weights = simulate(lambda day, rng: max(day, key=lambda r: r[Feature.EXPIRING]))
    assert weights[Feature.EXPIRING] > DEFAULT_FEATURE_WEIGHTS[Feature.EXPIRING] + 0.5
    assert max(weights, key=weights.get) == Feature.EXPIRING


def test_simulated_pantry_cook_flips_the_ranking():
    weights = simulate(lambda day, rng: max(day, key=lambda r: r[Feature.PANTRY]))
    assert weights[Feature.PANTRY] > DEFAULT_FEATURE_WEIGHTS[Feature.PANTRY] + 0.5
    assert weights[Feature.EXPIRING] < DEFAULT_FEATURE_WEIGHTS[Feature.EXPIRING]

    # Fully at home, vs half at home but using up food that expires tomorrow.
    at_home = values(pantry=1.0, expiring=0.0, missing=0.0, cost=0.0)
    uses_expiring = values(pantry=0.5, expiring=1.0, missing=0.4, cost=0.2)
    assert score(uses_expiring, DEFAULT_FEATURE_WEIGHTS).total > score(at_home, DEFAULT_FEATURE_WEIGHTS).total
    assert score(at_home, weights).total > score(uses_expiring, weights).total


def test_simulated_cook_without_preferences_does_not_drift():
    """Cooking at random among what they could make teaches nothing in particular: averaged over
    many runs, no weight moves. (A single run wanders by chance, like any random walk.) Comparing
    with every recipe instead of the makeable ones would push pantry and missing up for everyone."""
    def anything_makeable(day, rng):
        return rng.choice(makeable(day))

    def average_change(compare):
        runs = [simulate(anything_makeable, seed=seed, compare=compare) for seed in range(60)]
        return {f: sum(w[f] for w in runs) / len(runs) - DEFAULT_FEATURE_WEIGHTS[f] for f in Feature}

    with_makeable = average_change(makeable)
    assert all(abs(d) < 0.1 for d in with_makeable.values()), with_makeable

    with_every_recipe = average_change(list)
    assert with_every_recipe[Feature.PANTRY] > 0.3
    assert with_every_recipe[Feature.MISSING] > 0.3
