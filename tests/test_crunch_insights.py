"""Run: python3 -m unittest tests/test_crunch_insights.py

The DynamoDB test also needs boto3 and moto, and is skipped without them.
"""

import json
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lambda" / "crunch_insights"), str(ROOT / "demo" / "recall-surge")]

import insights  # noqa: E402
import play  # noqa: E402
import widget  # noqa: E402

try:
    import boto3
    from moto import mock_aws
except ImportError:
    mock_aws = None

INSTANCE = "arn:aws:connect:us-east-1:123456789012:instance/abc"
START = datetime(2026, 1, 6, 15, 0, tzinfo=timezone.utc)


def event(kind, at, **detail):
    return {
        "source": "aws.connect",
        "time": (START + timedelta(seconds=at)).isoformat().replace("+00:00", "Z"),
        "detail": {"contactId": "c1", "channel": "VOICE", "initiationMethod": "INBOUND", "eventType": kind, **detail},
    }


def rule(action, at):
    return {
        "source": "aws.connect",
        "time": (START + timedelta(seconds=at)).isoformat().replace("+00:00", "Z"),
        "detail": {
            "actionName": action,
            "contactArn": f"{INSTANCE}/contact/c1",
            "queueArn": f"{INSTANCE}/queue/q1",
            "agentArn": f"{INSTANCE}/agent/a1",
        },
    }


class FakeConnect:
    def __init__(self, attributes=None, broken=False):
        self.found = attributes or {}
        self.broken = broken
        self.updates = []

    def _check(self):
        if self.broken:
            raise RuntimeError("no access")

    def describe_queue(self, InstanceId, QueueId):
        self._check()
        return {"Queue": {"Name": "Recall ES"}}

    def describe_user(self, InstanceId, UserId):
        self._check()
        return {"User": {"Username": "sampleAgent"}}

    def get_contact_attributes(self, InstanceId, InitialContactId):
        self._check()
        return {"Attributes": self.found.get(InitialContactId, {})}

    def update_contact_attributes(self, InstanceId, InitialContactId, Attributes):
        self._check()
        self.updates.append((InitialContactId, Attributes))


class Harness(unittest.TestCase):
    def setUp(self):
        self.metrics, self.store = [], play.MemoryStore()
        self.app = insights.Insights(self.store, lambda line: self.metrics.append(json.loads(line)))
        self.connect = FakeConnect({"c1": {"customerName": "Diego Marín", "vipTier": "none", "language": "es", "intent": "recall"}})

    def run_events(self, *events):
        directory = insights.ConnectDirectory(self.connect, "abc")
        for item in events:
            self.app.handle(item, directory)

    def metric_names(self):
        return [m["_aws"]["CloudWatchMetrics"][0]["Metrics"][0]["Name"] for m in self.metrics]

    queue = {"queueInfo": {"queueArn": f"{INSTANCE}/queue/q1", "enqueueTimestamp": "2026-01-06T15:00:10.000Z"}}
    agent = {"agentInfo": {"agentArn": f"{INSTANCE}/agent/a1"}}


class ContactEvents(Harness):
    def test_answered_call(self):
        self.run_events(
            event("INITIATED", 0),
            event("QUEUED", 10, **self.queue),
            event("CONNECTED_TO_AGENT", 40, **self.queue, **self.agent),
            event("DISCONNECTED", 90, **self.queue, **self.agent),
        )
        row = self.store.get("c1")
        self.assertEqual((row["queue"], row["queueName"], row["waitSeconds"]), ("Recall", "Recall ES", 30))
        self.assertEqual((row["customerName"], row["agent"]), ("Diego Marín", "sampleAgent"))
        self.assertEqual(self.metric_names(), ["Queued", "Answered", "Handled"])
        self.assertTrue(all(m["Queue"] == "Recall" for m in self.metrics))

    def test_repeated_and_late_events_count_once(self):
        answered = event("CONNECTED_TO_AGENT", 40, **self.queue, **self.agent)
        self.run_events(answered, answered, event("QUEUED", 10, **self.queue))
        self.assertEqual(self.store.get("c1")["stage"], "answered")
        self.assertEqual(self.metric_names(), ["Answered"])

    def test_how_unanswered_calls_are_counted(self):
        for attributes, events, expected in [
            ({}, [event("QUEUED", 10, **self.queue), event("DISCONNECTED", 60, **self.queue)], "Abandoned"),
            ({"callbackRequested": "true"}, [event("QUEUED", 10, **self.queue), event("DISCONNECTED", 60, **self.queue)], "CallbackBooked"),
            ({"assistantOutcome": "resolved"}, [event("INITIATED", 0), event("DISCONNECTED", 60)], "SelfServed"),
            ({"assistantOutcome": "none"}, [event("INITIATED", 0), event("DISCONNECTED", 60)], "LeftEarly"),
        ]:
            with self.subTest(expected):
                self.setUp()
                self.connect.found = {"c1": attributes}
                self.run_events(*events)
                self.assertEqual(self.metric_names()[-1], expected)

    def test_ignores_chats_and_outbound_calls(self):
        self.run_events(event("INITIATED", 0, channel="CHAT"), event("INITIATED", 0, initiationMethod="OUTBOUND"))
        self.assertEqual(self.store.all(), [])

    def test_transferred_call_uses_first_contact(self):
        self.connect.found = {"first": {"customerName": "Maya Okafor"}}
        self.run_events(event("QUEUED", 10, initialContactId="first", **self.queue), rule("UPSET_CALLER", 20))
        self.assertEqual(self.store.get("c1")["customerName"], "Maya Okafor")
        self.assertEqual(self.connect.updates, [("first", {"sentiment": "negative"})])

    def test_failed_lookups_still_track_the_call(self):
        self.connect.broken = True
        self.run_events(event("QUEUED", 10, **self.queue), rule("SAFETY_REPORT", 20))
        self.assertEqual(self.store.get("c1")["stage"], "queued")
        self.assertEqual(self.store.get("c1")["lastAlert"], "Possible illness reported")


class Alerts(Harness):
    def test_safety_report(self):
        self.run_events(event("CONNECTED_TO_AGENT", 40, **self.queue, **self.agent), rule("SAFETY_REPORT", 50), rule("SAFETY_REPORT", 55))
        row = self.store.get("c1")
        self.assertEqual((row["lastAlert"], row["lastAlertLevel"]), ("Possible illness reported", "critical"))
        self.assertEqual(row["customerName"], "Diego Marín")
        self.assertEqual(self.metric_names().count("SafetyReports"), 1)
        self.assertEqual(self.connect.updates, [("c1", {"sentiment": "negative"})])

    def test_illness_told_to_the_assistant_alerts_and_counts_once(self):
        self.connect.found["c1"]["illness"] = "unsure"
        answered = event("CONNECTED_TO_AGENT", 40, **self.queue, **self.agent)
        self.run_events(event("QUEUED", 10, **self.queue), answered)
        self.assertEqual(self.store.get("c1")["lastAlert"], "Someone may be sick")
        self.run_events(rule("SAFETY_REPORT", 50))
        self.assertEqual(self.store.get("c1")["lastAlert"], "Possible illness reported")
        self.assertEqual(self.metric_names().count("SafetyReports"), 1)

    def test_no_illness_alert_when_no_one_is_sick(self):
        self.connect.found["c1"].update(illness="no", urgency="high")
        self.run_events(event("QUEUED", 10, **self.queue))
        self.assertNotIn("safety", self.store.get("c1"))

    def test_calmer_only_counts_after_upset(self):
        self.run_events(rule("CALLER_CALMER", 10))
        self.assertEqual(self.metrics, [])
        self.run_events(rule("UPSET_CALLER", 20), rule("CALLER_CALMER", 90))
        self.assertEqual(self.metric_names(), ["UpsetCallers", "Recovered"])
        self.assertEqual(self.connect.updates[-1], ("c1", {"sentiment": "positive"}))


class Board(unittest.TestCase):
    now = 10_000

    def row(self, **fields):
        return {"stage": "queued", "queue": "Recall", "queueName": "Recall", "queuedAt": 9_900, "updatedAt": 9_900, **fields}

    def test_names_are_escaped(self):
        html = widget.render([self.row(customerName="<script>x</script>")], self.now)
        self.assertNotIn("<script>", html)

    def test_order_and_expiry(self):
        html = widget.render(
            [
                self.row(customerName="Waiting"),
                self.row(customerName="Sick", stage="answered", answeredAt=9_950, safety=True, mood="upset"),
                self.row(customerName="Finished", stage="ended", updatedAt=9_000),
                self.row(customerName="Stuck", updatedAt=1),
            ],
            self.now,
        )
        self.assertLess(html.index("Sick"), html.index("Waiting"))
        self.assertNotIn("Finished", html)
        self.assertNotIn("Stuck", html)

    def test_describe(self):
        self.assertIn("callers", widget.handler({"describe": True}, None))


class Story(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.story = play.load_story()

    def test_expected_outcomes_match_what_the_code_counts(self):
        totals = play.rehearse(self.story)["totals"]
        for outcome in ("Handled", "SelfServed", "LeftEarly", "Abandoned", "CallbackBooked"):
            self.assertEqual(totals[outcome], sum(c["outcome"] == outcome for c in self.story["calls"]), outcome)

    def test_the_sick_caller_is_answered_before_a_vip_who_waited_longer(self):
        diego, maya = (next(c for c in self.story["calls"] if c["id"] == name) for name in ("diego", "maya"))
        self.assertLess(maya["queued"], diego["queued"])
        self.assertLess(diego["answered"], maya["answered"])

    def test_agents_take_one_call_at_a_time(self):
        busy = {}
        for call in self.story["calls"]:
            if "agent" in call:
                busy.setdefault(call["agent"], []).append((call["answered"], call["end"]))
        for agent, calls in busy.items():
            calls.sort()
            for (_, end), (start, _) in zip(calls, calls[1:]):
                self.assertLessEqual(end, start, agent)

    def test_times_are_in_order(self):
        for call in self.story["calls"]:
            times = [call[key] for key in ("start", "queued", "answered", "end") if key in call]
            self.assertEqual(times, sorted(times), call["id"])
            for at, *_ in call.get("lines", []):
                self.assertTrue(call["start"] <= at <= call["end"], call["id"])

    def test_spoken_lines_trigger_the_contact_lens_rules(self):
        rules = (ROOT / "insights_rules.tf").read_text(encoding="utf-8")
        for action, group in (("SAFETY_REPORT", "safety"), ("WANTS_MANAGER", "manager")):
            phrases = re.findall(r'"([^"]+)"', re.search(rf"\n    {group} = \[(.*?)\]", rules, re.S).group(1))
            for call in self.story["calls"]:
                if "lines" not in call:
                    continue
                staff = {"Assistant", call.get("agent")}
                said = " ".join(text for _, who, text in call["lines"] if who not in staff).lower()
                expected = action in [a for _, a in call.get("alerts", [])]
                self.assertEqual(any(p in said for p in phrases), expected, (call["id"], action))

    def test_every_rule_action_is_understood(self):
        rules = (ROOT / "insights_rules.tf").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r'action\s+= "(\w+)"', rules)), set(insights.ALERTS) - {insights.TOLD_ASSISTANT})

    def test_presenter_script_is_current(self):
        target = ROOT / "docs" / "crunch-demo-script.md"
        before = target.read_text(encoding="utf-8")
        copy = Path(os.environ.get("TMPDIR", "/tmp")) / "crunch-demo-script.md"
        play.script(self.story, copy)
        self.assertEqual(before, copy.read_text(encoding="utf-8"))
        copy.unlink()


@unittest.skipUnless(mock_aws, "needs boto3 and moto")
class RealTable(unittest.TestCase):
    def test_whole_story_matches_the_in_memory_table(self):
        story = play.load_story()
        events = play.build_events(story, lambda at: START + timedelta(seconds=at))
        with mock_aws():
            table = boto3.resource("dynamodb", region_name="us-east-1").create_table(
                TableName="t",
                BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "contactId", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "contactId", "AttributeType": "S"}],
            )
            stores = [play.MemoryStore(), insights.TableStore(table)]
            for store in stores:
                app = insights.Insights(store, lambda line: None)
                for _, item in events + events[-3:]:
                    app.handle(item, insights.DemoDirectory(item["detail"]["demo"]))
            memory, real = ({r["contactId"]: r for r in store.all()} for store in stores)
            self.assertEqual(memory, real)
            now = int(START.timestamp()) + story["ends"]
            self.assertEqual(widget.render(list(memory.values()), now), widget.render(list(real.values()), now))


if __name__ == "__main__":
    unittest.main()
