"""Alert mail: what it says, and that it really goes out over SMTP."""

import base64
import email
import email.policy
import socket
import socketserver
import threading

import pytest
from pydantic import SecretStr

from folio_server.config import Settings
from folio_server.jobs.alerts import MailError, SmtpMailer, compose, mailer_from


def settings(**extra) -> Settings:
    return Settings(
        server_database_url=SecretStr("postgresql://unused"),
        **extra,
    )


class FakeSmtp(socketserver.StreamRequestHandler):
    """Speaks just enough SMTP for smtplib: greeting, EHLO, AUTH PLAIN, one message."""

    def say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        box = self.server.box
        self.say("220 fake ESMTP")
        while True:
            line = self.rfile.readline().decode(errors="replace").strip()
            verb = line.split(" ")[0].upper()
            if verb in ("EHLO", "HELO"):
                self.wfile.write(b"250-fake\r\n250 AUTH PLAIN\r\n")
            elif verb == "AUTH":
                box["auth"] = base64.b64decode(line.split(" ")[2]).decode().split("\0")[1:]
                self.say("235 ok")
            elif verb == "DATA":
                self.say("354 go on")
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    data += self.rfile.readline()
                box["messages"].append(data[:-5])
                self.say("250 queued")
            elif verb == "QUIT" or not line:
                self.say("221 bye")
                return
            else:
                box.setdefault("commands", []).append(line)
                self.say("250 ok")


@pytest.fixture
def smtp():
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeSmtp)
    server.daemon_threads = True
    server.box = {"messages": []}
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def account(port: int, **extra) -> Settings:
    return settings(
        alert_email_to="me@example.com",
        alert_smtp_user="alerts@example.com",
        alert_smtp_password=SecretStr("abcd efgh ijkl mnop"),
        alert_smtp_host="127.0.0.1",
        alert_smtp_port=port,
        alert_smtp_security="none",
        **extra,
    )


async def test_a_mail_goes_out_with_its_korean_subject_and_body(smtp):
    mailer = SmtpMailer(account(smtp.server_address[1]))
    subject, body = compose("job", "mem0 백업", "missed", "11-19 21:15에 돌아야 했는데 소식이 없습니다.", "https://folio.test")
    await mailer.send(subject, body)

    (raw,) = smtp.box["messages"]
    message = email.message_from_bytes(raw, policy=email.policy.default)
    assert message["Subject"] == "[folio] mem0 백업 놓침"
    assert message["To"] == "me@example.com"
    assert message["From"] == "folio <alerts@example.com>"
    text = message.get_content()
    assert "mem0 백업: 놓침" in text and "11-19 21:15에 돌아야 했는데" in text
    assert "화면에서 보기: https://folio.test/jobs" in text
    # Google shows an app password in groups of four; the spaces are not part of it.
    assert smtp.box["auth"] == ["alerts@example.com", "abcdefghijklmnop"]
    assert any(c.lower().startswith("rcpt to:<me@example.com>") for c in smtp.box["commands"])


async def test_a_server_that_cannot_be_reached_is_a_mail_error_and_says_no_secret():
    with socket.socket() as probe:  # a port nothing listens on
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    mailer = SmtpMailer(account(port))
    with pytest.raises(MailError) as caught:
        await mailer.send("s", "b")
    assert "abcd" not in str(caught.value) and "abcd" not in repr(caught.value.__cause__)


def test_mail_is_off_until_the_address_the_account_and_the_password_are_set():
    assert mailer_from(settings()) is None
    assert mailer_from(settings(alert_email_to="me@example.com")) is None
    assert mailer_from(settings(alert_email_to="me@example.com", alert_smtp_user="me@example.com")) is None
    ready = settings(
        alert_email_to="me@example.com",
        alert_smtp_user="me@example.com",
        alert_smtp_password=SecretStr("abcd efgh ijkl mnop"),
    )
    assert isinstance(mailer_from(ready), SmtpMailer)


def test_the_password_never_shows_in_the_settings():
    ready = settings(alert_smtp_password=SecretStr("abcd efgh ijkl mnop"))
    assert "abcd" not in repr(ready) and "abcd" not in str(ready.model_dump())


@pytest.mark.parametrize(
    "kind,state,subject",
    [
        ("job", "failed", "[folio] mem0 백업 실패"),
        ("job", "missed", "[folio] mem0 백업 놓침"),
        ("job", "stuck", "[folio] mem0 백업 멈춤"),
        ("job", "ok", "[folio] mem0 백업 복구"),
        ("host", "lost", "[folio] mem0 백업 연락 끊김"),
        ("host", "ok", "[folio] mem0 백업 연락 복구"),
    ],
)
def test_subjects(kind, state, subject):
    assert compose(kind, "mem0 백업", state, None, "https://folio.test/")[0] == subject


def test_a_mail_without_detail_still_points_at_the_screen():
    _, body = compose("host", "오라클", "ok", None, "https://folio.test/")
    assert body == "오라클: 연락 복구\n\n화면에서 보기: https://folio.test/jobs\n"
