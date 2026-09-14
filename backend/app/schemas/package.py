"""套餐管理 API Schema。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PackageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    amount_cents: int
    credits: int
    description: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CreatePackageRequest(BaseModel):
    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1, max_length=80)
    amount_cents: int = Field(ge=1, le=10_000_000)
    credits: int = Field(ge=1, le=100_000)
    description: str = Field(min_length=1, max_length=500)
    is_active: bool = True


class UpdatePackageRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    amount_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    credits: int | None = Field(default=None, ge=1, le=100_000)
    description: str | None = Field(default=None, min_length=1, max_length=500)
    is_active: bool | None = None
