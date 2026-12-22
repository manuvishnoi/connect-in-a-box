"""Lex V2 code hook for CrunchAssistant.

Lex works out what the caller wants and this function decides what happens
next: answer, ask for something, or hand the call to a person. The results are
Lex session attributes, which the flow module copies to contact attributes.

Slots are all optional in the bot, so every question is asked from here.
"""

import json
import logging
import os
import re

from messages import flavor_name, say

log = logging.getLogger()
log.setLevel(logging.INFO)

NONE = "none"
RESULT_DEFAULTS = {
    "intent": NONE,
    "urgency": "normal",
    "assistantOutcome": NONE,
    "assistantSummary": NONE,
    "orderId": NONE,
    "batchId": NONE,
    "caseId": NONE,
}

MAX_MISSES = 3  # Times in a row we fail to understand before a person takes over.
MAX_NEGATIVE_TURNS = 3  # Upset turns before a person takes over.
NEGATIVE_SCORE = 0.7


# Callers who open with an illness should not be asked if anyone is sick. This may
# match too often, which only sends the call to a person sooner.
ILLNESS = re.compile(r"\b(sick|allerg|throwing up|vomit|enferm|alérgi|alergi)", re.IGNORECASE)


class BackendError(Exception):
    """A customer data function failed."""


def invoke_backend(function_arn, payload):
    import boto3
    from botocore.config import Config

    global _client
    if _client is None:
        # Lex waits for this function, so give up early and offer a person.
        _client = boto3.client(
            "lambda",
            config=Config(connect_timeout=2, read_timeout=6, retries={"max_attempts": 0}),
        )
    response = _client.invoke(FunctionName=function_arn, Payload=json.dumps(payload).encode())
    body = json.loads(response["Payload"].read() or b"{}")
    if response.get("FunctionError") or not isinstance(body, dict):
        raise BackendError(f"{function_arn} returned an error")
    return body


_client = None


def digits_of(value):
    return re.sub(r"\D", "", value or "")


def recalled_flavors():
    """Recalled products as the Flavor slot spells them, without apostrophes."""
    return {batch["product"].replace("'", "") for batch in recalled_batches().values()}


def recalled_batches():
    """Recalled batches, keyed by the last four digits that callers read out."""
    batches = json.loads(os.environ.get("RECALLED_BATCHES") or "[]")
    return {digits_of(batch["batchId"])[-4:]: batch for batch in batches}


class Turn:
    """One request from Lex."""

    def __init__(self, event):
        state = event.get("sessionState") or {}
        self.intent = state.get("intent") or {"name": "FallbackIntent"}
        self.name = self.intent["name"]
        self.slots = self.intent.get("slots") or {}
        self.attrs = {**RESULT_DEFAULTS, **(state.get("sessionAttributes") or {})}
        self.language = "es" if event["bot"]["localeId"].startswith("es") else "en"
        self.transcript = event.get("inputTranscript") or ""
        self.sentiment = ((event.get("interpretations") or [{}])[0]).get("sentimentResponse") or {}

    # What we know

    def slot(self, name):
        value = (self.slots.get(name) or {}).get("value") or {}
        return value.get("interpretedValue") or ""

    def attr(self, name):
        value = self.attrs.get(name) or ""
        return "" if value == NONE else value

    def count(self, name):
        total = int(self.attrs.get(name) or 0) + 1
        self.attrs[name] = str(total)
        return total

    def forget(self, *names):
        for name in names:
            self.attrs.pop(name, None)

    def text(self, key, **values):
        return say(self.language, key, **values)

    def caller(self):
        known = {
            "customerId": self.attr("customerId"),
            "phone": self.attr("phone"),
            "language": self.language,
        }
        return {key: value for key, value in known.items() if value}

    # What to do next

    def _respond(self, action, state, *messages):
        spoken = " ".join(m.strip() for m in messages if m and m.strip())
        response = {
            "sessionState": {
                "dialogAction": action,
                "sessionAttributes": {k: str(v) for k, v in self.attrs.items()},
            }
        }
        if state is not None:
            response["sessionState"]["intent"] = {
                "name": self.name,
                "slots": self.slots,
                "state": state,
            }
        if spoken:
            response["messages"] = [{"contentType": "PlainText", "content": spoken[:1000]}]
        return response

    def ask(self, slot, *messages):
        """Ask for a slot. Without a message, Lex uses the slot's own prompt."""
        self.attrs["pending"] = slot
        self.slots[slot] = None
        return self._respond({"type": "ElicitSlot", "slotToElicit": slot}, "InProgress", *messages)

    def listen(self, *messages):
        """Say something, then wait for the caller to say what they want."""
        self.forget("pending", "active")
        return self._respond({"type": "ElicitIntent"}, None, *messages)

    def answered(self, *messages):
        return self.listen(*messages, self.text("anything_else"))

    def close(self, outcome, *messages):
        self.forget("pending", "active")
        self.attrs["assistantOutcome"] = outcome
        # Connect takes its error branch unless the intent is fulfilled.
        return self._respond({"type": "Close"}, "Fulfilled", *messages)

    def transfer(self, summary, *messages):
        if not self.attr("intent"):
            self.attrs["intent"] = "support"
        self.attrs["assistantSummary"] = summary[:250]
        return self.close("transfer", *messages)


def order_status(turn):
    turn.attrs["intent"] = "order_status"
    number = digits_of(turn.slot("OrderNumber"))

    if not number:
        # Try the newest order first, so most callers never need a number.
        if turn.attr("customerId") and not turn.attr("latestOrderGiven"):
            turn.attrs["latestOrderGiven"] = "true"
            order = invoke_backend(os.environ["ORDER_STATUS_ARN"], turn.caller())
            if order.get("reason") == "ok":
                return tell_order(turn, order)
        return turn.ask("OrderNumber")

    request = {**turn.caller(), "orderId": number}
    postal_code = digits_of(turn.slot("PostalCode"))
    if postal_code:
        request["postalCode"] = postal_code.zfill(5)  # Lex drops leading zeros.
    order = invoke_backend(os.environ["ORDER_STATUS_ARN"], request)
    reason = order.get("reason")

    if reason == "ok":
        return tell_order(turn, order)
    if reason == "verify_needed" and not postal_code:
        return turn.ask("PostalCode")
    if turn.count("orderMisses") < 2:
        turn.slots["PostalCode"] = None
        return turn.ask("OrderNumber", order.get("spokenSummary"), turn.text("order_retry"))
    return turn.transfer(f"Asked about order {number}, which could not be found.", turn.text("transfer"))


def tell_order(turn, order):
    turn.forget("orderMisses")
    turn.attrs["latestOrderGiven"] = "true"
    turn.attrs["orderId"] = order.get("orderId") or NONE
    turn.attrs["assistantSummary"] = f"Told the status of order {order.get('orderId')}: {order.get('status')}."
    if order.get("recallAffected") == "true" and not turn.attr("caseId"):
        # The order holds a recalled batch, which matters more than its status.
        turn.attrs["batchId"] = order.get("recallBatchId") or NONE
        turn.attrs["intent"] = "recall"
        turn.attrs["active"] = turn.name = "RecallReport"
        turn.slots = {"Symptoms": None, "BatchCode": None}
        return turn.ask("Symptoms", order.get("spokenSummary"), turn.text("recall_pivot"))
    return turn.answered(order.get("spokenSummary"))


def new_order(turn):
    turn.attrs["intent"] = "new_order"
    flavor, quantity = turn.slot("Flavor"), digits_of(turn.slot("Quantity"))
    if flavor in recalled_flavors():
        return turn.ask("Flavor", turn.text("flavor_recalled"))
    if not flavor:
        return turn.ask("Flavor")
    if not quantity:
        return turn.ask("Quantity")
    return turn.transfer(
        f"Wants to order {quantity} x {flavor}.",
        turn.text("new_order", quantity=quantity, flavor=flavor_name(turn.language, flavor)),
    )


def recall(turn, batch_unknown=False):
    turn.attrs["intent"] = "recall"
    symptoms = turn.slot("Symptoms")
    if not symptoms and ILLNESS.search(turn.transcript):
        symptoms = "yes"

    # Safety first: ask about illness before anything else.
    if not symptoms:
        return turn.ask("Symptoms")
    if symptoms != "no":
        turn.attrs["urgency"] = "high"
        sick = symptoms == "yes"
        summary = "Someone got sick after eating the product." if sick else "Caller is not sure if someone got sick."
        open_case(turn, summary, illness=sick)
        return turn.transfer(summary, turn.text("recall_sick" if sick else "recall_unsure"))

    said = digits_of(turn.slot("BatchCode"))[-4:]
    batches = recalled_batches()
    if said in batches:
        turn.attrs["batchId"] = batches[said]["batchId"]
    elif said:
        if turn.attr("batchId"):
            turn.attrs["batchId"] = NONE
        turn.attrs["assistantSummary"] = f"Batch {said} is not part of the recall. No one is sick."
        return turn.answered(turn.text("recall_clear", digits=" ".join(said)))

    if turn.attr("batchId"):
        digits = digits_of(turn.attr("batchId"))[-4:]
        batch = batches.get(digits) or {}
        severity = "moderate" if batch.get("severity") == "moderate" else "high"
        reason = batch.get("reasonEs" if turn.language == "es" else "reason") or "safety"
        summary = f"Has recalled batch {turn.attr('batchId')} ({severity} severity). No one is sick."
        advice = turn.text(f"recall_{severity}", digits=" ".join(digits), reason=reason.lower())
    elif batch_unknown:
        summary = "May have a recalled bag, could not read the batch number. No one is sick."
        advice = turn.text("recall_unknown_batch")
    else:
        return turn.ask("BatchCode")

    case = open_case(turn, summary)
    if not case or turn.attrs["urgency"] == "high":
        return turn.transfer(summary, advice, turn.text("recall_transfer"))
    turn.attrs["assistantSummary"] = summary
    return turn.answered(advice, case.get("spokenSummary"))


def open_case(turn, summary, illness=False):
    """Open a recall case. If that fails, the main flow opens one instead."""
    request = {
        **turn.caller(),
        "intent": "recall",
        "urgency": turn.attrs["urgency"],
        "summary": summary,
        "illness": "true" if illness else "false",
        "orderId": turn.attr("orderId"),
        "batchId": turn.attr("batchId"),
        "contactId": turn.attr("callContactId"),
    }
    try:
        case = invoke_backend(os.environ["CREATE_CASE_ARN"], {k: v for k, v in request.items() if v})
    except Exception:
        log.exception("Could not open a case")
        return None
    if not case.get("caseId"):
        return None
    turn.attrs["caseId"] = case["caseId"]
    if case.get("urgency") == "high":
        turn.attrs["urgency"] = "high"
    return case


def support(turn):
    turn.attrs["intent"] = "support"
    return turn.transfer(f"Needs support. Said: {turn.transcript}", turn.text("transfer"))


def speak_to_agent(turn):
    done = turn.attr("assistantSummary")
    return turn.transfer(f"Asked for a person. {done}".strip(), turn.text("transfer"))


def goodbye(turn):
    if not turn.attr("intent"):
        turn.attrs["intent"] = "support"
    return turn.close("resolved", turn.text("goodbye"))


def not_understood(turn, pending):
    """The caller did not answer the question we asked, or we did not follow."""
    if pending == "Symptoms":
        turn.attrs["intent"] = "recall"
        turn.attrs["urgency"] = "high"  # Never guess that everyone is fine.
        summary = "Recall call. Could not tell if someone is sick."
        open_case(turn, summary)
        return turn.transfer(summary, turn.text("recall_unsure"))
    if pending == "BatchCode":
        turn.name = "RecallReport"
        turn.slots = {
            "Symptoms": {"value": {"originalValue": "no", "interpretedValue": "no", "resolvedValues": ["no"]}},
            "BatchCode": None,
        }
        return recall(turn, batch_unknown=True)
    if pending in ("OrderNumber", "PostalCode"):
        turn.attrs["intent"] = "order_status"
        return turn.transfer("Asked about an order, number not understood.", turn.text("order_not_understood"))
    if pending in ("Flavor", "Quantity"):
        turn.attrs["intent"] = "new_order"
        return turn.transfer("Wants to place an order.", turn.text("transfer"))

    misses = turn.count("misses")
    if misses >= MAX_MISSES:
        return turn.transfer("The assistant could not understand the caller.", turn.text("give_up"))
    return turn.listen(turn.text("rephrase" if misses == 1 else "rephrase_again"))


INTENTS = {
    "OrderStatus": order_status,
    "NewOrder": new_order,
    "RecallReport": recall,
    "Support": support,
    "SpeakToAgent": speak_to_agent,
    "Goodbye": goodbye,
}


def is_upset(turn):
    """Count upset turns. Lex can call us twice for one turn, so skip repeats."""
    if turn.transcript and turn.transcript != turn.attrs.get("lastHeard"):
        turn.attrs["lastHeard"] = turn.transcript[:200]
        score = float((turn.sentiment.get("sentimentScore") or {}).get("negative") or 0)
        if turn.sentiment.get("sentiment") == "NEGATIVE" and score >= NEGATIVE_SCORE:
            turn.count("negativeTurns")
    return int(turn.attrs.get("negativeTurns") or 0) >= MAX_NEGATIVE_TURNS


def decide(turn):
    pending = turn.attrs.get("pending")
    upset = is_upset(turn)

    if turn.name not in INTENTS:
        return not_understood(turn, pending)
    turn.forget("misses")

    if turn.attrs.get("active") != turn.name:
        turn.forget("pending", "slotMisses")
        turn.attrs["active"] = turn.name
        pending = None

    # Callers who mention the recall always get the safety questions.
    if upset and turn.name in ("OrderStatus", "NewOrder"):
        turn.attrs["intent"] = "order_status" if turn.name == "OrderStatus" else "new_order"
        return turn.transfer(f"Caller is upset. Said: {turn.transcript}", turn.text("transfer_upset"))

    if pending and not turn.slot(pending):
        if turn.count("slotMisses") >= 2:
            turn.forget("slotMisses")
            return not_understood(turn, pending)
        return turn.ask(pending)
    turn.forget("slotMisses")
    return INTENTS[turn.name](turn)


def lambda_handler(event, _context=None):
    turn = Turn(event)
    asked = turn.name
    try:
        response = decide(turn)
    except Exception:
        log.exception("Handing the caller to a person after an error")
        response = turn.transfer("The assistant had a technical problem.", turn.text("transfer_error"))
    # No transcripts or customer details in the logs.
    log.info(
        json.dumps(
            {
                "intent": asked,
                "locale": event["bot"]["localeId"],
                "action": response["sessionState"]["dialogAction"],
                "outcome": turn.attrs["assistantOutcome"],
                "urgency": turn.attrs["urgency"],
            }
        )
    )
    return response
