"""管理员初始化服务。
功能：仅由服务器环境变量指定初始管理员，杜绝注册接口自行提权。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.user import User


def ensure_configured_admin(db: Session) -> None:
    """创建或提升由 ADMIN_EMAIL 指定的管理员账号。"""

    settings = get_settings()
    email = settings.admin_email.strip().lower()
    if not email:
        return
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        password = settings.admin_password
        if len(password) < 8:
            return
        user = User(
            email=email,
            display_name="系统管理员",
            password_hash=hash_password(password),
            role="admin",
        )
        db.add(user)
    elif user.role != "admin":
        user.role = "admin"
    db.commit()
