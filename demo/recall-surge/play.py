#!/usr/bin/env python3
"""Plays the recall surge story. Needs only Python 3.9 or later.

  play.py preview FILE   Runs the story through the real code on this computer
                         and saves a page you can play. Touches nothing in AWS.
  play.py script FILE    Writes the presenter's script.
  play.py send           Sends the simulated calls to the live dashboard,
                         through the AWS CLI. Places no calls.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "lambda" / "crunch_insights"))

import insights  # noqa: E402
import widget  # noqa: E402

FAKE_INSTANCE = "arn:aws:connect:us-east-1:000000000000:instance/demo"
FRAME_SECONDS = 5


def load_story():
    story = json.loads((HERE / "story.json").read_text(encoding="utf-8"))
    callbacks = story.get("callback_of", {})
    for row in story["background"]:
        call = dict(zip(story["background_columns"], row))
        call = {key: value for key, value in call.items() if value is not None}
        call["language"] = "es" if call.get("queue", "").endswith(" ES") else "en"
        call["vipTier"] = "none"
        if call["id"] in callbacks:
            call["callback"] = True
        story["calls"].append(call)
    return story


def build_events(story, to_time):
    """Turns calls into events shaped like the ones Amazon Connect sends."""
    timeline = []
    for call in story["calls"]:
        contact_id = str(uuid.uuid4())
        copied = ("customerId", "vipTier", "language", "intent", "illness")
        attributes = {key: call[key] for key in copied if key in call}
        attributes["assistantOutcome"] = {"SelfServed": "resolved", "LeftEarly": "none"}.get(call["outcome"], "transfer")
        if "name" in call:
            attributes["customerName"] = call["name"]
        if call["outcome"] == "CallbackBooked":
            attributes["callbackRequested"] = "true"
        demo = {"attributes": attributes, "queueName": call.get("queue", ""), "agentName": call.get("agent", "")}
        base = {
            "contactId": contact_id,
            "channel": "VOICE",
            "initiationMethod": "CALLBACK" if call.get("callback") else "INBOUND",
            "instanceArn": FAKE_INSTANCE,
            "demo": demo,
        }
        queue_info = {}
        if "queued" in call:
            queue_info = {
                "queueInfo": {
                    "queueArn": f"{FAKE_INSTANCE}/queue/{call['queue'].replace(' ', '-')}",
                    "enqueueTimestamp": to_time(call["queued"]).isoformat(),
                }
            }
        agent_info = {"agentInfo": {"agentArn": f"{FAKE_INSTANCE}/agent/{call['agent']}"}} if "agent" in call else {}

        def contact(at, event_type, **extra):
            timeline.append((at, "Amazon Connect Contact Event", {**base, "eventType": event_type, **extra}))

        contact(call["start"], "INITIATED")
        if "queued" in call:
            contact(call["queued"], "QUEUED", **queue_info)
        if "answered" in call:
            contact(call["answered"], "CONNECTED_TO_AGENT", **queue_info, **agent_info)
        contact(call["end"], "DISCONNECTED", **queue_info, **agent_info)

        for at, action in call.get("alerts", []):
            after_call = at > call["end"]
            detail = {
                "version": "1.0",
                "ruleName": "crunch-" + action.lower().replace("_", "-"),
                "actionName": action,
                "instanceArn": FAKE_INSTANCE,
                "contactArn": f"{FAKE_INSTANCE}/contact/{contact_id}",
                "demo": demo,
            }
            detail["queueArn"] = queue_info["queueInfo"]["queueArn"]
            detail["agentArn"] = agent_info["agentInfo"]["agentArn"]
            kind = "Post Call" if after_call else "Realtime"
            timeline.append((at, f"Contact Lens {kind} Rules Matched", detail))

    timeline.sort(key=lambda item: item[0])
    return [
        (at, {"source": insights.DEMO_SOURCE, "detail-type": kind, "time": to_time(at).isoformat(), "detail": detail})
        for at, kind, detail in timeline
    ]


class MemoryStore:
    """Behaves like insights.TableStore, without AWS."""

    def __init__(self):
        self.rows = {}

    def get(self, contact_id):
        return dict(self.rows.get(contact_id, {}))

    def _merge(self, contact_id, fields):
        old = self.get(contact_id)
        self.rows[contact_id] = {"contactId": contact_id, **old, **fields}
        return old

    def advance(self, contact_id, stage, fields):
        rank = insights.STAGE_RANK[stage]
        if self.get(contact_id).get("stageRank", 0) >= rank:
            return None
        return self._merge(contact_id, {**fields, "stage": stage, "stageRank": rank})

    def add_alert(self, contact_id, action, fields):
        if f"alert_{action}" in self.get(contact_id):
            return None
        return self._merge(contact_id, {**fields, f"alert_{action}": True})

    def all(self):
        return [dict(row) for row in self.rows.values()]


def rehearse(story):
    """Runs the whole story through the real alert code, in memory."""
    start = datetime(2026, 1, 6, 15, 0, tzinfo=timezone.utc)
    events = build_events(story, lambda at: start + timedelta(seconds=at))
    store, alerts, totals, waits = MemoryStore(), [], {}, []

    def emit(line):
        data = json.loads(line)
        for metric in data["_aws"]["CloudWatchMetrics"][0]["Metrics"]:
            name = metric["Name"]
            if name == "WaitSeconds":
                waits.append(data[name])
            else:
                totals[name] = totals.get(name, 0) + data[name]

    app = insights.Insights(store, emit)
    frames, position = [], 0
    for at in range(0, story["ends"] + 1, FRAME_SECONDS):
        while position < len(events) and events[position][0] <= at:
            happened, event = events[position]
            detail = event["detail"]
            contact_id = detail.get("contactId") or insights.last_part(detail["contactArn"])
            before = store.get(contact_id)
            app.handle(event, insights.DemoDirectory(detail["demo"]))
            row = store.get(contact_id)
            if row.get("lastAlert") != before.get("lastAlert") and row["lastAlertLevel"] != "good":
                name = row.get("customerName", "Unknown caller")
                tier = f" ({row['vipTier']} VIP)" if "vipTier" in row else ""
                alerts.append({"at": happened, "subject": f"{row['lastAlert']}: {name}{tier}", "level": row["lastAlertLevel"]})
            position += 1
        clock = int(start.timestamp()) + at
        rows = store.all()
        waiting = [row for row in rows if row["stage"] == "queued"]
        html = widget.render(rows, clock).replace(widget.STYLE, "").replace(
            '<div class="cwdb-no-default-styles"></div>', ""
        )
        frames.append({"at": at, "waiting": len(waiting), "totals": dict(totals), "board": html})
    return {"frames": frames, "alerts": alerts, "totals": totals, "waits": waits, "store": store}


def preview(story, path):
    result = rehearse(story)
    data = {
        "ends": story["ends"],
        "step": FRAME_SECONDS,
        "moments": story["moments"],
        "frames": result["frames"],
        "alerts": result["alerts"],
        "calls": [
            {key: call[key] for key in ("name", "agent", "start", "end", "summary", "lines") if key in call}
            for call in story["calls"]
            if "lines" in call
        ],
    }
    packed = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = (HERE / "preview.template.html").read_text(encoding="utf-8")
    page = page.replace("/*BOARD_STYLE*/", widget.STYLE.replace("<style>", "").replace("</style>", ""))
    Path(path).write_text(page.replace("/*STORY*/null", packed), encoding="utf-8")
    print(f"Saved {path}")


def clock(at):
    return f"{at // 60}:{at % 60:02d}"


def goals(story, totals):
    """The demo's service goals, with what the story's calls did."""

    def share(part, whole):
        return f"{len(part)} of {len(whole)} ({100 * len(part) / len(whole):.0f}%)"

    calls = [call for call in story["calls"] if not call.get("callback")]
    recall = [call for call in calls if call["intent"] == "recall"]
    others = [call for call in calls if call["intent"] != "recall"]
    line = [call for call in recall if "queued" in call]
    sick = [call["answered"] - call["queued"] for call in line if "illness" in call]
    quick = [call for call in line if "answered" in call and call["answered"] - call["queued"] <= 120]

    def resolved(group):
        return share([call for call in group if call["outcome"] == "SelfServed"], group)

    return [
        ("A sick caller reaches a person within 30 seconds", f"{max(sick)} seconds"),
        ("80% of calls in the recall line are answered within 2 minutes", share(quick, line)),
        ("Under 10% of them hang up waiting", share([call for call in line if call["outcome"] == "Abandoned"], line)),
        ("The assistant resolves 60% of calls that aren't about the recall", resolved(others)),
        ("The assistant resolves 30% of recall calls", resolved(recall)),
        ("3 of 4 upset callers calm down", f"{totals['Recovered']} of {totals['UpsetCallers']}"),
    ]


def script(story, path):
    result = rehearse(story)
    totals, waits = result["totals"], result["waits"]
    out = [
        "# Presenter's script: the Blazin' Chili Lime recall",
        "",
        "<!-- Written by demo/recall-surge/play.py from story.json. Edit story.json, then run: python3 demo/recall-surge/play.py script docs/crunch-demo-script.md -->",
        "",
        f"A snack recall floods the phone line. In {round(story['ends'] / 60)} minutes the audience sees the surge build, an "
        "allergic reaction reach a supervisor in seconds, and the line come back under control. Every caller is made up.",
        "",
        "**The message:** on the worst day of the year, the sickest caller gets help first, and the assistant takes the routine calls.",
        "",
        "1. Before the surge, call in on a real phone as Aiko. The assistant answers an order question with no agent.",
        "2. Start the simulated surge. Recall calls pile up and the alarm turns red.",
        "3. Diego's daughter is sick. He has no VIP status, and he is answered ahead of Maya, a platinum customer.",
        "4. Sam wants to cancel, stays upset, and counts under \"Call back today\".",
        "5. Close on the goals and results below. The next step, which isn't built, is to call affected customers before they call you.",
        "",
        "## Two ways to run it",
        "",
        "| | Simulated calls | Real calls |",
        "| --- | --- | --- |",
        "| What it shows | The full surge, with every alert, on the live dashboard | One or two callers, from greeting to agent |",
        "| What you need | An AWS sign-in on this computer | A phone, and someone signed in as an agent |",
        "| What it proves | Alerts, dashboard, metrics, and the recall surge alarm | The voice assistant, routing, recording, and Contact Lens |",
        "",
        "Use both: make the real call first, then start the simulated surge.",
        "",
        "Simulated calls are events, not phone calls. They do not reach the assistant, the queues in Amazon Connect, or an agent, and there is nothing to record. The dashboard marks them *simulated*.",
        "",
        "## Before you start",
        "",
        "1. Sign in to the AWS console as a limited user, never as root, because the audience sees your screen. The user needs the AWS policy `CloudWatchReadOnlyAccess`, and permission for `lambda:InvokeFunction` on `crunch-live-widget`.",
        "2. Open the dashboard. `terraform output supervisor_dashboard_url` prints its address. Set auto refresh to 10 seconds.",
        "3. The first time, CloudWatch asks for permission to run the function that draws \"Callers right now\". Allow it.",
        "4. If you plan to make real calls, sign in to Amazon Connect as an agent in a second window, and make one warm-up call. The first call after a quiet spell may start with a few seconds of silence.",
        "5. Delete the cases your rehearsals opened: in the DynamoDB console, open the table `crunch-cases` and choose **Explore table items**. Otherwise they stay open for 30 days and show on the agent's screen.",
        "6. Start the story:",
        "",
        "   ```bash",
        "   python3 demo/recall-surge/play.py send",
        "   ```",
        "",
        f"   It runs in real time and takes {round(story['ends'] / 60)} minutes. `--speed 3` finishes in about {round(story['ends'] / 180)}, with waits shortened to match. Press Ctrl+C to stop.",
        "",
        "To rehearse with nothing deployed, save the same story as a page and open it:",
        "",
        "```bash",
        "python3 demo/recall-surge/play.py preview preview.html",
        "```",
        "",
        "## What happens, minute by minute",
        "",
        "| Time | What happens | What to say or point at |",
        "| --- | --- | --- |",
    ]
    rows = [(m["at"], f"**{m['who']}:** {m['text']}", "") for m in story["moments"]]
    pointers = {
        "critical": "The caller jumps to the top of the board, marked in red.",
        "warning": "The caller moves up the board with an alert.",
    }
    for alert in result["alerts"]:
        rows.append((alert["at"], f"Alert: {alert['subject']}", pointers[alert["level"]]))
    for call in story["calls"]:
        if "summary" in call:
            rows.append((call["start"], f"{call['name']} calls.", call["summary"]))
    for at, text, note in sorted(rows, key=lambda row: row[0]):
        out.append(f"| {clock(at)} | {text} | {note} |")

    minutes = sum(call["end"] - call["start"] for call in story["calls"]) / 60
    out += [
        "",
        f"By the end: {len(story['calls'])} calls, {totals['Handled']} handled by agents, {totals['SelfServed']} by the assistant alone, "
        f"{totals['LeftEarly']} caller who left before reaching a queue, "
        f"{totals['Abandoned']} who hung up waiting, {totals['CallbackBooked']} callback booked, "
        f"{totals['UpsetCallers']} upset callers of whom {totals['Recovered']} calmed down. "
        f"The longest wait before an agent answered was {clock(max(waits))}.",
        "",
        "## Goals against results",
        "",
        "The results come from the scripted story above. They show how to read the goals, not how a real contact center would do.",
        "",
        "| Goal | In the story |",
        "| --- | --- |",
        *(f"| {goal} | {result} |" for goal, result in goals(story, totals)),
        "",
        "## The calls, word for word",
        "",
        "The assistant's lines are what it really says, checked by a test. To act a call out on a real phone, read the caller's lines and have someone signed in as the agent read theirs. "
        "The assistant leads the first part, so wait for each question before you answer. The exact order dates depend on the day.",
        "",
        "To be greeted as one of these customers, add your own phone number to `terraform.tfvars` with the customer's ID, such as `C1006` for Aiko or `C1002` for Diego, and run `terraform apply`:",
        "",
        "```hcl",
        'crunch_demo_callers = { "+1XXXXXXXXXX" = "C1006" }',
        "```",
        "",
        "Without that, the assistant treats you as a new caller, offers Spanish by keypad, and doesn't know your orders.",
        "",
        "\"Someone may be sick\" fires as soon as the caller joins the line. The other alerts come from Contact Lens, which checks what callers say. Their words match its rules. "
        "Upset and calmer alerts depend on how Contact Lens scores the last minute, so sound like you mean it and allow up to a minute.",
    ]
    for call in story["calls"]:
        if "lines" not in call:
            continue
        details = ["Spanish" if call["language"] == "es" else "English"]
        details.append(call["customerId"])
        if call["vipTier"] != "none":
            details.append(f"{call['vipTier']} VIP")
        details.append(call["intent"].replace("_", " "))
        out += ["", f"### {call['name']} ({', '.join(details)})", "", call["summary"], ""]
        entries = [(at, f"**{who}:** {text}") for at, who, text in call["lines"]]
        entries += [(at, f"*Alert: {insights.ALERTS[action]['title']}.*") for at, action in call.get("alerts", [])]
        if "illness" in call:
            entries.append((call["queued"], f"*Alert: {insights.ALERTS[insights.TOLD_ASSISTANT]['title']}.*"))
        out += [f"- {clock(at)} {text}" for at, text in sorted(entries, key=lambda entry: entry[0])]
    out += [
        "",
        "## What a full run costs in real calls",
        "",
        f"Acting out all {len(story['calls'])} calls by phone would be about {round(minutes)} call minutes. At AWS's list price of $0.038 a minute that is about "
        f"${minutes * 0.038:.2f}, plus phone charges. Sending them as simulated calls costs less than a cent.",
        "",
    ]
    Path(path).write_text("\n".join(out), encoding="utf-8")
    print(f"Saved {path}")


def send(story, options):
    start = datetime.now(timezone.utc) + timedelta(seconds=3)
    events = build_events(story, lambda at: start + timedelta(seconds=at / options.speed))
    aws = ["aws", "events", "put-events", "--region", options.region, "--output", "json"]
    print(f"Sending {len(story['calls'])} simulated calls to {options.bus} over {story['ends'] / 60 / options.speed:.0f} minutes. Ctrl+C stops.")
    moments = list(story["moments"])
    while events:
        due = events[0][0]
        while moments and moments[0]["at"] <= due:
            moment = moments.pop(0)
            print(f"{clock(moment['at'])}  {moment['who']}: {moment['text']}")
        time.sleep(max(0, (start + timedelta(seconds=due / options.speed) - datetime.now(timezone.utc)).total_seconds()))
        batch = []
        while events and events[0][0] == due and len(batch) < 10:
            event = events.pop(0)[1]
            batch.append(
                {
                    "Time": event["time"],
                    "Source": event["source"],
                    "DetailType": event["detail-type"],
                    "Detail": json.dumps(event["detail"], ensure_ascii=False),
                    "EventBusName": options.bus,
                }
            )
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as file:
            json.dump(batch, file)
            file.flush()
            done = subprocess.run([*aws, "--entries", f"file://{file.name}"], capture_output=True, text=True)
        if done.returncode:
            sys.exit(f"AWS refused the events, so the story stopped at {clock(due)}.\n{done.stderr.strip()}")
        failed = json.loads(done.stdout)["FailedEntryCount"]
        if failed:
            sys.exit(f"EventBridge rejected {failed} events at {clock(due)}.\n{done.stdout}")
    for moment in moments:
        print(f"{clock(moment['at'])}  {moment['who']}: {moment['text']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "script"):
        commands.add_parser(name).add_argument("file")
    sender = commands.add_parser("send")
    sender.add_argument("--speed", type=float, default=1, help="3 plays the story three times faster")
    sender.add_argument("--bus", default="crunch-demo")
    sender.add_argument("--region", default="us-east-1")
    options = parser.parse_args()
    if options.command == "send" and options.speed <= 0:
        parser.error("--speed must be more than 0")

    story = load_story()
    if options.command == "preview":
        preview(story, options.file)
    elif options.command == "script":
        script(story, options.file)
    else:
        try:
            send(story, options)
        except KeyboardInterrupt:
            print("\nStopped. Calls still open leave the dashboard within 2 hours.")


if __name__ == "__main__":
    main()
