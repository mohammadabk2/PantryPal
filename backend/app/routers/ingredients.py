from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser
from app.models import Ingredient
from app.recipes.language import get_language, pick
from app.schemas.recipe import IngredientRead

router = APIRouter(tags=["ingredients"])
DB = Annotated[Session, Depends(get_db)]
Lang = Annotated[str, Depends(get_language)]


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/ingredients", response_model=list[IngredientRead])
def search_ingredients(
    user: CurrentUser,
    db: DB,
    lang: Lang,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
):
    """Ingredients whose name, in any language, contains `q`. For the pantry form's autocomplete."""
    pattern = f"%{_escape_like(q.strip())}%"
    names = func.jsonb_each_text(Ingredient.name).table_valued("value").alias("names")
    matches = exists(select(1).select_from(names).where(names.c.value.ilike(pattern, escape="\\")))
    # Names that start with q come first, then shorter names ("Egg" before "Eggplant").
    shown_name = func.coalesce(Ingredient.name[lang].astext, Ingredient.name["en"].astext)
    starts = shown_name.ilike(f"{_escape_like(q.strip())}%", escape="\\")
    rows = db.scalars(
        select(Ingredient).where(matches).order_by(starts.desc(), func.length(shown_name), shown_name).limit(limit)
    )
    return [
        IngredientRead(id=i.id, slug=i.slug, name=pick(i.name, lang), default_unit=i.default_unit) for i in rows
    ]
