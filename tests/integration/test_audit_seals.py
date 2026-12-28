"""The audit trail shows whether someone changed it."""
import pytest
from sqlalchemy import text as sql
from sqlmodel import select

from config import settings
from models.audit import AuditEvent, AuditSeal
from tests.integration.test_features import buyer, owner, paid_order  # noqa: F401
from tests.integration.test_regressions import shop, signup  # noqa: F401
from tests.integration.test_delete_account import PASSWORD

pytestmark = pytest.mark.usefixtures("shop")


@pytest.fixture
def txn(client, buyer):  # noqa: F811
    return paid_order(client, buyer)


def integrity(client, headers, txn):
    return client.get(f"/v1/audit/{txn}", headers=headers).json()["integrity"]


def run(session, statement, **values):
    session.execute(sql(statement), values)
    session.commit()


def test_an_order_is_sealed_from_the_first_event_to_the_last(client, session, buyer, txn):  # noqa: F811
    result = integrity(client, buyer, txn)
    count = client.get(f"/v1/audit/{txn}", headers=buyer).json()["event_count"]
    assert (result["status"], result["sealed"], result["unsealed"], result["redacted"]) == ("intact", count, 0, 0)
    assert client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["integrity"] == result
    client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "Broken"}, headers=buyer)
    later = integrity(client, buyer, txn)
    assert later["status"] == "intact" and later["sealed"] > count and later["seal"] != result["seal"]


@pytest.mark.parametrize("column,value", [
    ("decision", "DENY"), ("actor", "someone"), ("result", "x"), ("input_summary", "{}"), ("timestamp", "2020-01-01 00:00:00.000000"),
    ("metadata_json", '{"a": 1}'), ("payment_reference", "pay_x"),
])
def test_a_changed_event_shows(client, session, buyer, txn, column, value):  # noqa: F811
    event = session.exec(select(AuditEvent).where(AuditEvent.transaction_id == txn, AuditEvent.event_type == "payment.status")).one()
    run(session, f"update audit_events set {column} = :value where event_id = :id", value=value, id=event.event_id)
    result = integrity(client, buyer, txn)
    assert (result["status"], result["changed_event_id"]) == ("changed", event.event_id)


@pytest.mark.parametrize("statement", [
    "delete from audit_events where event_id = :id",
    "delete from audit_seals where event_id = :id",
    "update audit_seals set position = position + 100 where event_id = :id",
    "update audit_seals set digest = 'x' where event_id = :id",
    "update audit_seals set seal = 'x' where event_id = :id",
    "update audit_seals set redaction = 'x', digest = 'y' where event_id = :id",
])
def test_removing_or_editing_seals_shows(client, session, buyer, txn, statement):  # noqa: F811
    middle = session.exec(select(AuditSeal).where(AuditSeal.transaction_id == txn, AuditSeal.position == 3)).one()
    run(session, statement, id=middle.event_id)
    assert integrity(client, buyer, txn)["status"] == "changed"


def test_an_event_added_past_the_service_shows(client, session, buyer, txn):  # noqa: F811
    forged = AuditEvent(transaction_id=txn, correlation_id="x", actor="buyer", event_type="purchase.approved")
    session.add(forged)
    session.commit()
    assert integrity(client, buyer, txn)["changed_event_id"] == forged.event_id


def test_events_from_before_seals_are_not_called_intact(client, session, buyer, txn):  # noqa: F811
    run(session, "delete from audit_seals")
    assert integrity(client, buyer, txn)["status"] == "unsealed"
    client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "Broken"}, headers=buyer)
    result = integrity(client, buyer, txn)
    assert result["status"] == "intact" and result["unsealed"] > 0


def test_another_key_is_not_called_tampering(client, buyer, txn, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "encryption_key", "another")
    assert integrity(client, buyer, txn)["status"] == "unknown_key"


@pytest.mark.parametrize("tampered", [False, True])
def test_deleting_an_account_leaves_a_mark_but_hides_no_tampering(client, session, owner, buyer, txn, tampered):  # noqa: F811
    client.post(f"/v1/delivery/{txn}/ship", json={}, headers=owner)
    client.post(f"/v1/delivery/{txn}/delivered", headers=buyer)
    if tampered:
        run(session, "update audit_events set actor = 'x' where event_type = 'intent.received'")
    r = client.post("/v1/auth/delete-account", json={"password": PASSWORD}, headers=buyer)
    assert r.status_code == 200, r.text
    result = integrity(client, owner, txn)
    assert result["status"] == ("changed" if tampered else "intact")
    if not tampered:
        assert result["redacted"] >= 2
        run(session, "update audit_events set input_summary = '{}' where event_type = 'intent.received'")
        assert integrity(client, owner, txn)["status"] == "changed"


def test_agents_see_it_too(client, buyer, txn):  # noqa: F811
    r = client.post("/v1/mcp/tools/call", json={"name": "get_audit_timeline", "arguments": {"correlation_id": txn}}, headers=buyer)
    assert '"status": "intact"' in r.json()["content"][0]["text"]
