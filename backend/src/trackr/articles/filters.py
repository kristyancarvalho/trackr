from pydantic import BaseModel, ConfigDict, Field


class ArticleFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = None
    profile: str | None = None
    tag: str | None = None
    source: int | None = None
    language: str | None = None
    saved: bool | None = None
    unread: bool | None = None
    annotated: bool | None = None
    history: bool | None = None
    min_score: int | None = Field(default=None, ge=0, le=100)
    cursor: int | None = Field(default=None, ge=1)
    limit: int = Field(default=30, ge=1, le=100)
    default_min_score: int = Field(default=0, exclude=True)

    @property
    def keeps_orphans(self) -> bool:
        return bool(self.saved or self.annotated or self.history)

    @property
    def threshold(self) -> int:
        if self.min_score is not None:
            return self.min_score
        if self.keeps_orphans:
            return 0
        return self.default_min_score
