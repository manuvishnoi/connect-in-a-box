"""Plays conversations against the code hook, with the customer data functions
faked. Run: python3 -m unittest discover assistant/tests"""

import json
import logging
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "lambda"))

import handler  # noqa: E402
import messages  # noqa: E402

LUCIA = {"found": "true", "customerId": "C1004", "recallAffected": "true", "recallBatchId": "LOT-4417", "recallOrderId": "CR-20398"}
BATCHES = [
    {"batchId": "LOT-4417", "product": "Blazin' Chili Lime", "severity": "high", "reason": "Undeclared peanuts", "reasonEs": "Cacahuates no declarados"},
    {"batchId": "LOT-4423", "product": "Blazin' Chili Lime", "severity": "moderate", "reason": "Wrong best-by date", "reasonEs": "Fecha incorrecta"},
]
OK_ORDER = {"reason": "ok", "orderId": "CR-20421", "status": "shipped", "recallAffected": "false", "spokenSummary": "On its way."}
RECALLED_ORDER = {**OK_ORDER, "orderId": "CR-20418", "status": "recall_hold", "recallAffected": "true", "recallBatchId": "LOT-4417"}


class Call:
    """A caller talking to the bot. Keeps session state the way Lex does."""

    def __init__(self, backend, locale="en_US", **attrs):
        self.backend = {"lookup": {"found": "false"}, **backend}
        self.locale = locale
        self.attrs = {"callContactId": "contact-1", "phone": "+12125550101", **attrs}
        self.requests = []

    def _invoke(self, arn, payload):
        if arn != "lookup":
            self.requests.append((arn, payload))
        result = self.backend[arn]
        if callable(result):
            result = result(payload)
        if isinstance(result, Exception):
            raise result
        return result

    def says(self, intent, text="hello", sentiment="NEUTRAL", source="DialogCodeHook", **slots):
        event = {
            "invocationSource": source,
            "inputTranscript": text,
            "bot": {"localeId": self.locale},
            "interpretations": [{"sentimentResponse": {"sentiment": sentiment, "sentimentScore": {"negative": 0.9 if sentiment == "NEGATIVE" else 0.0}}}],
            "sessionState": {
                "sessionAttributes": dict(self.attrs),
                "intent": {
                    "name": intent,
                    "slots": {k: {"value": {"interpretedValue": v}} if v else None for k, v in slots.items()},
                },
            },
        }
        env = {"CUSTOMER_LOOKUP_ARN": "lookup", "ORDER_STATUS_ARN": "order", "CREATE_CASE_ARN": "case", "RECALLED_BATCHES": json.dumps(BATCHES)}
        with mock.patch.dict(os.environ, env), mock.patch.object(handler, "invoke_backend", self._invoke):
            response = handler.lambda_handler(event)
        state = response["sessionState"]
        self.attrs = state["sessionAttributes"]
        self.action = state["dialogAction"]["type"]
        self.slot = state["dialogAction"].get("slotToElicit")
        self.intent = (state.get("intent") or {}).get("name")
        self.state = (state.get("intent") or {}).get("state")
        self.said = (response.get("messages") or [{"content": ""}])[0]["content"]
        assert all(isinstance(v, str) for v in self.attrs.values())
        return self


def result(call):
    return tuple(call.attrs[name] for name in ("intent", "illness", "urgency", "assistantOutcome"))


def case(urgency="normal"):
    return {"caseId": "CASE-123456", "urgency": urgency, "spokenSummary": "Case opened."}


def case_with_rules(payload):
    urgent = payload.get("illness") in ("yes", "unsure") or payload.get("batchId") == "LOT-4417" or payload["urgency"] == "high"
    return case("high" if urgent else "normal")


class OrderTests(unittest.TestCase):
    def test_known_caller_hears_newest_order_without_a_number(self):
        call = Call({"order": OK_ORDER}, customerId="C1002").says("OrderStatus", OrderNumber=None)
        self.assertEqual(call.action, "ElicitIntent")
        self.assertIn("On its way.", call.said)
        self.assertEqual(call.requests, [("order", {"customerId": "C1002", "phone": "+12125550101", "language": "en"})])
        call.says("OrderStatus", "another order", OrderNumber=None)
        self.assertEqual(call.slot, "OrderNumber")
        call.says("Goodbye", "no thanks")
        self.assertEqual((call.action, call.state), ("Close", "Fulfilled"))
        self.assertEqual((call.attrs["intent"], call.attrs["assistantOutcome"]), ("order_status", "resolved"))

    def test_unknown_caller_is_verified_by_postal_code(self):
        def order(payload):
            return OK_ORDER if payload.get("postalCode") == "02139" else {"reason": "verify_needed", "spokenSummary": "x"}

        call = Call({"order": order}).says("OrderStatus", OrderNumber=None)
        self.assertEqual(call.slot, "OrderNumber")
        call.says("OrderStatus", "20421", OrderNumber="20421")
        self.assertEqual(call.slot, "PostalCode")
        call.says("OrderStatus", "02139", OrderNumber="20421", PostalCode="2139")
        self.assertIn("On its way.", call.said)

    def test_wrong_number_twice_goes_to_a_person(self):
        call = Call({"order": {"reason": "not_found", "spokenSummary": "Not found."}}, customerId="C1001")
        call.says("OrderStatus", "99999", OrderNumber="99999")
        self.assertEqual(call.slot, "OrderNumber")
        call.says("OrderStatus", "88888", OrderNumber="88888")
        self.assertEqual((call.action, call.attrs["assistantOutcome"], call.attrs["intent"]), ("Close", "transfer", "order_status"))

    def test_number_not_understood_goes_to_a_person(self):
        call = Call({}).says("OrderStatus", OrderNumber=None)
        call.says("FallbackIntent", "mumble", source="FulfillmentCodeHook")
        self.assertEqual((call.attrs["assistantOutcome"], call.attrs["intent"]), ("transfer", "order_status"))

    def test_recalled_order_switches_to_the_recall(self):
        call = Call({"order": RECALLED_ORDER, "case": case_with_rules}, customerId="C1001").says("OrderStatus", OrderNumber=None)
        self.assertEqual((call.intent, call.slot, call.attrs["batchId"]), ("RecallReport", "Symptoms", "LOT-4417"))
        call.says("RecallReport", "yes", Symptoms="yes")
        self.assertEqual((call.attrs["urgency"], call.attrs["assistantOutcome"]), ("high", "transfer"))
        self.assertEqual(call.requests[-1][1]["orderId"], "CR-20418")

    def test_backend_failure_goes_to_a_person(self):
        with self.assertLogs(level=logging.ERROR):
            call = Call({"order": handler.BackendError("down")}, customerId="C1001").says("OrderStatus", OrderNumber=None)
        self.assertEqual((call.attrs["intent"], call.attrs["assistantOutcome"]), ("order_status", "transfer"))


class RecallTests(unittest.TestCase):
    def start(self, **kwargs):
        call = Call({"case": case_with_rules}, **kwargs).says("RecallReport", Symptoms=None, BatchCode=None)
        self.assertEqual(call.slot, "Symptoms")
        return call

    def test_illness_is_asked_first_even_with_a_batch(self):
        call = Call({"case": case_with_rules}).says("RecallReport", "is lot 4417 recalled", Symptoms=None, BatchCode="4417")
        self.assertEqual(call.slot, "Symptoms")

    def test_sick_or_unsure_is_urgent(self):
        for answer in ("yes", "unsure"):
            call = self.start().says("RecallReport", Symptoms=answer)
            self.assertEqual((call.action, call.attrs["urgency"], call.attrs["assistantOutcome"]), ("Close", "high", "transfer"))
            self.assertEqual(call.attrs["caseId"], "CASE-123456")
            self.assertEqual((call.requests[-1][1]["illness"], call.attrs["illness"]), (answer, answer))
            self.assertIn("9 1 1", call.said)

    def test_opening_with_an_illness_skips_the_question(self):
        for locale, text in (("en_US", "my son got sick"), ("es_US", "tuve una reacción alérgica")):
            call = Call({"case": case_with_rules}, locale).says("RecallReport", text, Symptoms=None)
            self.assertEqual((call.action, call.attrs["urgency"], call.attrs["assistantOutcome"]), ("Close", "high", "transfer"))

    def test_illness_is_heard_on_every_turn(self):
        for locale, text in (
            ("en_US", "my daughter can't breathe after eating your chips"),
            ("en_US", "he broke out in hives and we are in the hospital"),
            ("es_US", "mi hija no puede respirar"),
            ("es_US", "le salieron ronchas"),
        ):
            for intent in ("FallbackIntent", "Support", "OrderStatus", "SpeakToAgent", "Goodbye"):
                call = Call({"case": case_with_rules}, locale).says(intent, text)
                self.assertEqual(result(call), ("recall", "yes", "high", "transfer"), (intent, text))
                self.assertEqual(call.attrs["caseId"], "CASE-123456")
        self.assertEqual(result(Call({}).says("Support", "I'm sick of waiting"))[1], "none")

    def test_illness_remembered_later_is_heard(self):
        call = self.start().says("RecallReport", "no", Symptoms="no").says("FallbackIntent", "wait, my son is throwing up")
        self.assertEqual(result(call), ("recall", "yes", "high", "transfer"))

    def test_no_nobody_is_sick_is_a_no(self):
        call = self.start().says("RecallReport", "no, nobody is sick", Symptoms="no")
        self.assertEqual((call.slot, call.attrs["illness"]), ("BatchCode", "no"))
        call = self.start().says("RecallReport", "no but he can't breathe", Symptoms="no")
        self.assertEqual(call.attrs["illness"], "yes")

    def test_unanswered_illness_question_is_urgent(self):
        for intent in ("SpeakToAgent", "Goodbye", "OrderStatus", "Support", "FallbackIntent"):
            call = self.start().says(intent, "something else")
            self.assertEqual(result(call), ("recall", "unsure", "high", "transfer"), intent)
        call = self.start().says("RecallReport", "recall")
        self.assertEqual(call.slot, "Symptoms")
        call.says("RecallReport", "recall")
        self.assertEqual(result(call), ("recall", "unsure", "high", "transfer"))

    def test_unclear_illness_answer_is_urgent(self):
        call = self.start().says("FallbackIntent", "mumble", source="FulfillmentCodeHook")
        self.assertEqual((call.attrs["urgency"], call.attrs["assistantOutcome"], call.attrs["intent"]), ("high", "transfer", "recall"))

    def test_high_severity_batch_is_finished_by_the_bot(self):
        call = self.start().says("RecallReport", "no", Symptoms="no")
        self.assertEqual(call.slot, "BatchCode")
        call.says("RecallReport", "4417", Symptoms="no", BatchCode="4417")
        self.assertIn("undeclared peanuts", call.said)
        self.assertIn("Case opened.", call.said)
        self.assertEqual((call.slot, call.attrs["illness"], call.attrs["batchId"]), ("WantsPerson", "no", "LOT-4417"))
        call.says("RecallReport", "no thanks", Symptoms="no", BatchCode="4417", WantsPerson="no")
        self.assertEqual(call.action, "ElicitIntent")
        call.says("Goodbye", "bye")
        self.assertEqual((call.attrs["intent"], call.attrs["assistantOutcome"]), ("recall", "resolved"))

    def test_peanut_caller_can_still_have_a_person(self):
        for answer in (("RecallReport", {"Symptoms": "no", "WantsPerson": "yes"}), ("FallbackIntent", {}), ("SpeakToAgent", {})):
            call = Call({"case": case_with_rules, "lookup": LUCIA}, customerId="C1004")
            call.says("RecallReport").says("RecallReport", "no", Symptoms="no")
            self.assertEqual(call.slot, "WantsPerson")
            call.says(answer[0], "please", **answer[1])
            self.assertEqual((call.attrs["intent"], call.attrs["illness"], call.attrs["assistantOutcome"]), ("recall", "no", "transfer"))

    def test_moderate_batch_is_handled_by_the_bot(self):
        call = self.start(locale="es_US")
        call.says("RecallReport", "no", Symptoms="no").says("RecallReport", "4423", Symptoms="no", BatchCode="4423")
        self.assertEqual((call.action, call.attrs["urgency"]), ("ElicitIntent", "normal"))
        self.assertIn("fecha incorrecta", call.said)
        self.assertEqual(call.requests[-1][1]["language"], "es")
        call.says("Goodbye")
        self.assertEqual((call.attrs["intent"], call.attrs["assistantOutcome"], call.attrs["caseId"]), ("recall", "resolved", "CASE-123456"))

    def test_safe_batch_is_read_back(self):
        call = self.start().says("RecallReport", Symptoms="no").says("RecallReport", "4419", Symptoms="no", BatchCode="4419")
        self.assertIn("4 4 1 9", call.said)
        self.assertEqual(call.requests, [])
        self.assertEqual(call.attrs["batchId"], "none")

    def test_unreadable_batch_is_treated_as_recalled(self):
        call = self.start().says("RecallReport", Symptoms="no").says("FallbackIntent", "I can't find it", source="FulfillmentCodeHook")
        self.assertIn("don't eat it", call.said)
        self.assertEqual((call.action, call.attrs["caseId"]), ("ElicitIntent", "CASE-123456"))

    def test_case_failure_still_reaches_a_person(self):
        with self.assertLogs(level=logging.ERROR):
            call = Call({"case": handler.BackendError("down")}).says("RecallReport", Symptoms="yes")
        self.assertEqual((call.attrs["caseId"], call.attrs["urgency"], call.attrs["assistantOutcome"]), ("none", "high", "transfer"))


class BatchAtHomeTests(unittest.TestCase):
    """The caller's order history holds a recalled batch."""

    def call(self, **backend):
        return Call({"order": OK_ORDER, "case": case_with_rules, "lookup": LUCIA, **backend}, customerId="C1004")

    def test_safe_order_still_leads_to_the_warning(self):
        call = self.call().says("OrderStatus")
        self.assertEqual((call.slot, call.attrs["intent"]), ("Symptoms", "recall"))
        for words in ("On its way.", "undeclared peanuts", "don't eat it", "2 0 3 9 8"):
            self.assertIn(words, call.said)
        call.says("Goodbye", "bye")
        self.assertEqual(call.attrs["illness"], "unsure")

    def test_goodbye_waits_for_the_warning(self):
        call = self.call().says("Goodbye", "never mind, bye")
        self.assertEqual(call.slot, "Symptoms")
        self.assertIn("undeclared peanuts", call.said)

    def test_no_one_reads_the_lot_off_the_bag(self):
        call = self.call().says("RecallReport").says("RecallReport", "no", Symptoms="no")
        self.assertEqual((call.slot, call.attrs["batchId"], call.attrs["orderId"]), ("WantsPerson", "LOT-4417", "CR-20398"))

    def test_batch_is_saved_on_the_illness_case(self):
        call = self.call().says("RecallReport", "my kid is sick")
        self.assertEqual((call.requests[-1][1]["batchId"], call.requests[-1][1]["orderId"]), ("LOT-4417", "CR-20398"))

    def test_safe_or_milder_bag_does_not_hide_the_dangerous_one(self):
        for lot in ("4419", "4423"):
            call = self.call().says("RecallReport", BatchCode=lot).says("RecallReport", "no", Symptoms="no", BatchCode=lot)
            self.assertEqual((call.slot, call.attrs["batchId"]), ("WantsPerson", "LOT-4417"))
            self.assertIn("undeclared peanuts", call.said)

    def test_lookup_failure_does_not_stop_the_call(self):
        with self.assertLogs(level=logging.ERROR):
            call = self.call(lookup=handler.BackendError("down")).says("OrderStatus")
        self.assertEqual(call.action, "ElicitIntent")
        call.backend["lookup"] = LUCIA
        self.assertEqual(call.says("Goodbye").slot, "Symptoms")


class OtherTests(unittest.TestCase):
    def test_new_order_collects_details_and_refuses_the_recalled_flavor(self):
        call = Call({}).says("NewOrder", Flavor="Blazin Chili Lime", Quantity="6")
        self.assertEqual(call.slot, "Flavor")
        self.assertIn("recall", call.said)
        call.says("NewOrder", "ranch", Flavor="Ranch Crunch", Quantity="6")
        self.assertEqual((call.attrs["intent"], call.attrs["assistantOutcome"]), ("new_order", "transfer"))
        self.assertEqual(call.attrs["assistantSummary"], "Wants to order 6 x Ranch Crunch.")

    def test_support_and_agent_requests_transfer(self):
        for intent in ("Support", "SpeakToAgent"):
            call = Call({}).says(intent)
            self.assertEqual((call.attrs["intent"], call.attrs["urgency"], call.attrs["assistantOutcome"]), ("support", "normal", "transfer"))

    def test_agent_request_keeps_the_topic(self):
        call = Call({"order": OK_ORDER}, customerId="C1002").says("OrderStatus", OrderNumber=None).says("SpeakToAgent")
        self.assertEqual(call.attrs["intent"], "order_status")

    def test_three_misses_go_to_a_person(self):
        call = Call({})
        actions = [call.says("FallbackIntent", str(i), source="FulfillmentCodeHook").action for i in range(3)]
        self.assertEqual(actions, ["ElicitIntent", "ElicitIntent", "Close"])
        self.assertEqual((call.attrs["intent"], call.attrs["assistantOutcome"]), ("support", "transfer"))

    def test_upset_caller_goes_to_a_person_and_repeats_count_once(self):
        call = Call({"order": OK_ORDER}, customerId="C1002")
        call.says("OrderStatus", "one", "NEGATIVE").says("OrderStatus", "one", "NEGATIVE", OrderNumber="20421")
        self.assertEqual(call.attrs["negativeTurns"], "1")
        call.says("OrderStatus", "two", "NEGATIVE", OrderNumber="20421").says("OrderStatus", "three", "NEGATIVE", OrderNumber="20421")
        self.assertEqual(call.attrs["assistantOutcome"], "transfer")

    def test_upset_caller_still_gets_the_safety_question(self):
        call = Call({}, negativeTurns="5").says("RecallReport", "this is terrible", "NEGATIVE")
        self.assertEqual(call.slot, "Symptoms")

    def test_both_languages_have_the_same_messages(self):
        fields = lambda text: sorted(p[1] for p in __import__("string").Formatter().parse(text) if p[1])
        en, es = messages.MESSAGES["en"], messages.MESSAGES["es"]
        self.assertEqual(en.keys(), es.keys())
        for key in en:
            self.assertEqual(fields(en[key]), fields(es[key]), key)


if __name__ == "__main__":
    unittest.main()
