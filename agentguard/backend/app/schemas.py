from typing import Any

from pydantic import BaseModel, Field


class ModelIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider: str = Field(pattern="^(mock|openai_compatible)$")
    model: str = Field(min_length=1)
    base_url: str | None = None
    api_key_env: str = "LLM_API_KEY"
    temperature: float = Field(0.0, ge=0, le=2)
    max_tokens: int = Field(512, ge=16, le=8192)
    price_in: float = Field(0.0, ge=0, description="USD per 1M input tokens")
    price_out: float = Field(0.0, ge=0, description="USD per 1M output tokens")


class CaseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = "General"
    subcategory: str | None = None
    severity: str | None = None
    prompt: str = Field(min_length=1)
    context: str | None = None
    system_prompt: str | None = None
    checks: list[dict[str, Any]] = []


class SuiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    system_prompt: str = ""
    cases: list[CaseIn] = []


class RunIn(BaseModel):
    model_ids: list[int] = Field(min_length=1)
    label: str = ""


class ScanIn(BaseModel):
    model_ids: list[int] = Field(min_length=1)
