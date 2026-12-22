"""Walks callers through the whole Crunch Co. demo, with every piece connected.

The flows are the ones Terraform renders, against a mocked AWS. The customer
data functions and the assistant's function are the real code, with the demo
data. Only speech recognition is scripted: each step says which intent and slots
Lex would report.

It cannot prove that Amazon Connect accepts the flows, that Lex understands
people, or that AWS permissions work. Run terraform init once, then:

uv run --python 3.14 --with pytest --with 'moto[dynamodb]' --with boto3 pytest tests/test_journeys.py
"""

import json
import re
import sys
from pathlib import Path

import pytest
import routing_flows_test as routing
from test_crunch_customer import functions, load  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "assistant" / "tests"))
sys.path[:0] = [str(ROOT / "lambda" / "crunch_insights"), str(ROOT / "demo" / "recall-surge")]
import insights  # noqa: E402
import play  # noqa: E402
import test_handler as assistant  # noqa: E402
import widget  # noqa: E402

CONTACT_ID = "aaaaaaaa-0000-0000-0000-000000000001"
VOICES = {"en": "Joanna", "es": "Lupe"}


@pytest.fixture(scope="session")
def rendered():
    out = routing.run(["terraform", "test", "-json", "-verbose", "-filter=tests/routing.tftest.hcl"], ROOT)
    for line in out.splitlines():
        event = json.loads(line)
        if event.get("type") == "test_state":
            return event["test_state"]["root_module"]["resources"]
    raise AssertionError("terraform test did not report its state")


def pick(rendered, kind, name=None):
    return [r["values"] for r in rendered if r["type"] == kind and name in (None, r["name"])]


class Journey(routing.Call):
    """One phone call. `talk` is what Lex hears, one (intent, text, slots) per turn."""

    def __init__(self, rendered, functions, phone="+19995550100", talk=(), lex_fails=False, **options):
        self.functions, self.phone, self.talk, self.lex_fails = functions, phone, list(talk), lex_fails
        self.module = json.loads(pick(rendered, "aws_connect_contact_flow_module", "assistant")[0]["content"])
        self.screen = json.loads(pick(rendered, "aws_connect_contact_flow", "crunch_agent_screen")[0]["content"])
        self.lex, self.locale, self.bot = {}, None, None
        flows = {f["name"]: f for f in pick(rendered, "aws_connect_contact_flow") if f["name"] != "Crunch Agent Screen"}
        queues = {q["arn"]: q["name"] for q in pick(rendered, "aws_connect_queue")}
        super().__init__(flows, queues, **options)

    def value(self, text):
        scopes = {"Attributes": self.attributes, "External": self.external, "Lex.SessionAttributes": self.lex}
        text = re.sub(
            r"\$\.(Attributes|External|Lex\.SessionAttributes)\.(\w+)",
            lambda m: str(scopes[m.group(1)].get(m.group(2), "")),
            text,
        )
        return text.replace("$.ContactId", CONTACT_ID).replace("$.CustomerEndpoint.Address", self.phone)

    def invoke(self, arn, parameters):
        event = {
            "Details": {
                "Parameters": {k: self.value(v) for k, v in parameters.items()},
                "ContactData": {
                    "ContactId": CONTACT_ID,
                    "InitialContactId": CONTACT_ID,
                    "CustomerEndpoint": {"Address": self.phone, "Type": "TELEPHONE_NUMBER"},
                    "Attributes": dict(self.attributes),
                },
            }
        }
        name = "lookup" if "customer_lookup" in arn else "case"
        result = self.functions[name](event, None)
        assert all(isinstance(v, str) for v in result.values())
        return result

    def act(self, key, kind, params):
        if key in self.fail:
            return ("error", "NoMatchingError")
        if kind == "InvokeLambdaFunction":
            self.external = self.invoke(params["LambdaFunctionARN"], params.get("LambdaInvocationAttributes", {}))
            return None
        if kind == "UpdateContactData":
            self.locale = params.get("LanguageCode", self.locale)
            return None
        if kind == "InvokeFlowModule":
            self.run_module()
            return None
        if kind == "ConnectParticipantWithLexBot":
            return self.converse(params)
        return super().act(key, kind, params)

    def run_module(self):
        actions = {a["Identifier"]: a for a in self.module["Actions"]}
        key = self.module["StartAction"]
        while actions[key]["Type"] != "EndFlowModuleExecution":
            action = actions[key]
            self.path.append("module:" + key)
            key = self.choose({"Transitions": {"Conditions": [], "Errors": [], **action["Transitions"]}, "Identifier": key}, self.act(key, action["Type"], action["Parameters"]))

    def converse(self, params):
        if self.lex_fails:
            return ("error", "NoMatchingError")
        if not self.talk:
            return ("error", "InputTimeLimitExceeded")
        self.said.append((self.voice, params["Text"]))
        attributes = {k: self.value(v) for k, v in params["LexSessionAttributes"].items()}
        backend = {name: lambda p, run=self.functions[name]: run(p, None) for name in ("lookup", "order", "case")}
        self.bot = assistant.Call(backend, self.locale.replace("-", "_"), **attributes)
        for intent, text, slots in self.talk:
            self.bot.says(intent, text, **slots)
            self.said.append((self.voice, self.bot.said))
        assert self.bot.action == "Close", "the script ends before the assistant is done"
        self.lex = self.bot.attrs
        return ("result", self.bot.intent)

    def agent_screen(self):
        """What the agent sees, as {label: text}. Connect cannot draw empty values."""
        action = next(a for a in self.screen["Actions"] if a["Identifier"] == "show-customer")
        shown = self.invoke("customer_lookup", {})
        seen = {}

        def walk(node):
            if isinstance(node, dict):
                if "Label" in node and "Value" in node:
                    seen[node["Label"]] = shown.get(node["Value"].removeprefix("$.External."), "")
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(action["Parameters"]["ViewData"])
        assert all(seen.values()), seen
        return seen


@pytest.fixture
def call(rendered, functions, monkeypatch):  # noqa: F811
    monkeypatch.setattr(assistant, "BATCHES", load("batches"))
    return lambda **options: Journey(rendered, functions, **options)


@pytest.fixture
def cases(functions):  # noqa: F811
    import common

    return lambda: common.table("cases").scan()["Items"]


def turn(intent, text="...", **slots):
    return intent, text, slots


def check(journey, result, queue=None, priority=None, language="en"):
    assert (journey.result, journey.queue, journey.priority) == (result, queue, priority), " > ".join(journey.path)
    assert journey.attributes["language"] == language
    assert journey.voice == VOICES[language]
    if journey.bot:
        assert journey.bot.locale[:2] == language
    if result == "queued":
        assert {"CustomerQueue", "AgentWhisper", "DefaultAgentUI"} <= set(journey.hooks)


def heard(journey):
    return " ".join(text for _, text in journey.said)


MAYA, DIEGO, PRIYA, LUCIA = "+15125550101", "+13055550102", "+12065550103", "+12105550104"
TOM, AIKO, SAM, NORA = "+13125550105", "+14155550106", "+15045550107", "+16125550108"


def test_every_reference_resolves(rendered):
    """Flows, queues, functions and the bot that flows point at must exist."""
    known = {r["values"]["arn"] for r in rendered if r["values"].get("arn")}
    known |= {m["contact_flow_module_id"] for m in pick(rendered, "aws_connect_contact_flow_module")}
    known |= {pick(rendered, "aws_cloudformation_stack", "assistant_bot")[0]["outputs"]["AliasArn"]}
    for flow in pick(rendered, "aws_connect_contact_flow") + pick(rendered, "aws_connect_contact_flow_module"):
        for action in json.loads(flow["content"])["Actions"]:
            params = action["Parameters"]
            targets = [params.get(k) for k in ("ContactFlowId", "FlowModuleId", "QueueId", "LambdaFunctionARN")]
            targets += list(params.get("EventHooks", {}).values()) + [params.get("LexV2Bot", {}).get("AliasArn")]
            assert {t for t in targets if t} <= known, (flow["name"], action["Identifier"])


def test_attributes_are_set_by_someone(rendered):
    """Every contact attribute that a flow reads is written by a flow."""
    text, written = "", {"customerId"}
    for flow in pick(rendered, "aws_connect_contact_flow") + pick(rendered, "aws_connect_contact_flow_module"):
        text += flow["content"]
        for action in json.loads(flow["content"])["Actions"]:
            if action["Type"] == "UpdateContactAttributes":
                written |= set(action["Parameters"]["Attributes"])
    assert set(re.findall(r"\$\.Attributes\.(\w+)", text)) <= written


# English


def test_aiko_gets_an_answer_without_an_agent(call, cases):
    c = call(phone=AIKO, talk=[turn("OrderStatus", "where is my order"), turn("Goodbye", "no thanks")])
    check(c, "hung up")
    assert heard(c).count("Thank") == 1 and c.said[-1][1] == "Goodbye."
    assert "Hi Aiko" in heard(c) and "2 0 4 0 9 is on its way" in heard(c)
    assert not cases()


def test_maya_learns_her_order_is_recalled(call, cases):
    c = call(phone=MAYA, talk=[turn("OrderStatus", "where is my order"), turn("RecallReport", "no", Symptoms="no"), turn("RecallReport", "yes please", Symptoms="no", WantsPerson="yes")])
    check(c, "queued", "Recall", "2")
    [case] = cases()
    assert c.attributes["caseId"] == case["caseId"] and case["batchId"] == "LOT-4417" and case["customerId"] == "C1001"
    screen = c.agent_screen()
    assert screen["VIP"] == "Platinum" and screen["Urgency"] == "High" and case["caseId"] in screen["Open case"]


def test_the_agent_reuses_the_assistants_case(call, cases):
    c = call(phone=MAYA, talk=[turn("RecallReport", "my kid is sick", Symptoms="yes")])
    again = c.invoke("create_case", {"contactId": "$.Attributes.callContactId"})
    assert again["created"] == "false" and again["caseId"] == c.attributes["caseId"] and len(cases()) == 1


def test_sick_caller_is_first_even_with_nobody_staffed(call, cases):
    c = call(phone=TOM, staffed=0, talk=[turn("RecallReport", "I got sick", Symptoms="yes")])
    check(c, "queued", "Recall", "1")
    assert "9 1 1" in heard(c) and cases()[0]["illness"]


def test_wrong_date_batch_ends_with_the_assistant(call, cases):
    talk = [turn("RecallReport", "is lot 4423 recalled", BatchCode="4423"), turn("RecallReport", "no", Symptoms="no", BatchCode="4423"), turn("Goodbye")]
    c = call(phone=SAM, talk=talk)
    check(c, "hung up")
    assert len(cases()) == 1 and cases()[0]["urgency"] == "normal"


def test_priya_the_gold_customer_asks_for_a_person(call):
    c = call(phone=PRIYA, talk=[turn("OrderStatus", "where is my order"), turn("SpeakToAgent", "a person")])
    check(c, "queued", "VIP", "3")
    assert "delayed" in heard(c)


def test_nora_orders_snacks(call):
    c = call(phone=NORA, talk=[turn("NewOrder", "ten ranch", Flavor="Ranch Crunch", Quantity="10")])
    check(c, "queued", "Orders", "5")
    assert "10 x Ranch Crunch" in c.attributes["assistantSummary"]


def test_stranger_asks_about_an_order(call):
    talk = [turn("OrderStatus", "20421", OrderNumber="20421"), turn("OrderStatus", "33130", OrderNumber="20421", PostalCode="33130"), turn("Support", "help")]
    c = call(talk=talk)
    check(c, "queued", "Support", "5")
    assert c.attributes["orderId"] == "CR-20421" and c.agent_screen()["Customer"] == "Not recognized"


@pytest.mark.xfail(strict=True, reason="customer data: a repeat case keeps its old summary, which says no one is sick")
def test_caller_who_remembers_an_illness_later_is_urgent_and_the_case_says_so(call, cases):
    talk = [
        turn("RecallReport", "lot 4417", BatchCode="4417"),
        turn("RecallReport", "no", Symptoms="no", BatchCode="4417"),
        turn("FallbackIntent", "wait, my son just started vomiting"),
    ]
    c = call(phone=NORA, talk=talk)
    check(c, "queued", "Recall", "1")
    [case] = cases()
    assert c.attributes["illness"] == "yes" and case["illness"]
    assert "No one is sick" not in case["summary"] and "No one is sick" not in c.agent_screen()["Open case"]


# Spanish


def test_lucia_is_warned_and_answered_in_spanish_without_a_menu(call, cases):
    talk = [
        turn("OrderStatus", "dónde está mi pedido"),
        turn("RecallReport", "no", Symptoms="no"),
        turn("RecallReport", "no gracias", Symptoms="no", WantsPerson="no"),
        turn("Goodbye", "eso es todo"),
    ]
    c = call(phone=LUCIA, talk=talk)
    check(c, "hung up", language="es")
    assert heard(c).count("cacahuates no declarados") >= 2 and cases()[0]["batchId"] == "LOT-4418"
    assert c.attributes["illness"] == "no"
    assert "Hola, Lucía" in heard(c) and "en reparto hoy" in heard(c) and "oprima 2" not in heard(c)


def test_diego_reports_an_allergic_reaction(call, cases):
    c = call(phone=DIEGO, talk=[turn("RecallReport", "alguien tiene una reacción alérgica", Symptoms="yes")])
    check(c, "queued", "Recall ES", "1", "es")
    assert cases()[0]["language"] == "es" and c.agent_screen()["Language"] == "Spanish"


def test_lucia_reaches_the_spanish_vip_queue(call):
    c = call(phone=LUCIA, talk=[turn("Support", "necesito ayuda")])
    check(c, "queued", "VIP ES", "2", "es")


def test_stranger_chooses_spanish(call):
    c = call(keys={"ask_language": "2"}, talk=[turn("NewOrder", "quiero diez", Flavor="Sea Salt Crunch", Quantity="10")])
    check(c, "queued", "Orders ES", "5", "es")
    assert "sal de mar" in heard(c)


@pytest.mark.parametrize("phone, menu, queue, language", [(TOM, "en_menu", "Support", "en"), (DIEGO, "es_menu", "Support ES", "es")])
def test_keypad_takes_over_when_lex_fails(call, phone, menu, queue, language):
    c = call(phone=phone, lex_fails=True, keys={menu: "3"})
    check(c, "queued", queue, "5", language)


def test_keypad_recall_opens_one_case(call, cases):
    c = call(phone=DIEGO, lex_fails=True, keys={"es_menu": "4", "es_sick": "1"})
    check(c, "queued", "Recall ES", "1", "es")
    assert len(cases()) == 1 and "Abrí un caso" in heard(c)


# What the supervisor sees


def watch(journey):
    """Sends the call's events to the supervisor view. Returns (row, alert shown, metrics)."""
    metrics, store = [], play.MemoryStore()
    view = insights.Insights(store, lambda line: metrics.append(json.loads(line)))
    directory = insights.DemoDirectory({"attributes": journey.attributes, "queueName": journey.queue or ""})
    queue = {"queueInfo": {"queueArn": "x/queue/q1", "enqueueTimestamp": "2026-01-06T15:01:00Z"}}
    steps = [("INITIATED", {}), ("QUEUED", queue)] if journey.result == "queued" else [("INITIATED", {}), ("DISCONNECTED", {})]
    for minute, (kind, extra) in enumerate(steps):
        detail = {"eventType": kind, "contactId": CONTACT_ID, "channel": "VOICE", "initiationMethod": "INBOUND", **extra}
        view.handle({"source": "aws.connect", "time": f"2026-01-06T15:0{minute}:00Z", "detail": detail}, directory)
    row = store.get(CONTACT_ID)
    return row, row.get("lastAlert"), {name for line in metrics for name in line if name not in ("_aws", "Queue")}


def test_queue_names_match_the_dashboard(rendered):
    groups = {insights.split_queue(q["name"]) for q in pick(rendered, "aws_connect_queue")}
    assert groups == {(name, language) for name in widget.QUEUES for language in ("en", "es")}


def test_dashboard_shows_the_waiting_caller(call):
    row, _, metrics = watch(call(phone=LUCIA, talk=[turn("Support", "necesito ayuda")]))
    assert (row["customerName"], row["vipTier"], row["queue"], row["language"]) == ("Lucía Benítez", "platinum", "VIP", "es")
    assert metrics == {"Queued"}


def test_dashboard_counts_calls_the_assistant_finished(call):
    c = call(phone=AIKO, talk=[turn("OrderStatus", "where is my order"), turn("Goodbye", "no thanks")])
    assert watch(c)[2] == {"SelfServed", "Ended"}


def test_dashboard_counts_booked_callbacks(call):
    c = call(phone=TOM, staffed=0, keys={"en_busy": "1"}, talk=[turn("Support", "help")])
    assert c.result == "callback" and watch(c)[2] == {"CallbackBooked", "Ended"}


def test_illness_told_to_the_assistant_alerts_the_supervisor(call):
    c = call(phone=DIEGO, talk=[turn("RecallReport", "mi hija tuvo una reacción alérgica", Symptoms="yes")])
    row, alert, metrics = watch(c)
    assert row.get("safety") and alert == "Someone may be sick" and "SafetyReports" in metrics


def test_recalled_batch_with_no_one_sick_is_urgent_but_raises_no_illness_alert(call):
    talk = [turn("OrderStatus"), turn("RecallReport", "no", Symptoms="no"), turn("RecallReport", "yes", Symptoms="no", WantsPerson="yes")]
    c = call(phone=MAYA, talk=talk)
    row, alert, metrics = watch(c)
    assert row["urgency"] == "high" and not row.get("safety") and not alert and "SafetyReports" not in metrics


def test_failed_callback_is_not_counted_as_handled_by_the_assistant(call):
    keys = {"en_busy": "1", "en_number": "2", "en_number_enter": ["1"] * 3}
    c = call(phone=TOM, staffed=0, keys=keys, talk=[turn("Support", "help")])
    assert c.result == "hung up" and "SelfServed" not in watch(c)[2]


# What the caller says to the assistant in each scripted call of the demo story.
STORY = {
    "aiko": [turn("OrderStatus"), turn("Goodbye")],
    "lucia": [turn("OrderStatus"), turn("Goodbye")],
    "maya": [turn("OrderStatus"), turn("RecallReport", Symptoms="no")],
    "diego": [turn("RecallReport"), turn("RecallReport", Symptoms="yes")],
    "priya": [turn("OrderStatus"), turn("SpeakToAgent")],
    "sam": [turn("RecallReport"), turn("RecallReport", Symptoms="no"), turn("RecallReport", Symptoms="no", BatchCode="4423"), turn("SpeakToAgent")],
    "nora": [turn("RecallReport"), turn("RecallReport", Symptoms="no"), turn("RecallReport", Symptoms="no", BatchCode="4501"), turn("Goodbye")],
}


@pytest.mark.parametrize("scripted", [c for c in play.load_story()["calls"] if "lines" in c], ids=lambda c: c["id"])
def test_demo_story_matches_the_real_assistant(call, functions, scripted):  # noqa: F811
    phone = next(c["phone"] for c in load("customers") if c["customerId"] == scripted["customerId"])
    c = call(phone=phone, talk=STORY[scripted["id"]])
    assert (c.queue or "") == scripted.get("queue", "")
    for key in ("intent", "urgency", "vipTier", "language"):
        assert c.attributes[key] == scripted[key], key
    if "assistantSummary" in scripted:
        assert c.attributes["assistantSummary"] == scripted["assistantSummary"]
    assert (c.attributes["assistantOutcome"] == "resolved") == (scripted["outcome"] == "SelfServed")

    # Lex itself asks the follow-up questions, so those come from the bot's files.
    prompts = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "assistant" / "locales").glob("*.yaml"))
    real = re.sub(r"(?<=\d) (?=\d)", "", heard(c)) + prompts
    for _, who, line in scripted["lines"]:
        if who == "Assistant":  # [Brackets] stand for words that change from call to call.
            pattern = ".+?".join(re.escape(part) for part in re.split(r"\[.*?\]", line))
            assert re.search(pattern, real), line


# When something breaks


def test_known_batch_stays_urgent_if_the_assistant_cannot_open_the_case(call, cases, functions):  # noqa: F811
    real = functions["case"]

    def flaky(event, context):
        if "Details" not in event:  # The assistant calls it without a contact.
            raise RuntimeError("simulated outage")
        return real(event, context)

    functions["case"] = flaky
    talk = [turn("RecallReport", "lot 4417", BatchCode="4417"), turn("RecallReport", "no", Symptoms="no", BatchCode="4417")]
    c = call(phone=NORA, talk=talk)
    [case] = cases()
    assert case["batchId"] == "LOT-4417" and case["urgency"] == "high"
    check(c, "queued", "Recall", "2")


def test_lookup_failure_still_routes(call):
    c = call(phone=MAYA, fail=["lookup"], talk=[turn("Support", "help")])
    assert c.result == "queued"
