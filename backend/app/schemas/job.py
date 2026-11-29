from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import EmploymentType, ExperienceLevel


class RequirementIn(BaseModel):
    text: str = Field(min_length=2, max_length=500)
    is_essential: bool = True


class RequirementOut(BaseModel):
    id: str
    text: str
    is_essential: bool


def _check_requirements(value: list[RequirementIn] | None) -> list[RequirementIn] | None:
    if value is None:
        return value
    if not 1 <= len(value) <= 20:
        raise ValueError("A job needs between 1 and 20 requirements")
    if not any(item.is_essential for item in value):
        raise ValueError("At least one requirement must be essential")
    return value


class JobCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=10)
    location: str | None = Field(default=None, max_length=150)
    employment_type: EmploymentType
    experience_level: ExperienceLevel
    requirements: list[RequirementIn]

    @field_validator("requirements")
    @classmethod
    def validate_requirements(cls, value):
        return _check_requirements(value)


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, min_length=10)
    location: str | None = Field(default=None, max_length=150)
    employment_type: EmploymentType | None = None
    experience_level: ExperienceLevel | None = None
    requirements: list[RequirementIn] | None = None

    @field_validator("requirements")
    @classmethod
    def validate_requirements(cls, value):
        return _check_requirements(value)


class JobOut(BaseModel):
    id: int
    title: str
    description: str
    location: str | None
    employment_type: str
    experience_level: str
    requirements: list[RequirementOut]
    status: str
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None
    application_count: int | None = None  # recruiter only
