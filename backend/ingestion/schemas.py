from typing import Any
from pydantic import BaseModel, Field, ConfigDict

class ExtractedTable(BaseModel):
    model_config = ConfigDict(extra="ignore")
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    caption: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

class ExtractedPage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    page_number: int = Field(ge=1)
    text: str = ""
    tables: list[ExtractedTable] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    provider: str = "native"
    warnings: list[str] = Field(default_factory=list)

class ExtractedDocument(BaseModel):
    model_config = ConfigDict(extra="ignore")
    filename: str
    pages: list[ExtractedPage] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    provider_used: str = "native"
    fallback_triggered: bool = False
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
