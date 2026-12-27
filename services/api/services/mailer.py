"""
Sending email over SMTP, which every email provider supports.

`queue_email` belongs to the caller's database transaction: the message goes out
after the commit, in the background, and not at all if the transaction fails.
Without SMTP settings it does nothing, so the app works the same without email.
"""
import logging
import smtplib
import ssl
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from html import escape
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.orm import Session as SASession
from sqlmodel import Session

from config import settings

logger = logging.getLogger(__name__)

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="email")
_QUEUE = "queued_emails"
RETRY_WAITS = (5, 30)  # seconds before the second and third attempt
TIMEOUT = 15


def build_email(to: str, subject: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> EmailMessage:
    """The same content as plain text and as simple HTML. `button` is a label and a URL."""
    message = EmailMessage()
    message["From"], message["To"] = settings.email_sender, to
    message["Subject"] = " ".join(subject.split())[:200]  # product names may hold line breaks, headers may not
    message.set_content("\n\n".join([*paragraphs, *([f"{button[0]}: {button[1]}"] if button else []), "AgentSetu"]))
    body = "".join(f'<p style="margin:0 0 16px">{escape(p)}</p>' for p in paragraphs)
    if button:
        body += (
            f'<p style="margin:24px 0"><a href="{escape(button[1])}" style="background:#2E8B74;color:#fff;'
            f'padding:12px 22px;border-radius:12px;text-decoration:none;font-weight:600">{escape(button[0])}</a></p>'
        )
    message.add_alternative(
        '<div style="font:15px/1.5 system-ui,sans-serif;color:#1c2b27;max-width:520px;margin:auto;padding:24px">'
        f'{body}<p style="color:#7b8b86;font-size:13px">AgentSetu</p></div>', subtype="html",
    )
    return message


def queue_email(
    session: Session, to: str, subject: str, paragraphs: list[str], button: tuple[str, str] | None = None,
) -> None:
    """Send an email once the caller commits."""
    if settings.email_configured and not to.endswith(".invalid"):  # demo accounts have no real address
        session.connection()  # open the transaction, so that a rollback is noticed
        session.info.setdefault(_QUEUE, []).append(build_email(to, subject, paragraphs, button))


@event.listens_for(SASession, "after_commit")
def _send_queued(session: SASession) -> None:
    for message in session.info.pop(_QUEUE, []):
        _pool.submit(deliver, message)


@event.listens_for(SASession, "after_rollback")
def _drop_queued(session: SASession) -> None:
    session.info.pop(_QUEUE, None)


def deliver(message: EmailMessage) -> bool:
    """Send now, trying again if the server is unavailable. Logs never contain the address or the text."""
    for wait in (0, *RETRY_WAITS):
        time.sleep(wait)
        try:
            _transmit(message)
            return True
        except smtplib.SMTPRecipientsRefused:
            logger.warning("Email refused: the address does not exist")
            return False
        except Exception as e:
            logger.warning("Email not sent: %s", type(e).__name__)
    logger.error("Email given up after %s attempts", 1 + len(RETRY_WAITS))
    return False


def _transmit(message: EmailMessage) -> None:
    if settings.email_file_dir:  # local development: look at the emails instead of sending them
        folder = Path(settings.email_file_dir)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{time.time_ns()}-{uuid.uuid4().hex[:6]}.eml").write_bytes(message.as_bytes())
        return
    tls = ssl.create_default_context()
    if settings.smtp_port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT, context=tls)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT)
    with server:
        if settings.smtp_port != 465 and settings.smtp_starttls:
            server.starttls(context=tls)
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(message)
