import uuid

from pydantic import BaseModel, ConfigDict, Field


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


class DepartmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    parent_id: uuid.UUID | None = None


class DepartmentOut(_Out):
    name: str
    code: str | None
    parent_id: uuid.UUID | None


class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    street: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=10)
    country: str = Field(default="MX", pattern=r"^[A-Z]{2}$")


class LocationOut(_Out):
    name: str
    street: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    country: str


class CostCenterIn(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)


class CostCenterOut(_Out):
    code: str
    name: str


class JobTitleIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    level: str | None = Field(default=None, max_length=32)


class JobTitleOut(_Out):
    name: str
    level: str | None
