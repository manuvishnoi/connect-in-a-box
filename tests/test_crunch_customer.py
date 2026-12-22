"""Runs the three functions with the demo data and a simulated table for cases.

uv run --python 3.14 --with pytest --with 'moto[dynamodb]' --with boto3 pytest tests
"""

import importlib
import json
import re
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "lambda" / "crunch-customer" / "data"
sys.path.insert(0, str(ROOT / "lambda" / "crunch-customer"))


def load(name):
    return json.loads((DATA / f"{name}.json").read_text())


@pytest.fixture
def functions(monkeypatch):
    for name, value in {
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "CASES_TABLE": "cases",
        "DEMO_CALLERS": '{"+12025550199": "C1004"}',
    }.items():
        monkeypatch.setenv(name, value)
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName="cases",
            BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[
                {"AttributeName": name, "AttributeType": "S"} for name in ("caseId", "customerId", "createdAt")
            ],
            KeySchema=[{"AttributeName": "caseId", "KeyType": "HASH"}],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "byCustomer",
                    "KeySchema": [
                        {"AttributeName": "customerId", "KeyType": "HASH"},
                        {"AttributeName": "createdAt", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        )
        for name in ("common", "customer_lookup", "order_status", "create_case"):
            sys.modules.pop(name, None)
        yield {
            "lookup": importlib.import_module("customer_lookup").handler,
            "order": importlib.import_module("order_status").handler,
            "case": importlib.import_module("create_case").handler,
        }


def flow_event(phone=None, attributes=None, contact_id="contact-1", **parameters):
    return {
        "Name": "ContactFlowEvent",
        "Details": {
            "Parameters": parameters,
            "ContactData": {
                "Attributes": attributes or {},
                "ContactId": contact_id,
                "InitialContactId": contact_id,
                "CustomerEndpoint": {"Address": phone, "Type": "TELEPHONE_NUMBER"} if phone else None,
            },
        },
    }


def assert_flat_strings(result):
    assert all(isinstance(value, str) for value in result.values()), result


def documented_outputs(heading):
    text = (ROOT / "docs" / "crunch-customer-data.md").read_text()
    table = text.split(f"## {heading}\n")[1].split("\n## ")[0].split("| Output |")[1].split("\n\n")[0]
    return {key for row in table.splitlines()[2:] for key in re.findall(r"`(\w+)`", row.split("|")[1])}


# Lookup


@pytest.mark.parametrize("customer", load("customers"), ids=lambda c: c["customerId"])
def test_every_customer_is_recognized_by_phone(functions, customer):
    result = functions["lookup"](flow_event(customer["phone"]), None)
    assert result["found"] == "true"
    assert result["customerId"] == customer["customerId"]
    assert result["language"] == customer["language"]
    assert_flat_strings(result)
    assert all(value for key, value in result.items() if key.startswith("screen"))


def test_recall_and_newest_order(functions):
    result = functions["lookup"](flow_event("+15125550101"), None)
    assert result["latestOrderId"] == "CR-20418"
    assert result["openOrderCount"] == "1"
    assert (result["recallAffected"], result["recallBatchId"]) == ("true", "LOT-4417")
    assert result["recallSeverity"] == "high"
    assert "do not eat it, because it contains undeclared peanuts" in result["greeting"]


def test_spanish_greeting(functions):
    result = functions["lookup"](flow_event("+13055550102"), None)
    assert result["greeting"].startswith("Hola, Diego")
    assert "no lo coma, porque contiene cacahuates no declarados" in result["greeting"]


def test_unknown_and_hidden_callers(functions):
    for event in (flow_event("+12025550150"), flow_event("anonymous"), flow_event(), {}, None):
        result = functions["lookup"](event, None)
        assert (result["found"], result["vipTier"], result["language"]) == ("false", "none", "en")
        assert_flat_strings(result)
        assert all(value for key, value in result.items() if key.startswith("screen"))


def test_known_and_unknown_return_the_same_keys(functions):
    known = functions["lookup"](flow_event("+15125550101"), None)
    unknown = functions["lookup"](flow_event("+12025550150"), None)
    assert known.keys() == unknown.keys()


def test_real_phone_can_play_a_customer(functions):
    result = functions["lookup"](flow_event("+12025550199"), None)
    assert result["customerId"] == "C1004"


def test_agent_screen_uses_attributes_without_a_phone(functions):
    event = flow_event(attributes={"customerId": "C1003", "intent": "order_status", "urgency": "high"})
    result = functions["lookup"](event, None)
    assert result["screenHeading"] == "Priya Raman"
    assert result["screenIntent"] == "Order status"
    assert result["screenNextStep"].startswith("Urgent")


# Order status


def test_flat_input_and_newest_order(functions):
    result = functions["order"]({"phone": "(512) 555-0101"}, None)
    assert (result["orderId"], result["reason"]) == ("CR-20418", "ok")


@pytest.mark.parametrize("spoken", ["CR-20421", "20421", "2 0 4 2 1", "cr 20421"])
def test_order_number_formats(functions, spoken):
    result = functions["order"]({"customerId": "C1002", "orderId": spoken}, None)
    assert result["orderId"] == "CR-20421"
    assert result["spokenSummary"].startswith("Su pedido 2 0 4 2 1 está en camino. Debe llegar el ")


def test_someone_elses_order_looks_missing(functions):
    other = functions["order"]({"customerId": "C1005", "orderId": "CR-20418"}, None)
    missing = functions["order"]({"customerId": "C1005", "orderId": "CR-99999"}, None)
    assert other == missing
    assert other["reason"] == "not_found"


def test_unrecognized_caller_needs_the_postal_code(functions):
    ask = {"phone": "+12025550150", "orderId": "20418"}
    assert functions["order"](ask, None)["reason"] == "verify_needed"
    assert functions["order"]({**ask, "postalCode": "00000"}, None)["reason"] == "not_found"
    assert functions["order"]({**ask, "postalCode": "7 8 7 0 1"}, None)["found"] == "true"
    assert functions["order"]({"phone": "+12025550150"}, None)["reason"] == "verify_needed"


def test_customer_without_orders(functions):
    assert functions["order"]({"customerId": "C1008"}, None)["reason"] == "no_orders"


@pytest.mark.parametrize("order", load("orders"), ids=lambda o: o["orderId"])
@pytest.mark.parametrize("language", ["en", "es"])
def test_every_order_in_both_languages(functions, order, language):
    result = functions["order"](
        {"customerId": order["customerId"], "orderId": order["orderId"], "language": language}, None
    )
    assert result["found"] == "true"
    assert result["language"] == language
    assert_flat_strings(result)
    assert result["recallAffected"] == ("true" if order["batchId"] else "false")


# Cases


def test_case_is_opened_once_and_shown_on_the_next_call(functions):
    event = flow_event("+13125550105", intent="support", summary="Crushed bag")
    first = functions["case"](event, None)
    again = functions["case"](event, None)
    assert (first["created"], again["created"]) == ("true", "false")
    assert first["caseId"] == again["caseId"]
    assert_flat_strings(first)

    lookup = functions["lookup"](flow_event("+13125550105", contact_id="contact-2"), None)
    assert (lookup["openCaseId"], lookup["openCaseSummary"]) == (first["caseId"], "Crushed bag")


def test_agent_reuses_the_case_from_the_call(functions):
    attributes = {"customerId": "C1001", "intent": "recall"}
    call = functions["case"](flow_event("+15125550101", attributes, "voice-1"), None)
    agent = functions["case"](
        flow_event(attributes=attributes, contact_id="guide-1", contactId="voice-1"), None
    )
    assert agent["caseId"] == call["caseId"]


def test_illness_and_recall_are_urgent(functions):
    sick = functions["case"](flow_event("+12065550103", intent="support", illness="true"), None)
    assert sick["urgency"] == "high"
    assert "911" in sick["spokenSummary"]

    def urgency(contact, **parameters):
        return functions["case"](flow_event(contact_id=contact, **parameters), None)["urgency"]

    assert urgency("a", intent="recall", batchId="4417") == "high"
    assert urgency("d", intent="recall", illness="unsure") == "high"
    assert urgency("b", intent="recall", batchId="LOT-4423") == "normal"
    assert urgency("c", intent="order_status", batchId="4417") == "normal"


def test_repeat_call_can_only_raise_urgency(functions):
    functions["case"](flow_event("+13125550105", intent="recall"), None)
    raised = functions["case"](flow_event("+13125550105", intent="recall", illness="true"), None)
    after = functions["case"](flow_event("+13125550105", intent="recall"), None)
    assert (raised["urgency"], after["urgency"]) == ("high", "high")


def test_a_more_serious_report_replaces_the_summary(functions):
    def report(summary, **parameters):
        event = flow_event("+13125550105", intent="recall", batchId="4417", summary=summary, **parameters)
        case_id = functions["case"](event, None)["caseId"]
        case = boto3.resource("dynamodb").Table("cases").get_item(Key={"caseId": case_id})["Item"]
        return case["summary"], case["illness"], case["urgency"]

    assert report("No one is sick.", illness="no") == ("No one is sick.", False, "high")
    assert report("Not clear.", illness="unsure") == ("Not clear.", False, "high")
    assert report("Someone is sick.", illness="yes") == ("Someone is sick.", True, "high")
    # Later, less serious reports and retries change nothing.
    for illness in ("no", "unsure", "yes"):
        assert report("Something else.", illness=illness) == ("Someone is sick.", True, "high")


def test_unknown_caller_case_keeps_only_the_last_digits(functions):
    result = functions["case"](flow_event("+12025550150", intent="nonsense"), None)
    assert (result["customerId"], result["intent"]) == ("", "support")
    stored = boto3.resource("dynamodb").Table("cases").get_item(Key={"caseId": result["caseId"]})["Item"]
    assert "+12025550150" not in json.dumps(stored, default=str)
    assert stored["phoneLast4"] == "0150"


def test_case_number_collision_uses_the_next_number(functions):
    table = boto3.resource("dynamodb").Table("cases")
    first = functions["case"](flow_event(contact_id="x"), None)
    table.update_item(
        Key={"caseId": first["caseId"]},
        UpdateExpression="SET dedupeKey = :other",
        ExpressionAttributeValues={":other": "someone-else#support"},
    )
    second = functions["case"](flow_event(contact_id="x"), None)
    assert second["created"] == "true"
    assert second["caseId"] != first["caseId"]


# Data and wiring


def test_outputs_match_the_documentation(functions):
    lookup = functions["lookup"](flow_event("+15125550101"), None)
    assert {key for key in lookup if not key.startswith("screen")} == documented_outputs("crunch-customer-lookup")
    assert documented_outputs("crunch-order-status") <= functions["order"]({"customerId": "C1001"}, None).keys()
    assert functions["order"]({"customerId": "C1001"}, None).keys() == functions["order"]({}, None).keys()
    assert documented_outputs("crunch-create-case") <= functions["case"]({}, None).keys()


def test_agent_screen_reads_only_real_outputs(functions):
    used = set(re.findall(r"\$\.External\.(\w+)", (ROOT / "customer_screen.tf").read_text()))
    outputs = functions["lookup"]({}, None).keys() | functions["case"]({}, None).keys()
    assert used and used <= outputs


def test_data_is_fictional_and_consistent():
    customers, orders, batches = load("customers"), load("orders"), load("batches")
    for customer in customers:
        assert re.fullmatch(r"\+1\d{3}55501\d{2}", customer["phone"])
        assert customer["email"].endswith("@example.com")
    assert len({customer["phone"] for customer in customers}) == len(customers)
    ids = {customer["customerId"] for customer in customers}
    products = {batch["batchId"]: batch["product"] for batch in batches}
    for order in orders:
        assert order["customerId"] in ids
        assert not order["batchId"] or products[order["batchId"]] in order["items"]
