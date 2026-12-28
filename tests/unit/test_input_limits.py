"""Input that is well-formed JSON but cannot be stored or counted gets a 4xx, never a 500."""
import json

import pytest

from ai.intent_parser import parse_intent_rules
from ai.orchestrator import _sanitize_llm_output
from tests.integration.test_features import buyer, owner  # noqa: F401
from tests.integration.test_regressions import shop  # noqa: F401

NUL, HALF_EMOJI = "a\x00b", "\ud800"


def send(client, method, url, headers, body):
    # json.dumps escapes both, which is how they arrive from a real client.
    return client.request(method, url, content=json.dumps(body).encode(), headers={**headers, "Content-Type": "application/json"})


@pytest.mark.parametrize("text", [NUL, HALF_EMOJI])
def test_text_that_cannot_be_stored_is_refused(client, buyer, text):  # noqa: F811
    for method, url, body in [
        ("POST", "/v1/transactions/intent", {"message": text}),
        ("PATCH", "/v1/auth/me", {"display_name": text}),
        ("POST", "/v1/auth/login", {"email": text, "password": "x"}),
        ("POST", "/v1/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "discover_products", "arguments": {"keyword": text}}}),
    ]:
        r = send(client, method, url, buyer, body)
        assert (r.status_code, r.json()["error"]["code"]) == (422, "VALIDATION_ERROR"), url


def test_a_bad_character_cannot_break_saved_limits(client, buyer):  # noqa: F811
    body = {"per_transaction_auto_limit_inr": 1, "approval_threshold_inr": 1, "daily_limit_inr": 1}
    assert send(client, "PUT", "/v1/buyers/me/policy", buyer, {**body, "blocked_categories": [HALF_EMOJI]}).status_code == 422
    assert client.get("/v1/buyers/me/policy", headers=buyer).status_code == 200


def test_nul_in_the_address_is_refused(client, buyer):  # noqa: F811
    for url in ("/v1/transactions/a%00b", "/v1/discover/?keyword=a%00b"):
        assert client.get(url, headers=buyer).status_code == 422


@pytest.mark.parametrize("text", ["😀 honey", "शहद", "a literal \\u0000 is fine"])
def test_ordinary_text_is_untouched(client, buyer, text):  # noqa: F811
    assert send(client, "PATCH", "/v1/auth/me", buyer, {"display_name": text}).json()["display_name"] == text


def test_huge_numbers_are_not_server_errors(client, buyer, shop):  # noqa: F811
    big = 10**30
    assert client.get(f"/v1/discover/?max_price={big}").json()["total"] == 4
    assert client.get(f"/v1/discover/?delivery_sla={big}").json()["total"] == 4
    for url in ("/v1/merchants/", "/v1/transactions/", "/v1/audit/"):
        assert client.get(f"{url}?offset={big}", headers=buyer).status_code == 422
    for message in (f"honey under {big}", "honey under " + "9" * 400, f"honey in {big} days"):
        r = client.post("/v1/transactions/intent", json={"message": message}, headers=buyer)
        assert (r.status_code, r.json().get("total_found")) == (200, 1), message


def test_parsed_numbers_stay_in_range():
    assert parse_intent_rules("honey under " + "9" * 400)["max_budget_inr"] == 10_000_000
    assert parse_intent_rules("honey in 99999 days")["delivery_sla_days"] == 365
    for value, expected in [(-5, None), (0, None), (10**30, 10_000_000), (float("inf"), None), ("450", 450)]:
        assert _sanitize_llm_output({"max_budget_inr": value})["max_budget_inr"] == expected


@pytest.mark.parametrize("name", [[], {}, None, 5])
def test_odd_tool_names_get_an_mcp_error(client, name):
    r = client.post("/v1/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name}})
    assert (r.status_code, r.json()["error"]["code"]) == (200, -32602)


def test_deep_nesting_is_a_parse_error(client):
    r = client.post("/v1/mcp", content=b"[" * 100_000)
    assert (r.status_code, r.json()["error"]["code"]) == (400, -32700)


def test_size_limit_also_covers_bodies_without_a_length(client):
    def chunks():
        for _ in range(20):
            yield b"x" * 100_000
    r = client.post("/v1/webhooks/razorpay", content=chunks())
    assert (r.status_code, r.json()["error"]["code"]) == (413, "PAYLOAD_TOO_LARGE")
    assert r.headers["X-Request-ID"] == r.json()["error"]["request_id"]
    assert client.post("/v1/auth/login", content=iter([b'{"email":"a@b.co",', b'"password":"x"}']),
                       headers={"Content-Type": "application/json"}).status_code == 401
