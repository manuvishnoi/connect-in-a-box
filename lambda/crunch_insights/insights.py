"""Follows live calls and raises alerts for the Crunch Co. supervisor view.

EventBridge sends this function three kinds of events:

- Amazon Connect contact events: a call started, queued, answered, or ended.
- Contact Lens rule matches: a caller is upset, reports an illness, and so on.
- Demo events from demo/recall-surge/play.py, on a separate event bus. They
  carry the caller's details themselves, because no real call exists.

Each event updates one row per call in DynamoDB, which the dashboard widget
reads, and prints metrics that CloudWatch turns into charts and alarms.
"""

import json
import os
import unicodedata
from datetime import datetime, timezone

DEMO_SOURCE = "crunch.demo"
METRIC_NAMESPACE = "CrunchCo/Insights"
KEEP_SECONDS = 24 * 60 * 60

# A call only moves forward, so a late or repeated event can't move it back.
STAGE_RANK = {"started": 1, "queued": 2, "answered": 3, "ended": 4}

EVENT_STAGE = {
    "INITIATED": "started",
    "QUEUED": "queued",
    "CONNECTED_TO_AGENT": "answered",
    "DISCONNECTED": "ended",
}

# Contact Lens only hears the conversation with an agent. This alert covers what
# the caller told the assistant or the keypad menu before that.
TOLD_ASSISTANT = "TOLD_ASSISTANT"

# Contact Lens rule action name -> what it means. "level" decides whether the
# supervisor is alerted, "mood" is what the dashboard shows from then on.
ALERTS = {
    TOLD_ASSISTANT: {
        "level": "critical",
        "metric": "SafetyReports",
        "title": "Someone may be sick",
        "advice": "Make sure this call is answered next, and join it.",
    },
    "SAFETY_REPORT": {
        "level": "critical",
        "mood": "upset",
        "metric": "SafetyReports",
        "title": "Possible illness reported",
        "advice": "Join the call now and make sure a high-urgency case is open.",
    },
    "UPSET_CALLER": {
        "level": "warning",
        "mood": "upset",
        "metric": "UpsetCallers",
        "title": "Upset caller",
        "advice": "Listen in and message the agent if they need help.",
    },
    "WANTS_MANAGER": {
        "level": "warning",
        "mood": "upset",
        "metric": "ManagerRequests",
        "title": "Caller asked for a manager or wants to leave",
        "advice": "Offer to take over the call.",
    },
    "CALLER_CALMER": {
        "level": "good",
        "mood": "recovered",
        "metric": "Recovered",
        "title": "Caller has calmed down",
        "only_if_upset": True,
    },
    "TURNED_AROUND": {
        "level": "good",
        "mood": "recovered",
        "metric": "TurnedAround",
        "title": "Call started badly and ended well",
    },
    "STILL_UPSET": {
        "level": "warning",
        "mood": "upset",
        "metric": "FollowUpsNeeded",
        "title": "Call ended with the caller still upset",
        "advice": "Call them back today.",
    },
}

ATTRIBUTES = ("customerId", "customerName", "vipTier", "language", "intent", "urgency", "assistantSummary")


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def epoch(value):
    return int(parse_time(value).timestamp())


def may_be_sick(attributes):
    """Whether an urgent recall call could involve someone who is ill.

    A caller with a dangerous batch is urgent too, but the assistant then notes
    that no one is sick. Anything else, including no note at all, counts as
    possibly sick, so a change in wording causes extra alerts, not missed ones.
    """
    return (
        attributes.get("intent") == "recall"
        and attributes.get("urgency") == "high"
        and "No one is sick" not in attributes.get("assistantSummary", "")
    )


def last_part(arn):
    return arn.rsplit("/", 1)[-1] if arn else ""


def split_queue(name):
    """Returns the queue group and language, so "Recall ES" counts as Recall."""
    if name.endswith(" ES"):
        return name[:-3], "es"
    return name, "en"


class TableStore:
    """One DynamoDB item per call."""

    def __init__(self, table):
        self.table = table

    def _update(self, contact_id, fields, extra_set=(), condition=None, names=None, values=None):
        names, values = dict(names or {}), dict(values or {})
        sets = list(extra_set)
        for i, (key, value) in enumerate(fields.items()):
            names[f"#f{i}"], values[f":f{i}"] = key, value
            sets.append(f"#f{i} = :f{i}")
        request = {
            "Key": {"contactId": contact_id},
            "UpdateExpression": "SET " + ", ".join(sets),
            "ExpressionAttributeNames": names,
            "ExpressionAttributeValues": values,
            "ReturnValues": "ALL_OLD",
        }
        if condition:
            request["ConditionExpression"] = condition
        try:
            return self.table.update_item(**request).get("Attributes", {})
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return None

    def get(self, contact_id):
        return self.table.get_item(Key={"contactId": contact_id}).get("Item", {})

    def advance(self, contact_id, stage, fields):
        """Moves a call forward. Returns the old row, or None if it was already there."""
        return self._update(
            contact_id,
            {**fields, "stage": stage, "stageRank": STAGE_RANK[stage]},
            condition="attribute_not_exists(stageRank) OR stageRank < :rank",
            values={":rank": STAGE_RANK[stage]},
        )

    def add_alert(self, contact_id, action, fields):
        """Records an alert once per call. Returns the old row, or None if it is a repeat."""
        return self._update(
            contact_id,
            {**fields, f"alert_{action}": True},
            condition="attribute_not_exists(#seen)",
            names={"#seen": f"alert_{action}"},
        )

    def all(self):
        page = self.table.scan()
        items = page["Items"]
        while "LastEvaluatedKey" in page:
            page = self.table.scan(ExclusiveStartKey=page["LastEvaluatedKey"])
            items += page["Items"]
        return items


class ConnectDirectory:
    """Looks up what Amazon Connect leaves out of its events."""

    def __init__(self, client, instance_id):
        self.client, self.instance_id = client, instance_id
        self.names = {}

    def _name(self, key, fetch):
        if key not in self.names:
            self.names[key] = fetch()
        return self.names[key]

    def queue_name(self, queue_id):
        return self._name(
            queue_id,
            lambda: self.client.describe_queue(InstanceId=self.instance_id, QueueId=queue_id)["Queue"]["Name"],
        )

    def agent_name(self, agent_id):
        return self._name(
            agent_id,
            lambda: self.client.describe_user(InstanceId=self.instance_id, UserId=agent_id)["User"]["Username"],
        )

    def attributes(self, contact_id, initial_contact_id=None):
        """Attributes live on the first contact of a transferred call."""
        for candidate in dict.fromkeys([contact_id, initial_contact_id]):
            if candidate:
                found = self.client.get_contact_attributes(
                    InstanceId=self.instance_id, InitialContactId=candidate
                )["Attributes"]
                if found:
                    return found
        return {}

    def set_sentiment(self, contact_id, initial_contact_id, sentiment):
        self.client.update_contact_attributes(
            InstanceId=self.instance_id,
            InitialContactId=initial_contact_id or contact_id,
            Attributes={"sentiment": sentiment},
        )


class DemoDirectory:
    """Answers the same questions from a demo event."""

    def __init__(self, demo):
        self.demo = demo

    def queue_name(self, queue_id):
        return self.demo.get("queueName", "")

    def agent_name(self, agent_id):
        return self.demo.get("agentName", "")

    def attributes(self, contact_id, initial_contact_id=None):
        return self.demo.get("attributes", {})

    def set_sentiment(self, contact_id, initial_contact_id, sentiment):
        pass


def optional(label, fetch, default):
    """A failed lookup should cost a detail on the dashboard, not the whole event."""
    try:
        return fetch()
    except Exception as error:  # noqa: BLE001
        print(json.dumps({"level": "WARN", "lookup": label, "error": str(error)}))
        return default


def metric_line(when, queue, metrics):
    """CloudWatch turns a log line in this shape into metrics, with no API call."""
    return json.dumps(
        {
            "_aws": {
                "Timestamp": when * 1000,
                "CloudWatchMetrics": [
                    {
                        "Namespace": METRIC_NAMESPACE,
                        "Dimensions": [["Queue"]],
                        "Metrics": [
                            {"Name": name, "Unit": "Seconds" if name.endswith("Seconds") else "Count"}
                            for name in metrics
                        ],
                    }
                ],
            },
            "Queue": queue,
            **metrics,
        }
    )


class Insights:
    def __init__(self, store, publish, emit=print, contact_url=None):
        self.store = store
        self.publish = publish
        self.emit = emit
        self.contact_url = contact_url or (lambda contact_id: "")

    def handle(self, event, directory):
        detail = event["detail"]
        simulated = event["source"] == DEMO_SOURCE
        if "eventType" in detail:
            return self.contact_event(event, detail, directory, simulated)
        if "actionName" in detail:
            return self.rule_match(event, detail, directory, simulated)
        return None

    def caller_fields(self, attributes):
        return {key: attributes[key] for key in ATTRIBUTES if attributes.get(key, "none") != "none"}

    def contact_event(self, event, detail, directory, simulated):
        stage = EVENT_STAGE.get(detail["eventType"])
        if (
            not stage
            or detail.get("channel", "").upper() != "VOICE"
            or detail.get("initiationMethod") == "OUTBOUND"
        ):
            return None

        contact_id, initial_id = detail["contactId"], detail.get("initialContactId")
        when = epoch(event["time"])
        fields = {"updatedAt": when, "expiresAt": when + KEEP_SECONDS, "simulated": simulated, f"{stage}At": when}

        if initial_id:
            fields["initialContactId"] = initial_id

        queue_info, agent_info = detail.get("queueInfo") or {}, detail.get("agentInfo") or {}
        attributes = {}
        if stage != "started":
            attributes = optional("attributes", lambda: directory.attributes(contact_id, initial_id), {})
            fields.update(self.caller_fields(attributes))
        if queue_info.get("queueArn"):
            name = optional("queue", lambda: directory.queue_name(last_part(queue_info["queueArn"])), "")
            if name:
                fields["queueName"] = name
                fields["queue"], queue_language = split_queue(name)
                fields.setdefault("language", queue_language)
        if agent_info.get("agentArn"):
            agent = optional("agent", lambda: directory.agent_name(last_part(agent_info["agentArn"])), "")
            if agent:
                fields["agent"] = agent

        wait = None
        if stage == "answered" and queue_info.get("enqueueTimestamp"):
            wait = max(0, when - epoch(queue_info["enqueueTimestamp"]))
            fields["waitSeconds"] = wait

        old = self.store.advance(contact_id, stage, fields)
        if old is None:
            return None

        queue = fields.get("queue") or old.get("queue") or "Assistant"
        metrics = {}
        if stage == "queued":
            metrics["Queued"] = 1
        elif stage == "answered":
            metrics["Answered"] = 1
            if wait is not None:
                metrics["WaitSeconds"] = wait
        elif stage == "ended":
            metrics[self.outcome(old, detail, attributes)] = 1
        if metrics:
            self.emit(metric_line(when, queue, metrics))
        # Checked again when an agent answers, in case the first look failed.
        if stage in ("queued", "answered") and may_be_sick(attributes):
            self.told_assistant(contact_id, when, {**old, **fields})
        return stage

    def told_assistant(self, contact_id, when, row):
        alert = ALERTS[TOLD_ASSISTANT]
        marks = {"safety": True, "lastAlert": alert["title"], "lastAlertLevel": alert["level"], "lastAlertAt": when}
        if self.store.add_alert(contact_id, TOLD_ASSISTANT, marks) is not None:
            self.emit(metric_line(when, row.get("queue", "Assistant"), {alert["metric"]: 1}))
            self.publish(*self.message(contact_id, alert, row))

    @staticmethod
    def outcome(old, detail, attributes):
        if detail.get("agentInfo") or old.get("stage") == "answered":
            return "Handled"
        if attributes.get("callbackRequested") == "true":
            return "CallbackBooked"
        if detail.get("queueInfo") or old.get("stage") == "queued":
            return "Abandoned"
        # The assistant says so when the caller needs nothing more. Everyone
        # else hung up partway, or called while the line was closed.
        return "SelfServed" if attributes.get("assistantOutcome") == "resolved" else "LeftEarly"

    def rule_match(self, event, detail, directory, simulated):
        action = detail["actionName"]
        alert = ALERTS.get(action)
        if not alert:
            return None

        contact_id = last_part(detail["contactArn"])
        when = epoch(event["time"])
        known = self.store.get(contact_id)
        if alert.get("only_if_upset") and known.get("mood") != "upset":
            return None

        initial_id = known.get("initialContactId")
        attributes = optional("attributes", lambda: directory.attributes(contact_id, initial_id), {})
        fields = {
            "updatedAt": when,
            "expiresAt": when + KEEP_SECONDS,
            "simulated": simulated,
            "mood": alert["mood"],
            "lastAlert": alert["title"],
            "lastAlertLevel": alert["level"],
            "lastAlertAt": when,
            **self.caller_fields(attributes),
        }
        if detail.get("queueArn"):
            name = optional("queue", lambda: directory.queue_name(last_part(detail["queueArn"])), "")
            if name:
                fields["queueName"], fields["queue"] = name, split_queue(name)[0]
        if detail.get("agentArn"):
            agent = optional("agent", lambda: directory.agent_name(last_part(detail["agentArn"])), "")
            if agent:
                fields["agent"] = agent
        if action == "SAFETY_REPORT":
            fields["safety"] = True
            fields["urgency"] = "high"

        old = self.store.add_alert(contact_id, action, fields)
        if old is None:
            return None

        row = {**old, **fields}
        # A caller who told the assistant first is already counted.
        if not (action == "SAFETY_REPORT" and old.get("safety")):
            self.emit(metric_line(when, row.get("queue", "Assistant"), {alert["metric"]: 1}))
        if alert["mood"] != old.get("mood"):
            sentiment = "negative" if alert["mood"] == "upset" else "positive"
            optional("sentiment", lambda: directory.set_sentiment(contact_id, initial_id, sentiment), None)
        if alert["level"] != "good":
            self.publish(*self.message(contact_id, alert, row))
        return action

    def message(self, contact_id, alert, row):
        tier = row.get("vipTier", "none")
        who = row.get("customerName", "Unknown caller") + (f" ({tier} VIP)" if tier in ("gold", "platinum") else "")
        subject = ("[DEMO] " if row.get("simulated") else "") + f"{alert['title']}: {who}"
        lines = [
            alert["title"] + ".",
            "",
            f"Caller: {who}",
            f"Language: {'Spanish' if row.get('language') == 'es' else 'English'}",
            f"Queue: {row.get('queueName', 'not queued')}",
            f"Agent: {row.get('agent', 'not answered yet')}",
            f"Reason for calling: {row.get('intent', 'unknown').replace('_', ' ')}",
        ]
        if row.get("assistantSummary"):
            lines.append(f"Noted by the assistant: {row['assistantSummary']}")
        lines += ["", f"What to do: {alert['advice']}"]
        if row.get("simulated"):
            lines.append("This is a simulated call.")
        elif self.contact_url(contact_id):
            lines.append(f"Open the call: {self.contact_url(contact_id)}")
        # Amazon SNS allows 100 ASCII characters in a subject, so "Marín"
        # becomes "Marin" there. The message keeps the accent.
        subject = unicodedata.normalize("NFKD", subject).encode("ascii", "ignore").decode()[:100]
        return subject, "\n".join(lines), alert["level"]


_app = None


def _build():
    import boto3

    topic = os.environ["ALERT_TOPIC_ARN"]
    sns = boto3.client("sns")

    def publish(subject, message, level):
        sns.publish(
            TopicArn=topic,
            Subject=subject,
            Message=message,
            MessageAttributes={"level": {"DataType": "String", "StringValue": level}},
        )

    url = os.environ["CONNECT_URL"]
    insights = Insights(
        TableStore(boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])),
        publish,
        contact_url=lambda contact_id: f"{url}/contact-trace-records/details/{contact_id}",
    )
    return insights, ConnectDirectory(boto3.client("connect"), os.environ["INSTANCE_ID"])


def handler(event, context):
    global _app
    if _app is None:
        _app = _build()
    insights, connect = _app
    demo = event["source"] == DEMO_SOURCE
    insights.handle(event, DemoDirectory(event["detail"].get("demo", {})) if demo else connect)
