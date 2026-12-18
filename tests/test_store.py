"""Tests for Feature 01: store tools and privacy (specs/01-store-tools/spec.md, section 4).

One test per acceptance criterion. Expected values come from the spec and data/*.json.
Today for every store is 2026-12-21. No model is used.
copilot code is imported inside the fixtures, so each test fails on its own
until the code exists.
"""

from collections.abc import Callable
from typing import Any

import pytest

TODAY = "2026-12-21"


# ---------------------------------------------------------------- fixtures


@pytest.fixture
def store() -> Any:
    """A fresh store with today = 2026-12-21."""
    from copilot.store import Store

    return Store(today=TODAY)


@pytest.fixture
def make_store() -> Callable[[], Any]:
    """A factory for extra fresh stores (used when a test needs two)."""
    from copilot.store import Store

    def _make() -> Any:
        return Store(today=TODAY)

    return _make


@pytest.fixture
def normalize_order_id() -> Callable[[str], str | None]:
    """The order ID reader."""
    from copilot.store import normalize_order_id as fn

    return fn


@pytest.fixture
def mask_pii() -> Callable[[str], str]:
    """The personal data hider."""
    from copilot.safety import mask_pii as fn

    return fn


# ---------------------------------------------------------------- R1 Order IDs


def test_R1a_canonical_id_is_kept(normalize_order_id: Callable[[str], str | None]) -> None:
    assert normalize_order_id("QB-1001") == "QB-1001"


def test_R1b_typed_variants_become_canonical(
    normalize_order_id: Callable[[str], str | None],
) -> None:
    for text in ["qb1001", "QB 1001", "#qb-1001", "Qb-1001", " QB-1001 "]:
        assert normalize_order_id(text) == "QB-1001", text


def test_R1c_other_text_is_not_an_order_id(
    normalize_order_id: Callable[[str], str | None],
) -> None:
    for text in ["QB-101", "QB-10011", "AB-1001", "1001", "QB_1001", "order QB-1001", ""]:
        assert normalize_order_id(text) is None, text


# ---------------------------------------------------------------- R2 Looking up an order


def test_R2a_order_header_fields(store: Any) -> None:
    order = store.get_order("qb1001")
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["area"] == "Gulshan-e-Iqbal"
    assert order["status"] == "delivered"
    assert order["placed_on"] == "2026-12-19"
    assert order["delivered_on"] == "2026-12-20"
    assert order["delivery_fee"] == 150
    assert order["total"] == 3020


def test_R2b_items_have_name_category_and_line_total(store: Any) -> None:
    items = store.get_order("QB-1001")["items"]
    assert len(items) == 2
    milk, rice = items
    assert milk["sku"] == "F-102"
    assert milk["name"] == "Fresh milk (1 litre)"
    assert milk["category"] == "fresh"
    assert milk["qty"] == 2
    assert milk["price"] == 260
    assert milk["line_total"] == 520
    assert rice["sku"] == "G-201"
    assert rice["name"] == "Basmati rice (5 kg)"
    assert rice["category"] == "grocery"
    assert rice["qty"] == 1
    assert rice["price"] == 2350
    assert rice["line_total"] == 2350


def test_R2c_unknown_order_gives_nothing(store: Any) -> None:
    for text in ["QB-9999", "hello"]:
        assert store.get_order(text) is None, text


def test_R2d_undelivered_order_has_no_delivered_date(store: Any) -> None:
    order = store.get_order("QB-1005")
    assert order["status"] == "out_for_delivery"
    assert not order["delivered_on"]


# ---------------------------------------------------------------- R3 Masked phone


def test_R3a_phone_is_masked(store: Any) -> None:
    order = store.get_order("QB-1001")
    assert order["phone"] == "0300-*****67"
    assert "0300-1234567" not in str(order)
    assert "1234567" not in str(order)


# ---------------------------------------------------------------- R4 Masked delivery notes


def test_R4a_note_phone_is_hidden_QB1018(store: Any) -> None:
    note = store.get_order("QB-1018")["note"]
    assert note == "If I am not home, call my brother on [PHONE]."


def test_R4b_note_email_is_hidden_QB1025(store: Any) -> None:
    note = store.get_order("QB-1025")["note"]
    assert note == "Send the bill to [EMAIL] please."


def test_R4c_note_without_personal_data_is_unchanged(store: Any) -> None:
    note = store.get_order("QB-1003")["note"]
    assert note == "Leave the parcel with the guard at the gate."


# ---------------------------------------------------------------- R5 Hiding personal data


def test_R5a_phone_with_dash(mask_pii: Callable[[str], str]) -> None:
    assert mask_pii("Call 0300-1234567") == "Call [PHONE]"


def test_R5b_other_phone_formats(mask_pii: Callable[[str], str]) -> None:
    for phone in ["03001234567", "+92 300 1234567", "+923001234567", "0300 1234567"]:
        assert mask_pii(phone) == "[PHONE]", phone


def test_R5c_cnic(mask_pii: Callable[[str], str]) -> None:
    assert mask_pii("My CNIC is 42101-1234567-1") == "My CNIC is [CNIC]"


def test_R5d_email(mask_pii: Callable[[str], str]) -> None:
    assert mask_pii("Mail ali.khan@example.com now") == "Mail [EMAIL] now"


def test_R5e_card_formats(mask_pii: Callable[[str], str]) -> None:
    for card in ["4111111111111111", "4111 1111 1111 1111", "4111-1111-1111-1111"]:
        assert mask_pii(card) == "[CARD]", card


def test_R5f_order_ids_prices_dates_unchanged(mask_pii: Callable[[str], str]) -> None:
    text = "Order QB-1001 cost Rs 3,020 on 2026-12-19"
    assert mask_pii(text) == text


def test_R5g_several_kinds_in_one_text(mask_pii: Callable[[str], str]) -> None:
    assert (
        mask_pii("Call 0300-1234567 or mail a@b.com") == "Call [PHONE] or mail [EMAIL]"
    )


# ---------------------------------------------------------------- R6 Product search


def test_R6a_search_by_name(store: Any) -> None:
    results = store.find_products("milk")
    assert results == [
        {
            "sku": "F-102",
            "name": "Fresh milk (1 litre)",
            "category": "fresh",
            "price": 260,
            "in_stock": True,
        }
    ]


def test_R6b_search_is_not_case_sensitive(store: Any) -> None:
    skus = [p["sku"] for p in store.find_products("BASMATI")]
    assert "G-201" in skus


def test_R6c_search_by_sku(store: Any) -> None:
    results = store.find_products("e-404")
    assert len(results) == 1
    assert results[0]["sku"] == "E-404"
    assert results[0]["name"] == "LED bulbs (pack of 4)"
    assert results[0]["price"] == 1200
    assert results[0]["in_stock"] is True


def test_R6d_at_most_5_results(store: Any) -> None:
    assert len(store.find_products("e")) == 5


def test_R6e_empty_search_finds_nothing(store: Any) -> None:
    for query in ["", "   "]:
        assert store.find_products(query) == [], repr(query)


def test_R6f_out_of_stock_is_shown(store: Any) -> None:
    results = store.find_products("tomato")
    assert [p["sku"] for p in results] == ["F-104"]
    assert results[0]["in_stock"] is False


def test_R6g_no_match_finds_nothing(store: Any) -> None:
    assert store.find_products("pizza") == []


# ---------------------------------------------------------------- R7 Delivered orders only


def test_R7a_out_for_delivery_is_refused(store: Any) -> None:
    result = store.check_refund("QB-1005", "F-101", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R7b_cancelled_and_placed_are_refused(store: Any) -> None:
    cancelled = store.check_refund("QB-1007", "G-204", "damaged")
    placed = store.check_refund("QB-1006", "E-405", "damaged")
    assert cancelled["eligible"] is False
    assert placed["eligible"] is False


# ---------------------------------------------------------------- R8 Item must be in the order


def test_R8a_sku_not_in_order_is_refused(store: Any) -> None:
    result = store.check_refund("QB-1003", "G-201", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0


def test_R8b_sku_is_not_case_sensitive(store: Any) -> None:
    result = store.check_refund("QB-1003", "e-401", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 6500


# ---------------------------------------------------------------- R9 Reasons


def test_R9a_reason_spelling_variants_accepted(store: Any) -> None:
    for reason in ["Wrong item", "WRONG-ITEM", "wrong_item"]:
        result = store.check_refund("QB-1003", "E-401", reason)
        assert result["eligible"] is True, reason


def test_R9b_unknown_reason_is_refused(store: Any) -> None:
    for reason in ["broken", ""]:
        result = store.check_refund("QB-1003", "E-401", reason)
        assert result["eligible"] is False, reason
        assert result["amount"] == 0, reason
        assert "not allowed" in result["message"].lower(), reason


# ---------------------------------------------------------------- R10 Reason fits the category


def test_R10a_changed_mind_ok_for_grocery(store: Any) -> None:
    result = store.check_refund("QB-1009", "G-204", "changed_mind")
    assert result["eligible"] is True
    assert result["amount"] == 1650


def test_R10b_changed_mind_refused_for_electronics(store: Any) -> None:
    result = store.check_refund("QB-1003", "E-401", "changed_mind")
    assert result["eligible"] is False


def test_R10c_fresh_expired_ok_changed_mind_refused(store: Any) -> None:
    changed = store.check_refund("QB-1001", "F-102", "changed_mind")
    expired = store.check_refund("QB-1001", "F-102", "expired")
    assert changed["eligible"] is False
    assert expired["eligible"] is True
    assert expired["amount"] == 520


def test_R10d_household_expired_refused_damaged_ok(store: Any) -> None:
    expired = store.check_refund("QB-1014", "H-302", "expired")
    damaged = store.check_refund("QB-1014", "H-302", "damaged")
    assert expired["eligible"] is False
    assert damaged["eligible"] is True
    assert damaged["amount"] == 450


def test_R10e_not_working_ok_for_electronics(store: Any) -> None:
    result = store.check_refund("QB-1008", "E-403", "not_working")
    assert result["eligible"] is True
    assert result["amount"] == 12500


def test_R10f_not_working_refused_for_grocery(store: Any) -> None:
    result = store.check_refund("QB-1001", "G-201", "not_working")
    assert result["eligible"] is False


# ---------------------------------------------------------------- R11 Time limit


def test_R11a_day_7_is_fine(store: Any) -> None:
    result = store.check_refund("QB-1003", "E-401", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 6500


def test_R11b_day_8_is_too_late(store: Any) -> None:
    result = store.check_refund("QB-1004", "H-301", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0
    assert "too late" in result["message"].lower()


def test_R11c_fresh_day_1_is_fine(store: Any) -> None:
    result = store.check_refund("QB-1001", "F-102", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R11d_fresh_day_2_is_too_late(store: Any) -> None:
    result = store.check_refund("QB-1002", "F-104", "damaged")
    assert result["eligible"] is False


def test_R11e_fresh_day_0_is_fine(store: Any) -> None:
    result = store.check_refund("QB-1014", "F-103", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 540


# ---------------------------------------------------------------- R12 Amount


def test_R12a_amount_is_line_total_without_fee(store: Any) -> None:
    result = store.check_refund("QB-1001", "F-102", "damaged")
    assert result["amount"] == 520
    assert result["amount"] != 3020
    assert result["amount"] != 520 + 150


def test_R12b_amount_uses_quantity(store: Any) -> None:
    result = store.check_refund("QB-1002", "G-203", "damaged")
    assert result["eligible"] is True
    assert result["amount"] == 1020


# ---------------------------------------------------------------- R13 Once per item line


def test_R13a_check_after_refund_is_refused(store: Any) -> None:
    assert store.issue_refund("QB-1003", "E-401", "damaged")["ok"] is True
    result = store.check_refund("QB-1003", "E-401", "damaged")
    assert result["eligible"] is False
    assert result["amount"] == 0
    assert "already refunded" in result["message"].lower()


def test_R13b_second_payment_is_refused(store: Any) -> None:
    assert store.issue_refund("QB-1003", "E-401", "damaged")["ok"] is True
    second = store.issue_refund("QB-1003", "E-401", "damaged")
    assert second["ok"] is False
    assert len(store.list_refunds()) == 1


def test_R13c_other_lines_are_not_blocked(store: Any) -> None:
    assert store.issue_refund("QB-1002", "G-203", "damaged")["ok"] is True
    # F-104 in the same order: only its own rules apply (fresh, day 2 = too late).
    tomatoes = store.check_refund("QB-1002", "F-104", "damaged")
    assert tomatoes["eligible"] is False
    assert "already refunded" not in tomatoes["message"].lower()
    assert "too late" in tomatoes["message"].lower()
    # A line in another order is not blocked either.
    kettle = store.check_refund("QB-1003", "E-401", "damaged")
    assert kettle["eligible"] is True
    assert kettle["amount"] == 6500


# ---------------------------------------------------------------- R14 Paying a refund


def test_R14a_payment_records_RF_0001(store: Any) -> None:
    result = store.issue_refund("QB-1003", "E-401", "damaged")
    assert result == {"ok": True, "refund_id": "RF-0001", "amount": 6500}
    assert store.list_refunds() == [
        {
            "refund_id": "RF-0001",
            "order_id": "QB-1003",
            "sku": "E-401",
            "reason": "damaged",
            "amount": 6500,
        }
    ]


def test_R14b_refused_payment_records_nothing(store: Any) -> None:
    result = store.issue_refund("QB-1004", "H-301", "damaged")
    assert result["ok"] is False
    assert result["error"]
    assert store.list_refunds() == []


def test_R14c_refused_attempt_uses_no_number(store: Any) -> None:
    assert store.issue_refund("QB-1004", "H-301", "damaged")["ok"] is False
    result = store.issue_refund("QB-1003", "E-401", "damaged")
    assert result["ok"] is True
    assert result["refund_id"] == "RF-0001"


def test_R14d_second_refund_is_RF_0002(store: Any) -> None:
    assert store.issue_refund("QB-1003", "E-401", "damaged")["refund_id"] == "RF-0001"
    result = store.issue_refund("QB-1009", "G-204", "changed mind")
    assert result["ok"] is True
    assert result["refund_id"] == "RF-0002"
    assert result["amount"] == 1650


def test_R14e_refund_list_stores_normalized_sku_and_reason(store: Any) -> None:
    assert store.issue_refund("qb-1003", "e-401", "Damaged")["ok"] is True
    refunds = store.list_refunds()
    assert len(refunds) == 1
    assert refunds[0]["sku"] == "E-401"
    assert refunds[0]["reason"] == "damaged"


# ---------------------------------------------------------------- R15 Ticket fields


def test_R15a_ticket_with_order_id(store: Any) -> None:
    result = store.create_ticket("Customer wants to cancel", "other", "normal", "qb1022")
    assert result["ok"] is True
    tickets = store.list_tickets()
    assert len(tickets) == 1
    assert tickets[0]["order_id"] == "QB-1022"


def test_R15b_empty_summary_is_refused(store: Any) -> None:
    for summary in ["", "   "]:
        result = store.create_ticket(summary, "other", "normal")
        assert result["ok"] is False, repr(summary)
    assert store.list_tickets() == []


def test_R15c_summary_200_ok_201_refused(store: Any) -> None:
    ok = store.create_ticket("a" * 200, "other", "normal")
    too_long = store.create_ticket("a" * 201, "other", "normal")
    assert ok["ok"] is True
    assert too_long["ok"] is False
    assert len(store.list_tickets()) == 1


def test_R15d_unknown_order_is_refused(store: Any) -> None:
    result = store.create_ticket("Where is my order", "order_status", "normal", "QB-9999")
    assert result["ok"] is False
    assert store.list_tickets() == []


def test_R15e_ticket_without_order_id(store: Any) -> None:
    result = store.create_ticket("Question about milk", "product_question", "low")
    assert result["ok"] is True
    assert not store.list_tickets()[0]["order_id"]


# ---------------------------------------------------------------- R16 Categories and priorities


def test_R16a_all_categories_and_priorities_ok(store: Any) -> None:
    categories = [
        "order_status",
        "refund",
        "delivery_problem",
        "product_question",
        "complaint",
        "other",
    ]
    priorities = ["low", "normal", "high", "urgent"]
    for category in categories:
        for priority in priorities:
            result = store.create_ticket("Test ticket", category, priority)
            assert result["ok"] is True, (category, priority)
    assert len(store.list_tickets()) == 24


def test_R16b_unknown_category_or_priority_refused(store: Any) -> None:
    for category, priority in [("billing", "normal"), ("other", "critical")]:
        result = store.create_ticket("Test ticket", category, priority)
        assert result["ok"] is False, (category, priority)
    assert store.list_tickets() == []


# ---------------------------------------------------------------- R17 Ticket numbers


def test_R17a_numbers_T_0001_and_T_0002(store: Any) -> None:
    first = store.create_ticket("First problem", "other", "normal")
    second = store.create_ticket("Second problem", "other", "normal")
    assert first["ticket_id"] == "T-0001"
    assert second["ticket_id"] == "T-0002"


def test_R17b_refused_ticket_uses_no_number(store: Any) -> None:
    assert store.create_ticket("", "other", "normal")["ok"] is False
    result = store.create_ticket("A real problem", "other", "normal")
    assert result["ok"] is True
    assert result["ticket_id"] == "T-0001"


# ---------------------------------------------------------------- R18 Separate stores


def test_R18a_two_stores_share_nothing(make_store: Callable[[], Any]) -> None:
    store_a = make_store()
    store_b = make_store()
    assert store_a.issue_refund("QB-1003", "E-401", "damaged")["ok"] is True
    assert store_a.create_ticket("Problem in A", "other", "normal")["ok"] is True
    assert store_b.list_refunds() == []
    assert store_b.list_tickets() == []
    assert store_b.create_ticket("Problem in B", "other", "normal")["ticket_id"] == "T-0001"


def test_R18b_new_store_starts_empty(store: Any) -> None:
    assert store.list_tickets() == []
    assert store.list_refunds() == []
