"""Two-step sign-in with an authenticator app and recovery codes."""
import time
from datetime import timedelta

import pytest
from sqlmodel import select

import reset_two_step
from models.two_step import RecoveryCode, TwoStep
from services import two_step
from tests.integration.test_account_email import outbox, text  # noqa: F401
from tests.integration.test_regressions import signup
from utils.time import utc_now

EMAIL, PASSWORD = "asha@shop.com", "TestPass123!"


@pytest.fixture
def clock(monkeypatch):
    """Time stands still, half a minute at a time."""
    class Clock:
        now = time.time()

        def time(self):
            return self.now

        def next(self):
            self.now += 30

    clock = Clock()
    monkeypatch.setattr(two_step, "time", clock)
    return clock


@pytest.fixture
def account(client, clock, outbox):  # noqa: F811
    return signup(client, EMAIL)[0]


def code(clock, secret):
    return two_step.totp(secret, int(clock.now) // 30)


def login(client, code=None):
    body = {"email": EMAIL, "password": PASSWORD} | ({"code": code} if code is not None else {})
    return client.post("/v1/auth/login", json=body)


def error(response):
    return response.status_code, response.json()["error"]["code"]


def post(client, headers, path, **body):
    return client.post(f"/v1/auth/two-step{path}", headers=headers, json=body)


@pytest.fixture
def on(client, account, clock):
    """Two-step sign-in is on. Returns the secret and the recovery codes."""
    secret = post(client, account, "/start", password=PASSWORD).json()["secret"]
    codes = post(client, account, "/confirm", code=code(clock, secret)).json()["recovery_codes"]
    clock.next()
    return secret, codes


def test_codes_match_the_standard():
    """The examples of RFC 6238, appendix B."""
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for seconds, expected in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert two_step.totp(secret, seconds // 30) == expected


class TestSetup:
    def test_changes_nothing_until_a_code_was_entered(self, client, account, session):
        assert error(post(client, account, "/start", password="Wrong123!")) == (400, "INVALID_CREDENTIALS")
        started = post(client, account, "/start", password=PASSWORD).json()
        assert started["uri"] == f"otpauth://totp/AgentSetu%3Aasha%40shop.com?secret={started['secret']}&issuer=AgentSetu"
        assert started["secret"] not in session.exec(select(TwoStep)).one().secret
        assert error(post(client, account, "/confirm", code="abcdef")) == (400, "INVALID_CODE")
        assert client.get("/v1/auth/two-step", headers=account).json() == {"enabled": False, "recovery_codes_left": 0}
        assert login(client).status_code == 200

    def test_a_new_start_replaces_the_secret(self, client, account, clock):
        first = post(client, account, "/start", password=PASSWORD).json()["secret"]
        second = post(client, account, "/start", password=PASSWORD).json()["secret"]
        assert error(post(client, account, "/confirm", code=code(clock, first))) == (400, "INVALID_CODE")
        assert post(client, account, "/confirm", code=code(clock, second)).status_code == 200

    def test_cannot_be_started_or_confirmed_when_on(self, client, account, on, clock):
        assert error(post(client, account, "/start", password=PASSWORD)) == (409, "TWO_STEP_ON")
        assert error(post(client, account, "/confirm", code=code(clock, on[0]))) == (409, "TWO_STEP_ON")

    def test_nothing_to_confirm_or_disable(self, client, account):
        assert error(post(client, account, "/confirm", code="123456")) == (409, "TWO_STEP_OFF")
        assert error(post(client, account, "/disable", password=PASSWORD, code="123456")) == (409, "TWO_STEP_OFF")

    def test_needs_an_account(self, client):
        assert client.get("/v1/auth/two-step").status_code in (401, 403)


class TestSignIn:
    def test_needs_a_code(self, client, on, clock):
        assert error(login(client)) == (401, "TWO_STEP_REQUIRED")
        assert error(login(client, " ")) == (401, "TWO_STEP_REQUIRED")
        assert error(login(client, "ünïcod")) == (400, "INVALID_CODE")
        typed = code(clock, on[0])
        assert login(client, f"{typed[:3]} {typed[3:]}").status_code == 200

    def test_a_wrong_password_does_not_say_that_a_code_is_needed(self, client, on):
        wrong = client.post("/v1/auth/login", json={"email": EMAIL, "password": "Wrong123!"})
        assert error(wrong) == (401, "INVALID_CREDENTIALS")

    def test_a_code_works_once(self, client, on, clock):
        assert login(client, code(clock, on[0])).status_code == 200
        assert error(login(client, code(clock, on[0]))) == (400, "INVALID_CODE")
        clock.next()
        assert login(client, code(clock, on[0])).status_code == 200

    def test_a_clock_may_be_half_a_minute_off(self, client, on, clock):
        old = code(clock, on[0])
        clock.next()
        assert login(client, old).status_code == 200
        clock.next()
        clock.next()
        assert error(login(client, old)) == (400, "INVALID_CODE")

    def test_wrong_codes_lock_it_for_a_while(self, client, on, clock, session):
        for _ in range(two_step.MAX_FAILURES):
            assert error(login(client, "wrong1")) == (400, "INVALID_CODE")
        assert error(login(client, code(clock, on[0]))) == (429, "TWO_STEP_LOCKED")
        assert error(login(client, on[1][0])) == (429, "TWO_STEP_LOCKED")
        row = session.exec(select(TwoStep)).one()
        session.refresh(row)
        row.locked_until = utc_now() - timedelta(seconds=1)
        session.add(row)
        session.commit()
        assert login(client, code(clock, on[0])).status_code == 200

    def test_a_recovery_code_works_once(self, client, account, on, outbox):  # noqa: F811
        assert login(client, on[1][0].upper()).status_code == 200
        assert outbox[-1]["Subject"] == "A recovery code was used" and "9 left" in text(outbox[-1])
        assert error(login(client, on[1][0])) == (400, "INVALID_CODE")
        assert client.get("/v1/auth/two-step", headers=account).json() == {"enabled": True, "recovery_codes_left": 9}

    def test_a_changed_server_key_leaves_the_recovery_codes(self, client, on, clock, monkeypatch):
        monkeypatch.setattr(two_step, "decrypt", lambda stored: None)
        assert error(login(client, code(clock, on[0]))) == (409, "TWO_STEP_UNREADABLE")
        assert login(client, on[1][0]).status_code == 200


class TestChanges:
    def test_new_recovery_codes_replace_the_old_ones(self, client, account, on, clock):
        assert error(post(client, account, "/recovery-codes", password="Wrong123!", code=code(clock, on[0]))) == (400, "INVALID_CREDENTIALS")
        new = post(client, account, "/recovery-codes", password=PASSWORD, code=code(clock, on[0])).json()["recovery_codes"]
        assert len(set(new)) == 10
        assert error(login(client, on[1][0])) == (400, "INVALID_CODE")
        assert login(client, new[0]).status_code == 200

    def test_turning_it_off_needs_password_and_code(self, client, account, on, clock, outbox):  # noqa: F811
        assert outbox[-1]["Subject"] == "Two-step sign-in is on"
        assert error(post(client, account, "/disable", password="Wrong123!", code=code(clock, on[0]))) == (400, "INVALID_CREDENTIALS")
        assert error(post(client, account, "/disable", password=PASSWORD, code="wrong1")) == (400, "INVALID_CODE")
        assert post(client, account, "/disable", password=PASSWORD, code=code(clock, on[0])).status_code == 200
        assert outbox[-1]["Subject"] == "Two-step sign-in is off"
        assert login(client).status_code == 200

    def test_the_operator_can_turn_it_off(self, client, on, session):
        assert reset_two_step.reset(session, " ASHA@shop.com ")
        assert not reset_two_step.reset(session, "nobody@shop.com")
        assert login(client).status_code == 200

    def test_deleting_the_account_removes_it(self, client, account, on, session):
        assert client.post("/v1/auth/delete-account", headers=account, json={"password": PASSWORD}).status_code == 200
        assert not session.exec(select(TwoStep)).all() and not session.exec(select(RecoveryCode)).all()
