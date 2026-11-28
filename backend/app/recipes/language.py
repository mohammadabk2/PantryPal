"""Picking the right language from multilingual text ({"en": ..., "he": ..., "ar": ...})."""

from typing import Annotated, Literal, TypeVar

from fastapi import Query

from app.dependencies import CurrentUser

Language = Literal["en", "he", "ar"]
FALLBACK: Language = "en"

T = TypeVar("T")


def pick(text: dict[str, T] | None, lang: str) -> T | None:
    """The text in `lang`, else English, else any language there is."""
    if not text:
        return None
    return text.get(lang) or text.get(FALLBACK) or next(iter(text.values()))


def get_language(user: CurrentUser, lang: Annotated[Language | None, Query()] = None) -> str:
    """?lang=he if given (the language the app is showing), else the user's preferred language."""
    return lang or user.preferred_language
