"""简历仓储。
功能：封装简历记录的创建、按用户查询、归属查询和解析状态更新。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.resume import Resume


def create(
    db: Session,
    *,
    user_id: int,
    original_filename: str,
    storage_key: str,
    storage_backend: str,
    content_type: str,
    file_size: int,
) -> Resume:
    resume = Resume(
        user_id=user_id,
        original_filename=original_filename,
        storage_key=storage_key,
        storage_backend=storage_backend,
        content_type=content_type,
        file_size=file_size,
    )
    db.add(resume)
    return resume


def get_by_id_for_user(db: Session, resume_id: int, user_id: int) -> Resume | None:
    return db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id))


def list_for_user(db: Session, user_id: int) -> list[Resume]:
    return list(
        db.scalars(select(Resume).where(Resume.user_id == user_id).order_by(Resume.id.desc())).all()
    )


def get_by_id(db: Session, resume_id: int) -> Resume | None:
    return db.get(Resume, resume_id)
