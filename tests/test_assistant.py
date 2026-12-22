"""Runs the assistant against the real customer data functions and demo data.

uv run --python 3.14 --with pytest --with 'moto[dynamodb]' --with boto3 pytest tests
"""

import sys
from pathlib import Path

import pytest
from test_crunch_customer import functions, load  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "assistant" / "tests"))
from test_handler import Call  # noqa: E402


@pytest.fixture
def call(functions, monkeypatch):  # noqa: F811
    monkeypatch.setattr("test_handler.BATCHES", load("batches"))
    backend = {
        "order": lambda payload: functions["order"](payload, None),
        "lookup": lambda payload: functions["lookup"](payload, None),
        "case": lambda payload: functions["case"](payload, None),
    }
    return lambda locale="en_US", **attrs: Call(backend, locale, **attrs)


def result(c):
    return c.attrs["intent"], c.attrs["urgency"], c.attrs["assistantOutcome"]


def test_maya_asks_about_her_order_and_learns_it_is_recalled(call):
    c = call(customerId="C1001").says("OrderStatus", "where is my order")
    assert "undeclared peanuts" in c.said and c.slot == "Symptoms"
    c.says("RecallReport", "no", Symptoms="no")
    assert c.slot == "WantsPerson" and "refund" in c.said
    c.says("RecallReport", "yes please", Symptoms="no", WantsPerson="yes")
    assert result(c) == ("recall", "high", "transfer") and c.attrs["illness"] == "no"
    assert c.attrs["batchId"] == "LOT-4417" and c.attrs["caseId"].startswith("CASE-")


@pytest.mark.parametrize("customer, status, lot", [("C1002", "2 0 4 2 1 está en camino", "4 4 1 7"), ("C1004", "en reparto hoy", "4 4 1 8")])
def test_diego_and_lucia_are_warned_about_an_older_order(call, customer, status, lot):
    c = call("es_US", customerId=customer).says("OrderStatus", "dónde está mi pedido")
    assert status in c.said and lot in c.said and "cacahuates no declarados" in c.said and c.slot == "Symptoms"
    c.says("RecallReport", "no", Symptoms="no").says("RecallReport", "no gracias", Symptoms="no", WantsPerson="no")
    c.says("Goodbye", "eso es todo")
    assert result(c) == ("recall", "high", "resolved") and c.attrs["caseId"].startswith("CASE-")


def test_diego_reports_an_illness_in_spanish(call):
    c = call("es_US", customerId="C1002").says("RecallReport", "mi hijo se enfermó")
    assert result(c) == ("recall", "high", "transfer")


def test_wrong_date_batch_is_handled_without_a_person(call):
    c = call(customerId="C1003").says("RecallReport", "is lot 4423 recalled", BatchCode="4423")
    c.says("RecallReport", "no", Symptoms="no", BatchCode="4423")
    assert "best-by date" in c.said and c.attrs["caseId"].startswith("CASE-")
    c.says("Goodbye")
    assert result(c) == ("recall", "normal", "resolved")


def test_unknown_caller_gives_order_number_and_postal_code(call):
    postal_code = next(c["postalCode"] for c in load("customers") if c["customerId"] == "C1002")
    c = call().says("OrderStatus", "where is order 20421", OrderNumber="20421")
    assert c.slot == "PostalCode"
    c.says("OrderStatus", postal_code, OrderNumber="20421", PostalCode=postal_code)
    assert c.attrs["orderId"] == "CR-20421" and c.action == "ElicitIntent"


def test_someone_elses_order_is_not_revealed(call):
    c = call(customerId="C1002").says("OrderStatus", "where is order 20418", OrderNumber="20418")
    assert c.slot == "OrderNumber" and c.attrs["orderId"] == "none"
