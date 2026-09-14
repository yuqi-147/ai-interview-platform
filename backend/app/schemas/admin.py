"""管理员运营接口 Schema。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr


class AdminDashboardResponse(BaseModel):
    registered_user_count: int
    paid_order_count: int
    paid_order_amount_cents: int


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    display_name: str
    role: Literal["user", "admin"]
    is_active: bool
    created_at: datetime


class UpdateAdminUserRequest(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


class AdminOrderResponse(BaseModel):
    order_no: str
    package_code: str
    amount_cents: int
    credits: int
    status: str
    created_at: datetime
    paid_at: datetime | None
    user_id: int
    user_email: EmailStr
    user_display_name: str


class AdminUserPageResponse(BaseModel):
    items: list[AdminUserResponse]
    total: int
    offset: int
    limit: int


class AdminOrderPageResponse(BaseModel):
    items: list[AdminOrderResponse]
    total: int
    offset: int
    limit: int


class AdminOutboxEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_key: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    correlation_id: str | None
    status: str
    attempts: int
    last_error: str | None
    available_at: datetime
    processing_started_at: datetime | None
    published_at: datetime | None
    created_at: datetime


class AdminOutboxEventPageResponse(BaseModel):
    items: list[AdminOutboxEventResponse]
    total: int
    offset: int
    limit: int
