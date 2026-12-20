"""Mail about a scheduled job or a machine: one when its state changes, none while it stays."""

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from folio_server.config import Settings

logger = logging.getLogger(__name__)
TIMEOUT = 20.0

JOB_LABELS = {"failed": "실패", "missed": "놓침", "stuck": "멈춤", "ok": "복구"}
HOST_LABELS = {"lost": "연락 끊김", "ok": "연락 복구"}


class MailError(Exception):
    """The mail did not go out. It is tried again at the next look."""


class Mailer(Protocol):
    async def send(self, subject: str, body: str) -> None: ...


class SmtpMailer:
    def __init__(self, settings: Settings):
        self._host = settings.alert_smtp_host
        self._port = settings.alert_smtp_port
        self._security = settings.alert_smtp_security
        self._user = settings.alert_smtp_user
        # Google shows an app password in groups of four; the spaces are not part of it.
        self._password = "".join(settings.alert_smtp_password.get_secret_value().split())
        self._to = settings.alert_email_to

    def _send(self, message: EmailMessage) -> None:
        if self._security == "ssl":
            server = smtplib.SMTP_SSL(self._host, self._port, timeout=TIMEOUT, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(self._host, self._port, timeout=TIMEOUT)
        with server:
            if self._security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if self._password:
                server.login(self._user, self._password)
            server.send_message(message)

    async def send(self, subject: str, body: str) -> None:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = f"folio <{self._user}>"
        message["To"] = self._to
        message.set_content(body)
        try:
            await asyncio.to_thread(self._send, message)
        except (OSError, smtplib.SMTPException) as e:
            # The exception text can carry what the server said, never the password.
            raise MailError(type(e).__name__) from e


def mailer_from(settings: Settings) -> Mailer | None:
    """None until the address, the account and its password are all set."""
    ready = settings.alert_email_to and settings.alert_smtp_user
    if settings.alert_smtp_security != "none":
        ready = ready and settings.alert_smtp_password.get_secret_value()
    return SmtpMailer(settings) if ready else None


def compose(kind: str, name: str, state: str, detail: str | None, public_url: str) -> tuple[str, str]:
    """`kind` is "job" or "host". The detail was written when the state changed."""
    label = (JOB_LABELS if kind == "job" else HOST_LABELS).get(state, state)
    lines = [f"{name}: {label}", ""]
    if detail:
        lines += [detail, ""]
    lines.append(f"화면에서 보기: {public_url.rstrip('/')}/jobs")
    return f"[folio] {name} {label}", "\n".join(lines) + "\n"
