from pydantic import BaseModel, Field, field_validator


class RetrievedChunk(BaseModel):
    content: str = Field(min_length=1)
    title: str = Field(min_length=1)
    path: str = Field(min_length=1)
    score: float | None = Field(default=None, ge=0.0, le=1.0)


class SourceItem(BaseModel):
    title: str
    url: str
    path: str
    score: float | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("Вопрос не может быть пустым")
        return text


class AskResponse(BaseModel):
    answer: str
    sources: list[SourceItem] = Field(default_factory=list)
    found_in_kb: bool
    provider: str
    model: str


class HealthResponse(BaseModel):
    status: str
    provider: str
    model: str
    site_base_url: str
    rag_mode: str
