from pydantic import BaseModel, Field

from app.models import DietaryRestriction, Feature
from app.recommendations.tuning import FEATURE_WEIGHT_MAX, FEATURE_WEIGHT_MIN, TAG_WEIGHT_MAX, TAG_WEIGHT_MIN


class PreferencesRead(BaseModel):
    """Body of GET /api/me/preferences."""

    dietary_restrictions: list[DietaryRestriction]
    # Tag -> weight from -1 (dislikes) to +1 (loves). Tags not listed are neutral.
    tag_weights: dict[str, float]
    # Feature -> weight, defaults included. Learned from what the user cooks (see
    # app/recommendations/learning.py), or set by hand with PUT /me/preferences/feature-weights/{feature}.
    feature_weights: dict[str, float]


class DietaryRestrictionsUpdate(BaseModel):
    """Body of PUT /api/me/preferences/dietary-restrictions. Replaces the whole list."""

    # Unknown values are rejected with 422. Duplicates are ignored.
    restrictions: list[DietaryRestriction] = Field(max_length=len(DietaryRestriction))


class DietaryRestrictionsRead(BaseModel):
    restrictions: list[DietaryRestriction]


class TagWeightUpdate(BaseModel):
    """Body of PUT /api/me/preferences/tags/{tag}."""

    weight: float = Field(ge=TAG_WEIGHT_MIN, le=TAG_WEIGHT_MAX)


class TagWeightRead(BaseModel):
    tag: str
    weight: float


class FeatureWeightUpdate(BaseModel):
    """Body of PUT /api/me/preferences/feature-weights/{feature}."""

    weight: float = Field(ge=FEATURE_WEIGHT_MIN, le=FEATURE_WEIGHT_MAX)


class FeatureWeightRead(BaseModel):
    feature: Feature
    weight: float
    default: float


class FeatureWeightOptions(BaseModel):
    """What a feature-weight slider needs: each factor's default, and the allowed range."""

    defaults: dict[Feature, float]
    min: float
    max: float


class TagGroup(BaseModel):
    name: str  # e.g. "cuisine"
    tags: list[str]


class PreferenceOptions(BaseModel):
    """Body of GET /api/preferences/options: the values the client can offer."""

    dietary_restrictions: list[DietaryRestriction]
    tag_groups: list[TagGroup]
    feature_weights: FeatureWeightOptions
