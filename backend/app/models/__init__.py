# Import every model here so Base.metadata sees all tables.
from app.models.base import Base
from app.models.cook_history import CookHistory
from app.models.pantry_item import PantryItem
from app.models.user import User
from app.models.user_dietary_restriction import DietaryRestriction, UserDietaryRestriction
from app.models.user_feature_weight import Feature, UserFeatureWeight
from app.models.user_tag_weight import UserTagWeight
from app.models.pantry_item import PantryItem  # add by raneen
from app.models.ingredient import Contains, Ingredient
from app.models.ingredient_price import IngredientPrice
from app.models.price import Chain, Price
from app.models.product import Product
from app.models.recipe import Recipe, RecipeIngredient, RecipeRating, RecipeTag
from app.models.shopping_list_item import ShoppingListItem

__all__ = [
    "Base",
    "CookHistory",
    "DietaryRestriction",
    "Feature",
    "User",
    "UserDietaryRestriction",
    "UserFeatureWeight",
    "UserTagWeight",
    ##add by raneen 
    "PantryItem",
    "Contains",
    "Ingredient",
    "IngredientPrice",
    "Chain",
    "Price",
    "Product",
    "Recipe",
    "RecipeIngredient",
    "RecipeRating",
    "RecipeTag",
    "ShoppingListItem",
]
