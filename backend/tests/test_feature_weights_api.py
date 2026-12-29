"""Setting and resetting feature weights by hand: the Settings sliders and per-factor reset."""

import pytest
from sqlalchemy import select

from app.models import Feature, UserFeatureWeight
from app.recommendations.tuning import DEFAULT_FEATURE_WEIGHTS, FEATURE_WEIGHT_MAX, FEATURE_WEIGHT_MIN
from app.recommendations.weights import get_feature_weights
from tests.conftest import AuthClient, make_user


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def client(db, user):
    c = AuthClient(db, user)
    yield c
    c.close()


def stored(db, user):
    rows = db.execute(
        select(UserFeatureWeight.feature, UserFeatureWeight.weight).where(UserFeatureWeight.user_id == user.id)
    )
    return dict(rows.all())


def set_weight(client, feature, weight):
    return client.put(f"/api/me/preferences/feature-weights/{feature}", json={"weight": weight})


def test_options_give_defaults_and_range(client):
    options = client.get("/api/preferences/options").json()["feature_weights"]
    assert options == {
        "defaults": {f.value: w for f, w in DEFAULT_FEATURE_WEIGHTS.items()},
        "min": FEATURE_WEIGHT_MIN,
        "max": FEATURE_WEIGHT_MAX,
    }


def test_set_a_weight(client, db, user):
    r = set_weight(client, "expiring", 2.5)
    assert r.status_code == 200
    assert r.json() == {"feature": "expiring", "weight": 2.5, "default": DEFAULT_FEATURE_WEIGHTS[Feature.EXPIRING]}
    assert stored(db, user) == {"expiring": 2.5}
    assert client.get("/api/me/preferences").json()["feature_weights"]["expiring"] == 2.5


def test_setting_one_weight_keeps_the_others(client, db, user):
    set_weight(client, "expiring", 2.5)
    set_weight(client, "cost", 1.0)
    set_weight(client, "expiring", 0.5)
    assert stored(db, user) == {"expiring": 0.5, "cost": 1.0}


def test_setting_the_default_removes_the_row(client, db, user):
    set_weight(client, "pantry", 2.0)
    set_weight(client, "pantry", DEFAULT_FEATURE_WEIGHTS[Feature.PANTRY])
    assert stored(db, user) == {}


@pytest.mark.parametrize("weight", [FEATURE_WEIGHT_MIN - 0.01, FEATURE_WEIGHT_MAX + 0.01, -1])
def test_weight_out_of_range_is_rejected(client, db, user, weight):
    assert set_weight(client, "pantry", weight).status_code == 422
    assert stored(db, user) == {}


def test_unknown_feature_is_rejected(client):
    assert set_weight(client, "spiciness", 1.0).status_code == 422
    assert client.delete("/api/me/preferences/feature-weights/spiciness").status_code == 422


def test_reset_one_weight_keeps_the_others(client, db, user):
    set_weight(client, "expiring", 2.5)
    set_weight(client, "cost", 1.0)
    assert client.delete("/api/me/preferences/feature-weights/expiring").status_code == 204
    assert stored(db, user) == {"cost": 1.0}


def test_reset_a_weight_that_is_already_default(client, db, user):
    assert client.delete("/api/me/preferences/feature-weights/likes").status_code == 204
    assert stored(db, user) == {}


def test_reset_all_weights(client, db, user):
    set_weight(client, "expiring", 2.5)
    set_weight(client, "cost", 1.0)
    assert client.delete("/api/me/preferences/feature-weights").status_code == 204
    assert get_feature_weights(db, user.id) == DEFAULT_FEATURE_WEIGHTS


def test_weights_are_per_user(client, db, user):
    set_weight(client, "expiring", 2.5)
    assert stored(db, make_user(db)) == {}

