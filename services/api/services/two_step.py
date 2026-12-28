"""Codes from an authenticator app (TOTP, RFC 6238) and recovery codes."""
import base64
import hashlib
import hmac
import secrets
import time
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete
from sqlmodel import Session, col, func, select, update

from config import settings
from database import one_at_a_time, run_update
from errors import APIError
from models.two_step import RecoveryCode, TwoStep
from models.user import User
from services.mailer import queue_email
from utils.crypto import decrypt, encrypt
from utils.time import utc_now

STEP_SECONDS = 30
RECOVERY_CODES = 10
MAX_FAILURES = 10
LOCK = timedelta(minutes=15)
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # without letters that look like others


def totp(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _find(session: Session, user: User) -> TwoStep | None:
    return session.exec(select(TwoStep).where(TwoStep.user_id == user.user_id)).first()


def _enabled(session: Session, user: User) -> TwoStep:
    row = _find(session, user)
    if not row or not row.enabled_at:
        raise APIError("TWO_STEP_OFF", "Two-step sign-in is off.", 409)
    return row


def status(session: Session, user: User) -> dict:
    row = _find(session, user)
    left = session.exec(select(func.count()).select_from(RecoveryCode).where(RecoveryCode.user_id == user.user_id)).one()
    return {"enabled": bool(row and row.enabled_at), "recovery_codes_left": left}


def start(session: Session, user: User) -> dict:
    """A new secret for the app. Nothing changes at sign-in until `confirm`."""
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    row = _find(session, user) or TwoStep(user_id=user.user_id, secret="")
    if row.enabled_at:
        raise APIError("TWO_STEP_ON", "Two-step sign-in is already on.", 409)
    row.secret, row.last_step = encrypt(secret), 0
    with one_at_a_time(session):
        session.add(row)
        session.commit()
    label = quote(f"AgentSetu:{user.email}", safe="")
    return {"secret": secret, "uri": f"otpauth://totp/{label}?secret={secret}&issuer=AgentSetu"}


def confirm(session: Session, user: User, code: str) -> list[str]:
    """Turn it on, once the app shows the right code. Returns the recovery codes."""
    row = _find(session, user)
    if not row:
        raise APIError("TWO_STEP_OFF", "Start the setup first.", 409)
    if row.enabled_at:
        raise APIError("TWO_STEP_ON", "Two-step sign-in is already on.", 409)
    _use_code(session, row, code)
    run_update(session, update(TwoStep).where(TwoStep.id == row.id).values(enabled_at=utc_now()))
    codes = _new_codes(session, user)
    _tell(session, user, "Two-step sign-in is on", "Signing in to your account now needs a code from your authenticator app.")
    session.commit()
    return codes


def renew_codes(session: Session, user: User, code: str) -> list[str]:
    _use_code(session, _enabled(session, user), code)
    codes = _new_codes(session, user)
    session.commit()
    return codes


def disable(session: Session, user: User, code: str) -> None:
    _use_code(session, _enabled(session, user), code)
    remove(session, user)
    session.commit()


def remove(session: Session, user: User) -> None:
    """The caller commits."""
    run_update(session, delete(RecoveryCode).where(col(RecoveryCode.user_id) == user.user_id))
    if run_update(session, delete(TwoStep).where(col(TwoStep.user_id) == user.user_id)):
        _tell(session, user, "Two-step sign-in is off", "Your password alone is now enough to sign in to your account.")


def check_sign_in(session: Session, user: User, code: str) -> None:
    """The caller has checked the password, and commits."""
    row = _find(session, user)
    if not row or not row.enabled_at:
        return
    if not code.strip():
        raise APIError("TWO_STEP_REQUIRED", "Enter the code from your authenticator app.", 401)
    if _use_code(session, row, code):
        left = status(session, user)["recovery_codes_left"]
        _tell(session, user, "A recovery code was used",
              f"Someone signed in to your account with a recovery code. You have {left} left.")


def _use_code(session: Session, row: TwoStep, typed: str) -> bool:
    """Use up a code, or raise. True if it was a recovery code."""
    if row.locked_until and row.locked_until > utc_now():
        raise APIError("TWO_STEP_LOCKED", "Too many wrong codes. Please try again in 15 minutes.", 429)
    code = "".join(typed.split()).replace("-", "").lower()
    recovery = len(code) != 6
    # Conditional changes, so one code never works twice, not even at the same moment.
    if recovery:
        used = run_update(session, delete(RecoveryCode).where(
            col(RecoveryCode.user_id) == row.user_id, col(RecoveryCode.code_hash) == _hash(code)))
    else:
        used = 0
        step = _matching_step(row, code)
        if step:
            used = run_update(session, update(TwoStep).where(TwoStep.id == row.id, TwoStep.last_step < step)
                              .values(last_step=step))
    if used:
        run_update(session, update(TwoStep).where(TwoStep.id == row.id).values(failures=0, locked_until=None))
        return recovery
    run_update(session, update(TwoStep).where(TwoStep.id == row.id).values(failures=TwoStep.failures + 1))
    run_update(session, update(TwoStep).where(TwoStep.id == row.id, TwoStep.failures >= MAX_FAILURES)
               .values(failures=0, locked_until=utc_now() + LOCK))
    session.commit()
    raise APIError("INVALID_CODE", "That code is not correct or was already used. Wait for the next one and try again.", 400)


def _matching_step(row: TwoStep, code: str) -> int:
    secret = decrypt(row.secret)
    if secret is None:
        raise APIError("TWO_STEP_UNREADABLE", "The server's key was changed. Use a recovery code, or ask support for help.", 409)
    now = int(time.time()) // STEP_SECONDS
    for step in (now, now - 1, now + 1):  # clocks differ a little
        if hmac.compare_digest(totp(secret, step).encode(), code.encode()):
            return step
    return 0


def _new_codes(session: Session, user: User) -> list[str]:
    run_update(session, delete(RecoveryCode).where(col(RecoveryCode.user_id) == user.user_id))
    codes = ["".join(secrets.choice(_ALPHABET) for _ in range(12)) for _ in range(RECOVERY_CODES)]
    session.add_all(RecoveryCode(user_id=user.user_id, code_hash=_hash(code)) for code in codes)
    return ["-".join((code[:4], code[4:8], code[8:])) for code in codes]


def _tell(session: Session, user: User, subject: str, text: str) -> None:
    queue_email(session, user.email, subject, [
        f"Hi {user.display_name},", text, "If this was not you, change your password now.",
    ], ("Open settings", f"{settings.effective_frontend_url}/settings"))
