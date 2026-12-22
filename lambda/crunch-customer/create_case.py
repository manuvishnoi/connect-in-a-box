"""crunch-create-case: opens a case. See docs/crunch-customer-data.md."""

import hashlib
import time
import uuid
from datetime import datetime, timezone

from botocore.exceptions import ClientError

import common

INTENTS = ("order_status", "new_order", "support", "recall")
KEEP_DAYS = 30
MAX_ATTEMPTS = 5

# How serious a report is. A repeat call changes a case only if it ranks higher.
NORMAL, URGENT, MAYBE_SICK, SICK = range(4)


def handler(event, context):
    request = common.Request(event)
    customer = common.find_customer(request)
    language = request.language or (customer["language"] if customer else "en")

    intent = request.get("intent").lower()
    if intent not in INTENTS:
        intent = "support"
    reported = request.get("illness").lower()
    illness = reported in ("true", "yes")
    batch = common.BATCHES.get(common.normalize_batch_id(request.get("batchId")))
    if illness:
        seriousness = SICK
    elif reported == "unsure":
        seriousness = MAYBE_SICK
    elif request.get("urgency").lower() == "high" or (
        intent == "recall" and batch is not None and batch["severity"] == "high"
    ):
        seriousness = URGENT
    else:
        seriousness = NORMAL

    case = {
        "status": "open",
        "intent": intent,
        "urgency": "high" if seriousness > NORMAL else "normal",
        "seriousness": seriousness,
        "illness": illness,
        "summary": request.get("summary")[:500] or f"Caller asked about: {intent.replace('_', ' ')}",
        "orderId": common.normalize_order_id(request.get("orderId")),
        "batchId": batch["batchId"] if batch else "",
        "language": language,
        "contactId": request.contact_id,
        # Only the end of the number, because a demo caller may use a real phone.
        "phoneLast4": request.phone[-4:],
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "expiresAt": int(time.time()) + KEEP_DAYS * 86400,
    }
    if customer:
        case["customerId"] = customer["customerId"]
        case["customerName"] = common.full_name(customer)

    created, stored = save(case)
    return {
        "created": common.as_flag(created),
        "caseId": stored["caseId"],
        "customerId": stored.get("customerId", ""),
        "intent": stored["intent"],
        "urgency": stored["urgency"],
        "language": language,
        "spokenSummary": spoken_summary(stored, language),
    }


def save(case):
    """Stores the case once per contact and intent, because Connect retries calls.

    Returns (created, stored case).
    """
    cases = common.cases_table()
    contact = case["contactId"] or str(uuid.uuid4())
    case["dedupeKey"] = f"{contact}#{case['intent']}"
    seed = int(hashlib.sha256(case["dedupeKey"].encode()).hexdigest(), 16)

    for attempt in range(MAX_ATTEMPTS):
        case_id = f"CASE-{(seed + attempt) % 900000 + 100000}"
        try:
            cases.put_item(
                Item={**case, "caseId": case_id},
                ConditionExpression="attribute_not_exists(caseId)",
            )
            return True, {**case, "caseId": case_id}
        except ClientError as error:
            if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise

        existing = cases.get_item(Key={"caseId": case_id}, ConsistentRead=True).get("Item")
        if existing and existing["dedupeKey"] == case["dedupeKey"]:
            return False, escalate(cases, existing, case)
        # Another contact's case has this number, so try the next one.

    raise RuntimeError("Could not find a free case number")


def escalate(cases, existing, case):
    """A more serious report replaces the summary, which may say no one is sick."""
    if case["seriousness"] <= existing["seriousness"]:
        return existing
    return cases.update_item(
        Key={"caseId": existing["caseId"]},
        UpdateExpression="SET urgency = :urgency, illness = :illness, seriousness = :seriousness, summary = :summary",
        ExpressionAttributeValues={
            f":{name}": case[name] for name in ("urgency", "illness", "seriousness", "summary")
        },
        ReturnValues="ALL_NEW",
    )["Attributes"]


def spoken_summary(case, language):
    number = common.spoken_id(case["caseId"])
    if language == "es":
        text = f"Abrí un caso para usted. El número es {number}."
        if case["illness"]:
            text += " Si alguien se siente mal, busque atención médica ahora. En una emergencia, cuelgue y llame al 911."
        return text
    text = f"I've opened a case for you. The number is {number}."
    if case["illness"]:
        text += " If anyone feels unwell, please get medical help now. In an emergency, hang up and call 911."
    return text
