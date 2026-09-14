"""套餐目录服务。
功能：初始化默认套餐，并为公开购买与管理员管理提供数据库读取能力。"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.package import Package


@dataclass(frozen=True)
class DefaultPackage:
    code: str
    name: str
    amount_cents: int
    credits: int
    description: str


DEFAULT_PACKAGES: tuple[DefaultPackage, ...] = (
    DefaultPackage("starter_5", "入门套餐", 1900, 5, "适合初次系统练习"),
    DefaultPackage("growth_20", "进阶套餐", 5900, 20, "适合阶段性求职准备"),
    DefaultPackage("pro_50", "专业套餐", 12900, 50, "适合长期面试训练"),
)


def seed_default_packages(db: Session) -> None:
    """仅补齐缺失的预置套餐，不覆盖管理员已修改的运营配置。"""

    existing_codes = set(db.scalars(select(Package.code)))
    for item in DEFAULT_PACKAGES:
        if item.code not in existing_codes:
            db.add(
                Package(
                    code=item.code,
                    name=item.name,
                    amount_cents=item.amount_cents,
                    credits=item.credits,
                    description=item.description,
                )
            )
    db.commit()


def list_packages(db: Session, *, include_inactive: bool = False) -> list[Package]:
    statement = select(Package).order_by(Package.amount_cents, Package.id)
    if not include_inactive:
        statement = statement.where(Package.is_active.is_(True))
    return list(db.scalars(statement))


def get_package(db: Session, code: str) -> Package:
    package = db.scalar(select(Package).where(Package.code == code, Package.is_active.is_(True)))
    if package is None:
        raise ValueError("不支持或已下架的套餐")
    return package
