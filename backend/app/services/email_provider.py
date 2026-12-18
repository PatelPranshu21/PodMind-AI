from abc import ABC, abstractmethod
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import smtplib

from app.core.config import get_settings


class EmailDeliveryError(Exception):
    def __init__(self, message: str, permanent: bool = False) -> None:
        super().__init__(message)
        self.permanent = permanent


class EmailProvider(ABC):
    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> str:
        """Send an email and return a provider message ID."""
        raise NotImplementedError


class SMTPEmailProvider(EmailProvider):
    def is_configured(self) -> bool:
        settings = get_settings()
        return bool(settings.SMTP_HOST.strip() and settings.SMTP_FROM_EMAIL.strip())

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> str:
        settings = get_settings()
        if not settings.EMAIL_ENABLED:
            raise EmailDeliveryError("Email delivery is disabled (EMAIL_ENABLED=false).", permanent=True)
        if not self.is_configured():
            raise EmailDeliveryError("SMTP is not configured (SMTP_HOST missing).", permanent=True)

        msg = EmailMessage()
        message_id = make_msgid(domain="podmind.local")
        msg["Message-ID"] = message_id
        msg["Subject"] = subject
        msg["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_FROM_EMAIL))
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return message_id
        except smtplib.SMTPRecipientsRefused as exc:
            raise EmailDeliveryError(f"Recipient refused: {exc}", permanent=True)
        except smtplib.SMTPAuthenticationError:
            raise EmailDeliveryError("SMTP authentication failed.", permanent=True)
        except smtplib.SMTPResponseException as exc:
            is_permanent = 500 <= exc.smtp_code < 600
            raise EmailDeliveryError(
                f"SMTP error {exc.smtp_code}: {exc.smtp_error}", permanent=is_permanent
            )
        except (smtplib.SMTPException, OSError) as exc:
            raise EmailDeliveryError(f"Temporary SMTP connection failure: {exc}", permanent=False)


email_provider: EmailProvider = SMTPEmailProvider()
