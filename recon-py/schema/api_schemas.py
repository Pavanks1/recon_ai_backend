from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RuleSetCreate(BaseModel):
    ruleset_name: str = Field(min_length=1, max_length=128)
    rules: str = ""
    default_rules: str | None = None
    created_by: str | None = Field(default=None, max_length=320)

    @field_validator("ruleset_name")
    @classmethod
    def validate_ruleset_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Rule set name cannot be blank.")
        return value


class RuleSetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ruleset_name: str | None = Field(default=None, min_length=1, max_length=128)
    rules: str | None = None
    default_rules: str | None = None
    updated_by: str | None = Field(default=None, max_length=320)

    @field_validator("ruleset_name")
    @classmethod
    def validate_ruleset_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Rule set name cannot be blank.")
        return value


class RuleSetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ruleset_id: str
    ruleset_name: str
    rules: str
    default_rules: str
    created_by: str | None
    updated_by: str | None
    created_at: datetime
    updated_at: datetime


class ConfigUpdate(BaseModel):
    active_ocr: str | None = None
    active_llm: str | None = None
    active_model: str | None = Field(default=None, max_length=128)
    mismatch_threshold: float | None = Field(default=None, ge=0, le=1)
