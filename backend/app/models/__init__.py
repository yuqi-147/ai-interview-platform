"""领域模型注册模块。
功能：集中导入全部 SQLAlchemy 模型，保证开发建表与 Alembic 能收集完整元数据。"""

from app.models.entitlement import Entitlement, EntitlementTransaction
from app.models.interview import (
    Interview,
    InterviewAnswer,
    InterviewQuestion,
    InterviewReport,
    InterviewTask,
)
from app.models.order import Order
from app.models.outbox import OutboxEvent
from app.models.package import Package
from app.models.password_reset import PasswordResetToken
from app.models.question_bank import QuestionBankItem
from app.models.report_share import ReportShare
from app.models.resume import Resume
from app.models.user import User

__all__ = [
    "Entitlement",
    "EntitlementTransaction",
    "Interview",
    "InterviewAnswer",
    "InterviewQuestion",
    "InterviewReport",
    "InterviewTask",
    "Order",
    "PasswordResetToken",
    "OutboxEvent",
    "Package",
    "QuestionBankItem",
    "ReportShare",
    "Resume",
    "User",
]
