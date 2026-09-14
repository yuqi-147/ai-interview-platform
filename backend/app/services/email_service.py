"""邮件发送服务。
功能：通过可选 SMTP 配置发送一次性密码重置链接；未配置时不尝试外发。
"""

import logging
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def send_password_reset_email(recipient: str, token: str) -> bool:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from_email:
        return False
    separator = "&" if "?" in settings.password_reset_url else "?"
    reset_link = f"{settings.password_reset_url}{separator}{urlencode({'token': token})}"
    message = EmailMessage()
    message["Subject"] = "面试罗盘 · 重置密码"
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message.set_content(
        "你正在重置面试罗盘账户密码。\n\n"
        f"请在 {settings.password_reset_expire_minutes} 分钟内打开以下链接：\n"
        f"{reset_link}\n\n"
        "如果不是你本人操作，请忽略本邮件。"
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as client:
            if settings.smtp_use_tls:
                client.starttls()
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Failed to send password reset email")
        return False
