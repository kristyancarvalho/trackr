from typing import Literal, Self

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CollectionConfig(StrictModel):
    interval_minutes: int = Field(default=30, ge=10)
    concurrent_requests: int = Field(default=8, ge=1, le=8)
    timeout_seconds: int = Field(default=20, ge=1, le=20)
    max_response_bytes: int = Field(default=5_000_000, ge=1, le=5_000_000)
    max_image_bytes: int = Field(default=10_000_000, ge=1, le=10_000_000)
    first_collection_days: int = Field(default=7, ge=1, le=7)


class RetentionConfig(StrictModel):
    days: int = Field(default=7, ge=1)
    purged_hash_days: Literal[90] = 90


class RankingConfig(StrictModel):
    min_score: int = Field(default=20, ge=0, le=100)
    ai_rerank: bool = False
    max_ai_articles_day: int = Field(default=100, ge=0, le=100)


class TranslationConfig(StrictModel):
    target_language: str = Field(default="pt-BR", min_length=2, max_length=35)
    provider: str | None = None
    model: str | None = None


class ProviderConfig(StrictModel):
    api_key_env: str = Field(min_length=1)
    base_url: AnyHttpUrl | None = None


SidebarItem = Literal[
    "new",
    "saved",
    "favorites",
    "annotated",
    "all",
    "history",
    "tags",
    "sources",
    "languages",
]


class UiConfig(StrictModel):
    language: str = "system"
    notifications: bool = True
    background: bool = False
    hidden_sidebar: list[SidebarItem] = Field(default_factory=list)


class TagConfig(StrictModel):
    name: str = Field(min_length=1, max_length=80)
    keywords: list[str] = Field(default_factory=list)


class SourceConfig(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    url: AnyHttpUrl
    language: str = Field(default="en", min_length=2, max_length=35)
    category: str = Field(default="news", min_length=1, max_length=80)
    weight: float = Field(default=1.0, ge=0, le=1)
    enabled: bool = True


class AppConfig(StrictModel):
    collection: CollectionConfig = Field(default_factory=CollectionConfig)
    retention: RetentionConfig = Field(default_factory=RetentionConfig)
    ranking: RankingConfig = Field(default_factory=RankingConfig)
    translation: TranslationConfig = Field(default_factory=TranslationConfig)
    providers: dict[str, ProviderConfig] = Field(default_factory=dict)
    ui: UiConfig = Field(default_factory=UiConfig)
    tags: list[TagConfig] = Field(default_factory=list)
    sources: list[SourceConfig] = Field(default_factory=list)
    disabled_sources: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def ensure_unique_names(self) -> Self:
        tag_names = [tag.name.casefold() for tag in self.tags]
        source_names = [source.name.casefold() for source in self.sources]
        if len(tag_names) != len(set(tag_names)):
            raise ValueError("tag names must be unique")
        if len(source_names) != len(set(source_names)):
            raise ValueError("source names must be unique")
        return self
