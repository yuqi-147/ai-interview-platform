"""SQLAlchemy 模型基类。
功能：为全部领域模型提供统一 Declarative Base 元数据。"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
