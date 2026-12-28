"""Password reset, email confirmation, and how emails are sent."""
import re
import smtplib
from datetime import timedelta

import pytest
from sqlmodel import select

from config import Settings, settings
from models.email_token import EmailToken
from models.user import User, UserStatus
from services import mailer
from tests.integration.test_regressions import signup

EMAIL, OLD, NEW = "asha@shop.com", "TestPass123!", "NewPass456!"


@pytest.fixture
def outbox(monkeypatch):
    """Emails that would have been sent, without threads or a server."""
    sent = []

    class Now:
        def submit(self, job, *args):
            job(*args)

    monkeypatch.setattr(mailer, "_pool", Now())
    monkeypatch.setattr(mailer, "_transmit", sent.append)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    return sent


def text(message):
    return message.get_body(("plain",)).get_content()


def link(message, page):
    return re.search(rf"http\S+/auth/{page}#token=(\S+)", text(message)).group(1)


@pytest.fixture
def account(client, outbox):
    headers, _ = signup(client, EMAIL)
    return headers


def forgot(client, email=EMAIL):
    return client.post("/v1/auth/forgot-password", json={"email": email})


def reset(client, token, password=NEW):
    return client.post("/v1/auth/reset-password", json={"token": token, "new_password": password})


def login(client, password):
    return client.post("/v1/auth/login", json={"email": EMAIL, "password": password}).status_code


class TestReset:
    def test_changes_the_password_and_signs_out_everywhere(self, client, account, outbox, monkeypatch):
        other = client.post("/v1/auth/login", json={"email": EMAIL, "password": OLD}).json()
        outbox.clear()
        assert forgot(client, " Asha@Shop.com ").status_code == 202
        token = link(outbox[0], "reset")
        import auth.revocation
        real = auth.revocation.time.time
        monkeypatch.setattr(auth.revocation.time, "time", lambda: real() + 2)  # tokens are timed to the second
        assert reset(client, token).status_code == 200
        monkeypatch.undo()
        assert (login(client, OLD), login(client, NEW)) == (401, 200)
        assert client.get("/v1/auth/me", headers=account).status_code == 401
        assert client.post("/v1/auth/refresh", json={"refresh_token": other["refresh_token"]}).status_code == 401
        assert "was changed" in outbox[1]["Subject"]

    def test_works_once(self, client, account, outbox):
        forgot(client)
        forgot(client)
        first, second = (link(m, "reset") for m in outbox[-2:])
        assert reset(client, second).status_code == 200
        assert reset(client, second).json()["error"]["code"] == "INVALID_LINK"
        assert reset(client, first).status_code == 400  # older links stop working too

    def test_expires(self, client, session, account, outbox):
        forgot(client)
        for token in session.exec(select(EmailToken)).all():
            token.expires_at -= timedelta(days=4)
            session.add(token)
        session.commit()
        assert reset(client, link(outbox[-1], "reset")).status_code == 400
        assert login(client, OLD) == 200

    def test_a_weak_password_does_not_use_up_the_link(self, client, account, outbox):
        forgot(client)
        token = link(outbox[-1], "reset")
        assert reset(client, token, "weak").json()["error"]["code"] == "WEAK_PASSWORD"
        assert reset(client, token).status_code == 200

    def test_does_not_reveal_who_has_an_account(self, client, session, account, outbox):
        outbox.clear()
        unknown, known = forgot(client, "nobody@shop.com"), forgot(client)
        assert (unknown.status_code, unknown.json()) == (known.status_code, known.json())
        assert [m["To"] for m in outbox] == [EMAIL]

    def test_not_for_suspended_accounts(self, client, session, account, outbox):
        user = session.exec(select(User)).one()
        user.status = UserStatus.SUSPENDED
        session.add(user)
        session.commit()
        outbox.clear()
        forgot(client)
        assert outbox == []

    def test_cannot_flood_an_inbox(self, client, account, outbox):
        outbox.clear()
        assert {forgot(client).status_code for _ in range(6)} == {202}
        assert len(outbox) == 3

    def test_only_the_hash_is_stored(self, client, session, account, outbox):
        forgot(client)
        token = link(outbox[-1], "reset")
        assert all(token not in str(t.model_dump()) for t in session.exec(select(EmailToken)).all())

    def test_says_so_when_email_is_off(self, client):
        assert forgot(client).json()["error"]["code"] == "EMAIL_NOT_CONFIGURED"
        assert client.get("/health").json()["email"] is False


class TestVerification:
    def verified(self, client, headers):
        return client.get("/v1/auth/me", headers=headers).json()["email_verified"]

    def test_confirms_the_address(self, client, account, outbox):
        assert self.verified(client, account) is False
        token = link(outbox[0], "verify")
        assert reset(client, token).status_code == 400  # one kind of link cannot do the other's job
        for _ in range(2):  # opening it twice is fine
            assert client.post("/v1/auth/verify-email", json={"token": token}).status_code == 200
        assert self.verified(client, account) is True

    def test_resend(self, client, account, outbox):
        url = "/v1/auth/resend-verification"
        assert client.post(url).status_code == 401
        assert [client.post(url, headers=account).status_code for _ in range(3)] == [202, 202, 429]
        client.post("/v1/auth/verify-email", json={"token": link(outbox[-1], "verify")})
        assert "already" in client.post(url, headers=account).json()["message"]

    def test_signing_up_works_without_email(self, client):
        assert self.verified(client, signup(client, EMAIL)[0]) is False


class TestMailer:
    def test_nothing_is_sent_if_the_transaction_fails(self, client, session, outbox):
        mailer.queue_email(session, "a@b.co", "Hi", ["x"])
        session.rollback()
        session.commit()
        assert outbox == []
        mailer.queue_email(session, "a@b.co", "Hi", ["x"])
        session.add(User(email="z@b.co"))
        session.commit()
        session.commit()
        assert len(outbox) == 1

    def test_demo_accounts_get_no_email(self, session, outbox):
        mailer.queue_email(session, "demo-1@demo.invalid", "Hi", ["x"])
        session.commit()
        assert outbox == []

    def test_text_from_users_cannot_change_the_email(self):
        message = mailer.build_email("a@b.co", "Lamp\r\nBcc: evil@x.co", ["<script>x</script>"], ("Go", 'https://x.co/"><b>'))
        assert message["Subject"] == "Lamp Bcc: evil@x.co" and message["Bcc"] is None
        html = message.get_body(("html",)).get_content()
        assert "<script>" not in html and "<b>" not in html

    @pytest.mark.parametrize("error,attempts", [(OSError("down"), 3), (smtplib.SMTPRecipientsRefused({}), 1)])
    def test_retries_only_when_it_can_help(self, monkeypatch, caplog, error, attempts):
        tried = []

        def fail(message):
            tried.append(message)
            raise error

        monkeypatch.setattr(mailer.time, "sleep", lambda seconds: None)
        monkeypatch.setattr(mailer, "_transmit", fail)
        assert mailer.deliver(mailer.build_email("secret@b.co", "S", ["body"])) is False
        assert len(tried) == attempts
        assert "secret@b.co" not in caplog.text and "body" not in caplog.text

    def test_production_settings_are_checked(self):
        problems = Settings(_env_file=None, smtp_host="s", email_file_dir="x").validate_production()
        assert any("EMAIL_FROM" in p for p in problems) and any("EMAIL_FILE_DIR" in p for p in problems)
