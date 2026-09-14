"""权益接口 Schema。
功能：定义用户权益查询的稳定响应结构。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EntitlementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    benefit_code: str
    remaining_credits: int
    unlimited: bool = False
    expires_at: datetime | None
