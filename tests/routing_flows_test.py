#!/usr/bin/env python3
"""Checks the Crunch Co. call flows without an AWS account.

1. Renders the flows with a mocked AWS provider, by themselves and with the
   other pieces of the demo (Lambda functions, assistant) stubbed in.
2. Checks each flow against the rules in the Amazon Connect flow language docs.
3. Walks scripted callers through the flows and checks where they end up.

It cannot prove that Amazon Connect accepts the flows. Only an apply does that.

Run: python3 tests/routing_flows_test.py
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK_FILE = "routing_links.tf"

ANY = {"CONTACT_FLOW", "CUSTOMER_QUEUE", "AGENT_WHISPER", "OUTBOUND_WHISPER"}
CALL = {"CONTACT_FLOW", "CUSTOMER_QUEUE"}
INBOUND = {"CONTACT_FLOW"}
# Action type: (flow types it may be used in, error branches it must have)
RULES = {
    "UpdateContactRecordingAndAnalyticsBehavior": (ANY, {"NoMatchingError", "ChannelMismatch"}),
    "UpdateFlowLoggingBehavior": (ANY, set()),
    "UpdateContactAttributes": (ANY, {"NoMatchingError"}),
    "UpdateContactData": (ANY, {"NoMatchingError"}),
    "UpdateContactEventHooks": (ANY, {"NoMatchingError"}),
    "UpdateContactTextToSpeechVoice": (ANY, {"NoMatchingError"}),
    "InvokeLambdaFunction": (ANY, {"NoMatchingError"}),
    "Compare": (ANY, {"NoMatchingCondition"}),
    "Loop": (ANY, set()),
    "MessageParticipant": (ANY, {"NoMatchingError"}),
    "MessageParticipantIteratively": ({"CUSTOMER_QUEUE"}, {"NoMatchingError"}),
    "GetParticipantInput": (CALL, {"NoMatchingError", "InputTimeLimitExceeded"}),
    "CheckMetricData": (CALL, {"NoMatchingError"}),
    "UpdateContactCallbackNumber": (CALL, {"InvalidCallbackNumber", "CallbackNumberNotDialable"}),
    "CreateCallbackContact": (CALL | {"OUTBOUND_WHISPER"}, {"NoMatchingError"}),
    "UpdateContactRoutingBehavior": (INBOUND, set()),
    "UpdateContactTargetQueue": (INBOUND, {"NoMatchingError"}),
    "TransferContactToQueue": (INBOUND, {"NoMatchingError", "QueueAtCapacity"}),
    "TransferToFlow": (INBOUND, {"NoMatchingError"}),
    "InvokeFlowModule": (INBOUND, {"NoMatchingError"}),
    "DisconnectParticipant": (CALL, set()),
    "EndFlowExecution": (ANY - INBOUND, set()),
}


def render(linked):
    """Returns ({flow name: resource}, {queue ARN: name}) from a mocked apply."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for path in ROOT.glob("*.tf"):
            shutil.copy(path, work)
        shutil.copy(ROOT / ".terraform.lock.hcl", work)
        # Folders the configuration reads, such as modules and Lambda code.
        for path in ROOT.iterdir():
            if path.is_dir() and not path.name.startswith(".") and path.name != "tests":
                shutil.copytree(path, work / path.name)
        (work / "tests").mkdir()
        shutil.copy(ROOT / "tests" / "routing.tftest.hcl", work / "tests")
        shutil.copytree(ROOT / "tests" / "mocks", work / "tests" / "mocks")
        if linked:
            text = (work / LINK_FILE).read_text()
            text = re.sub(r"(\w+)(\s*)= null\b", r'\1\2= "stub:\1"', text)
            (work / LINK_FILE).write_text(text)
        plugins = ROOT / ".terraform" / "providers"
        init = ["terraform", "init", "-backend=false", "-input=false", "-no-color"]
        if plugins.is_dir():
            init.append(f"-plugin-dir={plugins}")
        run(init, work)
        out = run(["terraform", "test", "-json", "-verbose"], work)
    for line in out.splitlines():
        event = json.loads(line)
        if event.get("type") == "test_state":
            resources = event["test_state"]["root_module"]["resources"]
            flows = {
                r["values"]["name"]: r["values"]
                for r in resources
                if r["type"] == "aws_connect_contact_flow" and r["name"].startswith("routing_")
            }
            queues = {r["values"]["arn"]: r["values"]["name"] for r in resources if r["type"] == "aws_connect_queue"}
            return flows, queues
    sys.exit("terraform test did not report its state:\n" + out)


def run(command, cwd):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if result.returncode:
        errors = []
        for line in result.stdout.splitlines():
            try:
                problem = json.loads(line).get("diagnostic")
                if problem:
                    where = problem.get("range", {})
                    errors.append(f"{where.get('filename')}:{where.get('start', {}).get('line')}: {problem['summary']}. {problem.get('detail', '')}")
            except ValueError:
                errors.append(line)
        sys.exit(f"{' '.join(command)} failed:\n" + "\n".join(errors))
    return result.stdout


def lint(name, flow):
    problems = []
    content = json.loads(flow["content"])
    actions = {a["Identifier"]: a for a in content["Actions"]}
    if len(actions) != len(content["Actions"]):
        problems.append("two actions share an identifier")
    if len(actions) > 250:
        problems.append("more than 250 actions")
    if set(content["Metadata"]["ActionMetadata"]) != set(actions):
        problems.append("layout does not match the actions")

    def strings_only(value):
        if isinstance(value, dict):
            return all(strings_only(v) for v in value.values())
        if isinstance(value, list):
            return all(strings_only(v) for v in value)
        return isinstance(value, str)

    seen, todo = set(), [content["StartAction"]]
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.add(key)
        if key not in actions:
            problems.append(f"nothing is called {key}")
            continue
        todo += targets(actions[key])

    for key, action in actions.items():
        kind, moves = action["Type"], action["Transitions"]
        if len(key) > 50 or re.search(r"[%:(\\/)=$,;\[\]{}]", key):
            problems.append(f"{key}: identifier not allowed")
        if key not in seen:
            problems.append(f"{key}: cannot be reached")
        if kind not in RULES:
            problems.append(f"{key}: no rule for {kind}")
            continue
        flow_types, errors = RULES[kind]
        if flow["type"] not in flow_types:
            problems.append(f"{key}: {kind} is not allowed in {flow['type']}")
        if not strings_only(action["Parameters"]):
            problems.append(f"{key}: parameters must be text")
        if kind in ("DisconnectParticipant", "EndFlowExecution"):
            if moves:
                problems.append(f"{key}: must end the flow")
            continue
        found = {e["ErrorType"] for e in moves.get("Errors", [])}
        if kind == "GetParticipantInput":
            stored = action["Parameters"]["StoreInput"] == "True"
            errors = errors | ({"InvalidPhoneNumber"} if stored else {"NoMatchingCondition"})
            if stored and moves["Conditions"]:
                problems.append(f"{key}: stored input cannot have conditions")
        if not errors <= found:
            problems.append(f"{key}: missing error branch {sorted(errors - found)}")
        operands = {c["Condition"]["Operands"][0] for c in moves.get("Conditions", [])}
        if kind == "Loop" and operands != {"ContinueLooping", "DoneLooping"}:
            problems.append(f"{key}: needs both loop conditions")
    return [f"{name}: {p}" for p in problems]


def targets(action):
    moves = action["Transitions"]
    return (
        ([moves["NextAction"]] if "NextAction" in moves else [])
        + [e["NextAction"] for e in moves.get("Errors", [])]
        + [c["NextAction"] for c in moves.get("Conditions", [])]
    )


class Call:
    """One simulated caller. `keys` maps an action ID to the keys pressed there."""

    def __init__(self, flows, queues, keys=None, staffed=1, waiting=0, customer=None, assistant=None, fail=(), full=False):
        self.flows = {f["arn"]: f for f in flows.values()}
        self.names = {f["arn"]: n for n, f in flows.items()}
        self.queue_names = queues
        self.keys = {k: list(v) for k, v in (keys or {}).items()}
        self.staffed, self.waiting, self.full = staffed, waiting, full
        self.customer, self.assistant, self.fail = customer, assistant, set(fail)
        self.attributes, self.external, self.hooks, self.loops = {}, {}, {}, {}
        self.said, self.path, self.voice = [], [], None
        self.queue = self.priority = self.result = None
        self.follow(next(f for n, f in flows.items() if n == "Crunch Main Inbound"))

    def value(self, text):
        def look(match):
            scope, key = match.group(1), match.group(2)
            return str({"Attributes": self.attributes, "External": self.external}[scope].get(key, ""))

        return re.sub(r"\$\.(Attributes|External)\.(\w+)", look, text)

    def follow(self, flow):
        content = json.loads(flow["content"])
        actions = {a["Identifier"]: a for a in content["Actions"]}
        key = content["StartAction"]
        for _ in range(300):
            action = actions[key]
            self.path.append(key)
            outcome = self.act(key, action["Type"], action["Parameters"])
            if outcome == "stop":
                return
            if isinstance(outcome, dict):
                return self.follow(outcome)
            key = self.choose(action, outcome)
        raise AssertionError("the call never ends: " + " > ".join(self.path[-12:]))

    @staticmethod
    def choose(action, outcome):
        moves = action["Transitions"]
        kind, value = outcome if outcome else (None, None)
        if kind == "error":
            for error in moves["Errors"]:
                if error["ErrorType"] == value:
                    return error["NextAction"]
            raise AssertionError(f"{action['Identifier']} has no branch for {value}")
        if kind == "result":
            tests = {
                "Equals": lambda want: value == want,
                "TextStartsWith": lambda want: value.startswith(want),
                "NumberGreaterThan": lambda want: float(value) > float(want),
                "NumberGreaterOrEqualTo": lambda want: float(value) >= float(want),
            }
            for condition in moves["Conditions"]:
                test = condition["Condition"]
                if tests[test["Operator"]](test["Operands"][0]):
                    return condition["NextAction"]
            for error in moves["Errors"]:
                if error["ErrorType"] == "NoMatchingCondition":
                    return error["NextAction"]
        return moves["NextAction"]

    def act(self, key, kind, params):
        if key in self.fail:
            return ("error", "NoMatchingError")
        if kind == "UpdateContactAttributes":
            self.attributes.update({k: self.value(v) for k, v in params["Attributes"].items()})
        elif kind == "UpdateContactTextToSpeechVoice":
            self.voice = params["TextToSpeechVoice"]
        elif kind == "UpdateContactEventHooks":
            self.hooks.update(params["EventHooks"])
        elif kind == "MessageParticipant":
            self.said.append((self.voice, self.value(params["Text"])))
        elif kind == "MessageParticipantIteratively":
            self.said += [(self.voice, m.get("Text") or m.get("SSML") or "[music]") for m in params["Messages"]]
            return ("result", "MessagesInterrupted")
        elif kind == "Compare":
            return ("result", self.value(params["ComparisonValue"]))
        elif kind == "Loop":
            self.loops[key] = self.loops.get(key, 0) + 1
            return ("result", "ContinueLooping" if self.loops[key] <= int(params["LoopCount"]) else "DoneLooping")
        elif kind == "InvokeLambdaFunction":
            if "customer_lookup" in params["LambdaFunctionARN"]:
                self.external = self.customer or {"found": "false", "language": "en", "vipTier": "none"}
            else:
                sent = {k: self.value(v) for k, v in params["LambdaInvocationAttributes"].items()}
                self.external = {"caseId": "CASE-1", "urgency": sent["urgency"], "spokenSummary": "Case opened."}
        elif kind == "InvokeFlowModule":
            self.attributes.update(self.assistant or {})
        elif kind == "GetParticipantInput":
            self.said.append((self.voice, params["Text"]))
            pressed = self.keys.get(key) or [None]
            digits = pressed.pop(0)
            if digits is None:
                return ("error", "InputTimeLimitExceeded")
            if params["StoreInput"] == "True":
                return None if len(digits) == 10 else ("error", "InvalidPhoneNumber")
            return ("result", digits)
        elif kind == "CheckMetricData":
            return ("result", str(self.staffed if "Staffed" in params["MetricType"] else self.waiting))
        elif kind == "UpdateContactRoutingBehavior":
            self.priority = params["QueuePriority"]
        elif kind == "UpdateContactTargetQueue":
            self.queue = self.queue_names[params["QueueId"]]
        elif kind == "TransferToFlow":
            return self.flows[params["ContactFlowId"]]
        elif kind == "TransferContactToQueue":
            if self.full:
                return ("error", "QueueAtCapacity")
            self.result = "queued"
            return "stop"
        elif kind == "CreateCallbackContact":
            self.result = "callback"
        elif kind == "EndFlowExecution":
            return "stop"
        elif kind == "DisconnectParticipant":
            self.result = self.result or "hung up"
            return "stop"
        return None


def scenarios(flows, queues, linked):
    maya = {"found": "true", "customerId": "C1001", "customerName": "Maya Test", "vipTier": "platinum", "language": "en", "greeting": "Hi Maya."}
    luis = dict(maya, customerId="C1002", customerName="Luis Test", vipTier="none", language="es", greeting="Hola Luis.")

    def heard(**attributes):
        return dict({"assistantOutcome": "transfer"}, **attributes)

    # The keypad menu, which works with or without the other pieces.
    yield "keypad: order status", dict(keys={"en_menu": "1"}), ("queued", "Orders", "5", "en")
    yield "keypad: Spanish support", dict(keys={"ask_language": "2", "es_menu": "3"}), ("queued", "Support ES", "5", "es")
    yield "keypad: recall, sick", dict(keys={"en_menu": "4", "en_sick": "1"}), ("queued", "Recall", "1", "en")
    yield "keypad: recall, not sick", dict(keys={"en_menu": "4", "en_sick": "2"}), ("queued", "Recall", "2", "en")
    yield "keypad: recall, no answer about being sick", dict(keys={"en_menu": "4"}), ("queued", "Recall", "1", "en")
    yield "keypad: recall with nobody staffed keeps waiting", dict(keys={"es_menu": "4", "ask_language": "2"}, staffed=0), ("queued", "Recall ES", "1", "es")
    yield "keypad: silence goes to support", dict(), ("queued", "Support", "5", "en")
    yield "keypad: wrong keys go to support", dict(keys={"en_menu": "999"}), ("queued", "Support", "5", "en")
    yield "keypad: recall with nobody staffed, takes the callback", dict(keys={"en_menu": "4", "en_sick": "1", "en_busy": "1"}, staffed=0), ("callback", "Recall", "1", "en")
    yield "busy: waits", dict(keys={"en_menu": "2", "en_busy": "2"}, waiting=3), ("queued", "Orders", "5", "en")
    yield "busy: one below the limit is not busy", dict(keys={"en_menu": "2", "en_busy": "1"}, waiting=2), ("queued", "Orders", "5", "en")
    yield "busy: callback", dict(keys={"en_menu": "2", "en_busy": "1", "en_number": "1"}, waiting=3), ("callback", "Orders", "5", "en")
    yield "busy: callback to another number, second try", dict(
        keys={"en_menu": "3", "en_busy": "1", "en_number": "2", "en_number_enter": ["12", "2125550123"]}, staffed=0
    ), ("callback", "Support", "5", "en")
    yield "busy: never enters a good number", dict(
        keys={"en_menu": "3", "en_busy": "1", "en_number": "2", "en_number_enter": ["1", "1", "1", "1"]}, staffed=0
    ), ("hung up", "Support", "5", "en")
    yield "queue full: callback", dict(keys={"en_menu": "1"}, full=True), ("callback", "Orders", "5", "en")
    if not linked:
        return
    yield "assistant: answered the question", dict(customer=maya, assistant={"assistantOutcome": "resolved", "intent": "order_status"}), ("hung up", None, None, "en")
    yield "assistant: platinum customer", dict(customer=maya, assistant=heard(intent="new_order")), ("queued", "VIP", "2", "en")
    yield "assistant: gold customer in Spanish", dict(customer=dict(luis, vipTier="gold"), assistant=heard(intent="support")), ("queued", "VIP ES", "3", "es")
    yield "assistant: VIP with nobody staffed takes the callback", dict(customer=maya, assistant=heard(intent="support"), staffed=0, keys={"en_busy": "1"}), ("callback", "VIP", "2", "en")
    yield "assistant: sick caller beats VIP", dict(customer=maya, assistant=heard(intent="recall", urgency="high", illness="yes")), ("queued", "Recall", "1", "en")
    yield "assistant: unsure about being sick", dict(assistant=heard(intent="recall", urgency="high", illness="unsure")), ("queued", "Recall", "1", "en")
    yield "assistant: urgent recall, nobody sick", dict(customer=maya, assistant=heard(intent="recall", urgency="high", illness="no")), ("queued", "Recall", "2", "en")
    yield "assistant: recall in Spanish", dict(customer=luis, assistant=heard(intent="recall")), ("queued", "Recall ES", "2", "es")
    yield "assistant: caller switches to Spanish", dict(assistant=heard(intent="new_order", language="es")), ("queued", "Orders ES", "5", "es")
    yield "assistant: breaks", dict(customer=maya, fail=["en_assistant"], keys={"en_menu": "3"}), ("queued", "VIP", "2", "en")
    yield "assistant: gives up", dict(assistant=heard(), keys={"en_menu": "1"}), ("queued", "Orders", "5", "en")
    yield "lookup breaks", dict(fail=["lookup"], assistant=heard(intent="support")), ("queued", "Support", "5", "en")
    yield "opening the case breaks", dict(fail=["en_open_case"], assistant=heard(intent="recall", urgency="high", illness="yes")), ("queued", "Recall", "1", "en")


def main():
    failures = 0
    unlinked_file = " = null" in re.sub(r" +", " ", (ROOT / LINK_FILE).read_text())
    for linked in [False, True] if unlinked_file else [True]:
        flows, queues = render(linked)
        print(f"\n{'With the other pieces stubbed in' if linked else 'Routing by itself'}")
        for name, flow in flows.items():
            problems = lint(name, flow)
            failures += len(problems)
            print(f"  {'FAIL' if problems else 'ok  '} {name}: {len(json.loads(flow['content'])['Actions'])} actions")
            for problem in problems:
                print("       " + problem)
        for title, setup, expected in scenarios(flows, queues, linked):
            call = Call(flows, queues, **setup)
            actual = (call.result, call.queue, call.priority, call.attributes["language"])
            checks = [] if actual == expected else [f"expected {expected}, got {actual}"]
            # The call must end up in the right voice for the language.
            if call.voice != {"en": "Joanna", "es": "Lupe"}[expected[3]]:
                checks.append(f"the voice is {call.voice}")
            if (call.result == "callback") != (call.attributes.get("callbackRequested") == "true"):
                checks.append("callbackRequested does not match the outcome")
            if call.queue and not {"CustomerQueue", "AgentWhisper"} <= set(call.hooks):
                checks.append("queue and whisper flows were not set")
            if linked and call.queue:
                if "DefaultAgentUI" not in call.hooks:
                    checks.append("agent screen was not set")
                opened = call.attributes["caseId"].startswith("CASE-")
                if opened != (call.queue.startswith("Recall") and not setup.get("fail")):
                    checks.append("recall case does not match the queue")
            failures += len(checks)
            print(f"  {'FAIL' if checks else 'ok  '} {title}")
            for check in checks:
                print("       " + check)
                print("       " + " > ".join(call.path))

        # A caller on hold ignores the first callback offer and takes the second.
        for lang, start in {"en": {}, "es": {"ask_language": "2"}}.items():
            for choice in "34":
                offer = f"{lang}_offer"
                call = Call(flows, queues, keys={**start, f"{lang}_menu": choice, offer: [None, "1"]})
                waiting, call.result, call.said = call.result, None, []
                call.follow(flows["Crunch In Queue"])
                text = " ".join(t for _, t in call.said)
                recall = choice == "4"
                good = waiting == "queued" and call.result == "callback" and call.attributes.get("callbackRequested") == "true"
                good = good and call.path.count(offer) == 2
                good = good and ("[music]" in text) != recall and ("9 1 1" in text) == recall
                good = good and not (recall and re.search("chips|papas", text))
                failures += not good
                print(f"  {'ok  ' if good else 'FAIL'} on hold ({lang}, {'recall' if recall else 'support'}): right messages, takes the second offer")

        # A caller who never answers is called back, and a failed callback ends the call.
        for title, fail, result in [("becomes a callback", (), "callback"), ("ends even if that fails", ("en_callback_end",), "hung up")]:
            call = Call(flows, queues, keys={"en_menu": "3"}, fail=fail)
            call.result, call.path = None, []
            call.follow(flows["Crunch In Queue"])
            good = call.result == result and call.path.count("en_hold") == 15
            failures += not good
            print(f"  {'ok  ' if good else 'FAIL'} on hold: the longest wait {title}")

        # Nobody is recorded before hearing that the call may be recorded.
        for name in ["Crunch Main Inbound", "Crunch Callback Whisper"]:
            call = Call(flows, queues)
            call.path, call.said = [], []
            call.follow(flows[name])
            record = next(i for i, key in enumerate(call.path) if key.endswith("record"))
            before = call.path[:record]
            good = any(key.endswith(("_notice", "_hello")) for key in before) and not any(key.endswith(("_assistant", "_menu")) for key in before)
            if name == "Crunch Main Inbound":
                told = " ".join(text for _, text in call.said)
                good = good and "may be recorded" in told and "puede ser grabada" in told
            failures += not good
            print(f"  {'ok  ' if good else 'FAIL'} {name}: recording starts after the notice")

        # What the agent hears first.
        for illness, words in {"yes": "Possible illness", "unsure": "Possible illness", "no": "Recall call", "none": "Recall call"}.items():
            call = Call(flows, queues)
            call.attributes.update(intent="recall", urgency="high", illness=illness)
            call.said = []
            call.follow(flows["Crunch Agent Whisper"])
            good = call.said[0][1].startswith(words)
            failures += not good
            print(f"  {'ok  ' if good else 'FAIL'} agent whisper, illness {illness}")
    print(f"\n{failures} problem(s)" if failures else "\nAll checks passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
