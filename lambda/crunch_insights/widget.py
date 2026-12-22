"""Draws the "Callers right now" panel on the CloudWatch dashboard."""

import os
import time
from html import escape

RECENTLY_ENDED_SECONDS = 180
# A call that never sent its end event should not stay on the board forever.
STALE_SECONDS = 2 * 60 * 60
QUEUES = ("Recall", "VIP", "Support", "Orders")

DOCS = """## Crunch Co. callers right now
Shows who is on the phone, how long they have waited, and who needs help.
It takes no parameters.
"""

STYLE = """<style>
.cc{font:13px/1.45 "Amazon Ember",Helvetica,Arial,sans-serif;color:var(--ink);--ink:#16191f;--dim:#545b64;--line:#d5dbdb;--soft:#f4f5f5;--bad:#b3261e;--warn:#8a5300;--good:#1d6b36;--bar:#5b6b7f}
.cc.dark{--ink:#e9ebed;--dim:#a5adb8;--line:#414d5c;--soft:#1f2a37;--bad:#ff9a8f;--warn:#f2b65a;--good:#7fd196;--bar:#8fa3bb}
.cc .q{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 12px}
.cc .q div{flex:1 1 130px;background:var(--soft);border-radius:6px;padding:8px 10px}
.cc .q b{display:block;font-size:22px;line-height:1.2}
.cc .q span,.cc td span{color:var(--dim)}
.cc table{width:100%;border-collapse:collapse;background:none}
.cc th{text-align:left;color:var(--dim);font-weight:600;border-bottom:1px solid var(--line);padding:4px 8px;background:none}
.cc td{border-bottom:1px solid var(--line);padding:6px 8px;vertical-align:top;background:none;color:var(--ink)}
.cc .critical,.cc .bad{color:var(--bad);font-weight:700}
.cc .warning{color:var(--warn);font-weight:700}
.cc .good{color:var(--good);font-weight:700}
.cc .tag{border:1px solid var(--line);border-radius:3px;padding:0 4px;font-size:11px;color:var(--dim);white-space:nowrap}
.cc .none{padding:18px 8px;color:var(--dim)}
</style>"""

SYMBOL = {"critical": "&#9888;", "warning": "&#9650;", "good": "&#10003;"}


def duration(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def visible(row, now):
    if row.get("stage") == "ended":
        return now - int(row["updatedAt"]) <= RECENTLY_ENDED_SECONDS
    return "stage" in row and now - int(row["updatedAt"]) <= STALE_SECONDS


def priority(row):
    """Sick callers first, then upset, urgent, and VIP ones, then the longest wait."""
    ended = row["stage"] == "ended"
    return (
        ended,
        not row.get("safety"),
        row.get("mood") != "upset",
        row.get("urgency") != "high",
        row.get("vipTier", "none") == "none",
        row["stage"] != "queued",
        int(row.get("queuedAt", row["updatedAt"])),
    )


def status(row, now):
    stage = row["stage"]
    if stage == "queued":
        return f"Waiting {duration(now - int(row['queuedAt']))}"
    if stage == "answered":
        return f"With {escape(str(row.get('agent', 'an agent')))}, {duration(now - int(row['answeredAt']))}"
    if stage == "ended":
        return "Call ended"
    return "With the assistant"


def queue_tiles(rows, now):
    tiles = []
    for queue in QUEUES:
        waiting = [r for r in rows if r["stage"] == "queued" and r.get("queue") == queue]
        longest = max((now - int(r["queuedAt"]) for r in waiting), default=0)
        spanish = sum(r.get("language") == "es" for r in waiting)
        note = f"longest {duration(longest)}" if waiting else "no one waiting"
        if spanish:
            note += f", {spanish} in Spanish"
        tiles.append(f"<div>{queue}<b>{len(waiting)}</b><span>{note}</span></div>")
    return f'<div class="q">{"".join(tiles)}</div>'


def table_row(row, now):
    tags = []
    if row.get("urgency") == "high":
        tags.append("urgent")
    if row.get("vipTier", "none") != "none":
        tags.append(f"{escape(str(row['vipTier']))} VIP")
    if row.get("language") == "es":
        tags.append("Spanish")
    if row.get("simulated"):
        tags.append("simulated")
    tags = "".join(f' <span class="tag">{tag}</span>' for tag in tags)
    level = row.get("lastAlertLevel")
    alert = (
        f'<span class="{level}">{SYMBOL.get(level, "")} {escape(str(row["lastAlert"]))}</span>' if level in SYMBOL else ""
    )
    return (
        f"<tr><td>{escape(str(row.get('customerName', 'Unknown caller')))}{tags}</td>"
        f"<td>{escape(str(row.get('intent', '')).replace('_', ' '))}</td>"
        f"<td>{escape(str(row.get('queueName', 'Assistant')))}</td>"
        f"<td>{status(row, now)}</td><td>{alert}</td></tr>"
    )


def render(rows, now, theme="light", limit=14):
    rows = sorted((r for r in rows if visible(r, now)), key=priority)
    if rows:
        body = "".join(table_row(r, now) for r in rows[:limit])
        if len(rows) > limit:
            body += f'<tr><td colspan="5"><span>and {len(rows) - limit} more calls</span></td></tr>'
        table = (
            "<table><tr><th>Caller</th><th>Reason</th><th>Queue</th><th>Status</th><th>Alert</th></tr>" + body + "</table>"
        )
    else:
        table = '<div class="none">No calls right now.</div>'
    dark = " dark" if theme == "dark" else ""
    return f'{STYLE}<div class="cwdb-no-default-styles"></div><div class="cc{dark}">{queue_tiles(rows, now)}{table}</div>'


def handler(event, context):
    if event.get("describe"):
        return DOCS
    import boto3

    from insights import TableStore

    table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    theme = event.get("widgetContext", {}).get("theme", "light")
    return render(TableStore(table).all(), int(time.time()), theme)
