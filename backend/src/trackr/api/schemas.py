from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ArticlePatch(StrictRequest):
    read: bool | None = None
    saved: bool | None = None


class SourceCreate(StrictRequest):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=2048)
    language: str = Field(default="en", min_length=2, max_length=35)
    category: str = Field(default="news", min_length=1, max_length=80)
    weight: float = Field(default=1.0, ge=0, le=1)
    enabled: bool = True
    profile: str | None = Field(default=None, max_length=40)


class SourcePatch(StrictRequest):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    language: str | None = Field(default=None, min_length=2, max_length=35)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    weight: float | None = Field(default=None, ge=0, le=1)
    enabled: bool | None = None


class TagCreate(StrictRequest):
    name: str = Field(min_length=1, max_length=80)
    keywords: list[str] = Field(default_factory=list)
    profile: str | None = Field(default=None, max_length=40)


class ProfileName(StrictRequest):
    name: str = Field(min_length=1, max_length=60)


class OpmlImport(StrictRequest):
    content: str = Field(min_length=1, max_length=1_000_000)


class TagPatch(StrictRequest):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    keywords: list[str] | None = None


class HighlightCreate(StrictRequest):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    quoted_text: str = Field(min_length=1, max_length=5000)
    context: str = Field(default="", max_length=5000)
    color: Literal["yellow", "green", "blue", "red", "purple", "gray"] = "yellow"
    translation_id: int | None = Field(default=None, ge=1)


class HighlightPatch(StrictRequest):
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    quoted_text: str | None = Field(default=None, min_length=1, max_length=5000)
    context: str | None = Field(default=None, max_length=5000)
    color: Literal["yellow", "green", "blue", "red", "purple", "gray"] | None = None


class NoteCreate(StrictRequest):
    markdown: str = Field(min_length=1, max_length=20000)
    highlight_id: int | None = Field(default=None, ge=1)


class NotePatch(StrictRequest):
    markdown: str | None = Field(default=None, min_length=1, max_length=20000)
    highlight_id: int | None = Field(default=None, ge=1)


class TranslationCreate(StrictRequest):
    language: str = Field(min_length=2, max_length=35)
