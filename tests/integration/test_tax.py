"""GST: invoices for paid orders, credit notes for refunds, and the monthly file."""
import csv
import io
import json

import pytest
from sqlmodel import select

from models.tax import ProductTax, TaxDocument
from services.tax import spread, valid_gstin
from tests.integration.test_charges import code, fee, pay  # noqa: F401
from tests.integration.test_features import buyer, owner, set_refund_authority, simulate  # noqa: F401
from tests.integration.test_regressions import shop, signup  # noqa: F401
from utils.states import NAMES, STATES, state_name
from utils.time import to_ist, utc_now

TAX = "/v1/merchants/shop/tax"
MUMBAI = "27AAPFU0939F1ZV"
ADDRESS = {"recipient_name": "Asha Rao", "phone": "9876543210", "line1": "12 Lake Road", "line2": "", "city": "Pune",
           "state": "MH", "postal_code": "411001"}


@pytest.fixture(autouse=True)
def earlier_address():
    """Use the real saved address instead of the one in conftest.py."""


@pytest.fixture
def registered(client, owner):  # noqa: F811
    r = client.put(TAX, headers=owner, json={"gstin": MUMBAI.lower(), "legal_name": "Shop Foods LLP", "address": "1 Hill Road, Mumbai",
                                             "default_gst_percent": 18})
    assert r.status_code == 200, r.text


def buy(client, headers, code=None, items=(("honey", 1),), address=ADDRESS):  # noqa: F811
    txn = pay_with_address(client, headers, code, items, address)
    simulate(client, headers, txn)
    return txn


def pay_with_address(client, headers, code, items, address):  # noqa: F811
    # The first order saves the address, and later ones reuse it.
    r = client.post("/v1/transactions/", headers=headers, json={"merchant_id": "shop", "items": [{"product_id": "turmeric"}]})
    r = client.put(f"/v1/delivery/{r.json()['transaction_id']}/address", json=address, headers=headers)
    assert r.status_code == 200, r.text
    return pay(client, headers, code, items)


def documents(client, headers, txn):
    return client.get(f"/v1/payments/receipt/{txn}", headers=headers).json()["tax_documents"]


def refund(client, session, headers, txn, amount=None):
    set_refund_authority(session, "agent_allowed")
    r = client.post("/v1/refunds/", json={"transaction_id": txn, "reason": "no", "amount_inr": amount}, headers=headers)
    assert r.json()["status"] == "PROCESSED", r.text


def test_gstin_check_digit():
    assert valid_gstin(MUMBAI)
    assert not any(valid_gstin(g) for g in ("27AAPFU0939F1ZX", "28AAPFU0939F1ZV", "99AAPFU0939F1ZV", "27AAPFU0939F1Z", ""))


def test_state_names():
    assert len(NAMES) == len(STATES) == 36
    assert [state_name(t) for t in (" karnataka", "J&K", "Jammu & Kashmir", "T.N.", "Orissa", "Atlantis")] == [
        "Karnataka", None, "Jammu and Kashmir", "Tamil Nadu", "Odisha", None]


@pytest.mark.parametrize("amount,weights", [(100, [1, 1, 1]), (1, [5, 5]), (44_501, [449, 189, 7]), (99, [1])])
def test_spreading_loses_nothing(amount, weights):
    assert sum(spread(amount, weights)) == amount and min(spread(amount, weights)) >= 0


def test_within_a_state_the_tax_is_split_in_two(client, buyer, registered):  # noqa: F811
    [invoice] = documents(client, buyer, buy(client, buyer))
    assert invoice["title"] == "Tax invoice" and invoice["place_of_supply"] == "Maharashtra (27)" and invoice["state_tax"] == "SGST"
    assert invoice["totals"] == {"taxable_paise": 38050, "cgst_paise": 3425, "sgst_paise": 3425, "igst_paise": 0, "total_paise": 44900}
    assert invoice["supplier"]["gstin"] == MUMBAI and invoice["recipient"]["name"] == "Asha Rao"


def test_across_states_it_is_igst(client, buyer, registered):  # noqa: F811
    [invoice] = documents(client, buyer, buy(client, buyer, address={**ADDRESS, "state": "Karnataka"}))
    assert invoice["totals"] == {"taxable_paise": 38051, "cgst_paise": 0, "sgst_paise": 0, "igst_paise": 6849, "total_paise": 44900}


def test_rates_per_product_with_fee_and_discount(client, session, buyer, owner, registered, fee, code):  # noqa: F811
    code(amount_inr=100)
    product = {"product_id": "turmeric", "name": "Turmeric Powder", "category": "spices", "price_inr": 189}
    r = client.put("/v1/merchants/shop/products/turmeric", json={**product, "gst_percent": 5, "hsn_code": "09103030"}, headers=owner)
    assert (r.json()["gst_percent"], r.json()["hsn_code"]) == (5, "09103030")
    client.put("/v1/merchants/shop/products/turmeric", json=product, headers=owner)  # leaves the rate alone
    [invoice] = documents(client, buyer, buy(client, buyer, "SAVE10", [("honey", 1), ("turmeric", 2)]))
    assert [(line["gst_percent"], line["hsn_code"]) for line in invoice["lines"]] == [(18, ""), (5, "09103030")]
    assert invoice["totals"]["total_paise"] == 72700  # 827 − 100, and free delivery
    for line in invoice["lines"]:
        assert line["taxable_paise"] + line["cgst_paise"] + line["sgst_paise"] == line["total_paise"]
        assert abs(line["taxable_paise"] * line["gst_percent"] / 100 - 2 * line["cgst_paise"]) <= 2
    client.delete("/v1/merchants/shop/products/turmeric", headers=owner)
    assert session.exec(select(ProductTax)).all() == []


def test_numbers_run_without_gaps(client, session, buyer, registered):  # noqa: F811
    first, unpaid = buy(client, buyer), pay_with_address(client, buyer, None, [("honey", 1)], ADDRESS)
    client.post(f"/v1/payments/cancel/{unpaid}", headers=buyer)
    second = buy(client, buyer)
    simulate(client, buyer, second)  # a repeated report of the same payment
    numbers = [documents(client, buyer, txn)[0]["number"] for txn in (first, second)]
    assert [n.split("/")[2] for n in numbers] == ["00001", "00002"] and all(len(n) <= 16 for n in numbers)
    listed = client.get("/v1/transactions/", headers=buyer).json()
    assert {t["invoice_number"] for t in listed} == {None, *numbers}


def test_a_part_refund_gets_a_credit_note(client, session, buyer, registered):  # noqa: F811
    txn = buy(client, buyer)
    refund(client, session, buyer, txn, amount=100)
    invoice, note = documents(client, buyer, txn)
    assert note["title"] == "Credit note" and note["original"]["number"] == invoice["number"]
    assert note["totals"]["total_paise"] == 10000 and note["totals"]["taxable_paise"] in (8474, 8475, 8476)
    assert note["number"].startswith("INVC/") and note["number"].endswith("/00001")


def test_a_refund_that_fails_later_cancels_the_note(client, session, buyer, registered):  # noqa: F811
    from services.settlement import apply_refund_webhook
    txn = buy(client, buyer)
    refund(client, session, buyer, txn)
    refund_id = client.get(f"/v1/payments/receipt/{txn}", headers=buyer).json()["refund"]["refund_id"]
    for processed, cancelled in [(False, True), (True, False)]:
        apply_refund_webhook(session, {"notes": {"refund_id": refund_id}}, processed)
        session.commit()
        assert [d["cancelled"] for d in documents(client, buyer, txn)] == [False, cancelled]


def test_a_new_address_before_sending_changes_the_tax(client, buyer, registered):  # noqa: F811
    txn = buy(client, buyer)
    before = documents(client, buyer, txn)[0]
    client.put(f"/v1/delivery/{txn}/address", json={**ADDRESS, "state": "Goa"}, headers=buyer)
    after = documents(client, buyer, txn)[0]
    assert after["number"] == before["number"] and after["place_of_supply"] == "Goa (30)"
    assert after["totals"]["igst_paise"] == 6849 and after["totals"]["cgst_paise"] == 0


def test_stores_without_gst_issue_nothing(client, session, buyer, owner, registered):  # noqa: F811
    invoiced = buy(client, buyer)
    assert client.delete(TAX, headers=owner).json() == {"registration": None}
    assert documents(client, buyer, buy(client, buyer)) == []
    refund(client, session, buyer, invoiced)  # an earlier invoice still gets its credit note
    assert len(documents(client, buyer, invoiced)) == 2


def test_nothing_taxed_is_a_bill_of_supply(client, buyer, owner, registered):  # noqa: F811
    client.put("/v1/merchants/shop/products/honey", headers=owner, json={
        "product_id": "honey", "name": "Honey", "category": "grocery", "price_inr": 449, "gst_percent": 0})
    assert documents(client, buyer, buy(client, buyer))[0]["title"] == "Bill of supply"


def test_the_monthly_file(client, session, buyer, owner, registered):  # noqa: F811
    refund(client, session, buyer, buy(client, buyer), amount=100)
    month = to_ist(utc_now()).strftime("%Y-%m")
    r = client.get(f"{TAX}/documents.csv?month={month}", headers=owner)
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert [(row["document"], row["total_inr"]) for row in rows] == [("Tax invoice", "449.00"), ("Credit note", "100.00")]
    assert rows[1]["for_invoice"] == rows[0]["number"] and rows[0]["cgst_inr"] == "34.25"
    assert len(client.get(f"{TAX}/documents.csv?month=2025-01", headers=owner).text.splitlines()) == 1
    for bad, status in [("2099-01", 400), ("2026-13", 422), ("x", 422)]:
        assert client.get(f"{TAX}/documents.csv?month={bad}", headers=owner).status_code == status


def test_only_managers_see_and_change_it(client, buyer, registered):  # noqa: F811
    for method, path in [("get", TAX), ("delete", TAX), ("get", f"{TAX}/documents.csv?month=2026-01")]:
        assert getattr(client, method)(path, headers=buyer).status_code == 403


@pytest.mark.parametrize("field,value", [
    ("gstin", "27AAPFU0939F1ZX"), ("default_gst_percent", 17), ("invoice_prefix", "LONG"), ("invoice_prefix", "A/"), ("legal_name", " "),
])
def test_bad_details_are_refused(client, owner, field, value):  # noqa: F811
    body = {"gstin": MUMBAI, "legal_name": "Shop", "address": "1 Hill Road", "default_gst_percent": 18, field: value}
    assert client.put(TAX, json=body, headers=owner).status_code == 422


def test_unknown_states_are_refused_and_old_ones_asked_for_again(client, session, buyer, shop):  # noqa: F811
    from models.delivery import Delivery
    r = client.post("/v1/transactions/", headers=buyer, json={"merchant_id": "shop", "items": [{"product_id": "honey"}]})
    path = f"/v1/delivery/{r.json()['transaction_id']}/address"
    assert client.put(path, json={**ADDRESS, "state": "Atlantis"}, headers=buyer).status_code == 422
    assert client.put(path, json=ADDRESS, headers=buyer).json()["address"]["state"] == "Maharashtra"
    session.exec(select(Delivery)).one().state = "Somewhere"
    session.commit()
    assert client.get("/v1/delivery/address", headers=buyer).json()["address"] is None


def test_a_deleted_account_leaves_no_name_on_invoices(client, session, buyer, registered):  # noqa: F811
    txn = buy(client, buyer)
    refund(client, session, buyer, txn)
    for t in client.get("/v1/transactions/", headers=buyer).json():
        if t["state"] == "PENDING_APPROVAL":
            client.post(f"/v1/payments/cancel/{t['transaction_id']}", headers=buyer)
    r = client.post("/v1/auth/delete-account", json={"password": "TestPass123!"}, headers=buyer)
    assert r.status_code == 200, r.text
    session.expire_all()
    for document in session.exec(select(TaxDocument)).all():
        assert "Asha" not in document.data_json and "Lake" not in document.data_json
        assert json.loads(document.data_json)["recipient"]["state"] == "Maharashtra"
