from collections.abc import Mapping
from typing import Any, Literal, Self

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator

PROFILE_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,39}$"
DEFAULT_PROFILE_ID = "technology"
DEFAULT_PROFILE_NAME = "Technology"
FORMER_DEFAULT_PROFILE = ("linux", "Linux", True)
REMOVED_SIDEBAR_ITEMS = {"favorites"}


def upgrade_document(document: Mapping[str, Any]) -> dict[str, Any]:
    upgraded = dict(document)
    interface = upgraded.get("ui")
    if isinstance(interface, Mapping):
        hidden = interface.get("hidden_sidebar")
        if isinstance(hidden, list):
            kept = [item for item in hidden if item not in REMOVED_SIDEBAR_ITEMS]
            upgraded["ui"] = {**interface, "hidden_sidebar": kept}
    if "profiles" in upgraded:
        upgraded["profiles"] = [_renamed_default(item) for item in upgraded["profiles"]]
        return upgraded
    names = [
        item["name"]
        for item in upgraded.get("sources", [])
        if isinstance(item, Mapping) and "name" in item
    ]
    upgraded["profiles"] = [
        {
            "id": DEFAULT_PROFILE_ID,
            "name": DEFAULT_PROFILE_NAME,
            "catalog": True,
            "sources": names,
            "tags": upgraded.pop("tags", []),
        }
    ]
    return upgraded


def _renamed_default(profile: Any) -> Any:
    if not isinstance(profile, Mapping):
        return profile
    identity = (profile.get("id"), profile.get("name"), profile.get("catalog"))
    if identity != FORMER_DEFAULT_PROFILE:
        return profile
    return {**profile, "id": DEFAULT_PROFILE_ID, "name": DEFAULT_PROFILE_NAME}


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


class ProfileConfig(StrictModel):
    id: str = Field(pattern=PROFILE_ID_PATTERN)
    name: str = Field(min_length=1, max_length=60)
    catalog: bool = False
    sources: list[str] = Field(default_factory=list)
    without: list[str] = Field(default_factory=list)
    tags: list[TagConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def ensure_unique_tags(self) -> Self:
        names = [tag.name.casefold() for tag in self.tags]
        if len(names) != len(set(names)):
            raise ValueError("tag names must be unique within a profile")
        return self


def default_profile() -> ProfileConfig:
    return ProfileConfig(id=DEFAULT_PROFILE_ID, name=DEFAULT_PROFILE_NAME, catalog=True)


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
    profiles: list[ProfileConfig] = Field(
        default_factory=lambda: [default_profile()], min_length=1
    )
    sources: list[SourceConfig] = Field(default_factory=list)
    disabled_sources: list[str] = Field(default_factory=list)

    def profile(self, profile_id: str) -> ProfileConfig | None:
        return next((item for item in self.profiles if item.id == profile_id), None)

    @model_validator(mode="after")
    def ensure_unique_names(self) -> Self:
        profile_ids = [profile.id for profile in self.profiles]
        profile_names = [profile.name.casefold() for profile in self.profiles]
        source_names = [source.name.casefold() for source in self.sources]
        if len(profile_ids) != len(set(profile_ids)):
            raise ValueError("profile ids must be unique")
        if len(profile_names) != len(set(profile_names)):
            raise ValueError("profile names must be unique")
        if len(source_names) != len(set(source_names)):
            raise ValueError("source names must be unique")
        return self
