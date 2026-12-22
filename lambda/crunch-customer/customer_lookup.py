"""crunch-customer-lookup: recognizes a caller. See docs/crunch-customer-data.md."""

from boto3.dynamodb.conditions import Key

import common

SEVERITY_ORDER = {"high": 0, "moderate": 1}


def handler(event, context):
    request = common.Request(event)
    customer = common.find_customer(request)

    result = known_customer(customer) if customer else unknown_customer(request)
    result.update(screen(request, result))
    return result


def unknown_customer(request):
    language = request.language or "en"
    return {
        "found": "false",
        "customerId": "",
        "customerName": "",
        "firstName": "",
        "vipTier": "none",
        "language": language,
        "city": "",
        "customerSince": "",
        "lifetimeSpend": "",
        "openOrderCount": "0",
        "latestOrderId": "",
        "latestOrderStatus": "",
        "latestOrderSummary": "",
        **recall_fields(None, None),
        "openCaseId": "",
        "openCaseSummary": "",
        "greeting": (
            "Gracias por llamar a Crunch Co."
            if language == "es"
            else "Thanks for calling Crunch Co."
        ),
    }


def known_customer(customer):
    language = customer["language"]
    orders = common.orders_for(customer["customerId"])
    latest = orders[0] if orders else None
    recall_order, batch = worst_recall(orders)
    case = open_case(customer["customerId"])

    return {
        "found": "true",
        "customerId": customer["customerId"],
        "customerName": common.full_name(customer),
        "firstName": customer["firstName"],
        "vipTier": customer["vipTier"],
        "language": language,
        "city": customer["city"],
        "customerSince": customer["customerSince"],
        "lifetimeSpend": customer["lifetimeSpend"],
        "openOrderCount": str(sum(order["status"] != "delivered" for order in orders)),
        "latestOrderId": latest["orderId"] if latest else "",
        "latestOrderStatus": latest["status"] if latest else "",
        "latestOrderSummary": order_line(latest) if latest else "",
        **recall_fields(recall_order, batch),
        "openCaseId": case["caseId"] if case else "",
        "openCaseSummary": case["summary"] if case else "",
        "greeting": greeting(customer, batch),
    }


def worst_recall(orders):
    """The order with the most severe recalled batch. Newer orders win ties."""
    batches = {}
    recalled = []
    for order in orders:
        batch_id = order.get("batchId")
        if not batch_id:
            continue
        if batch_id not in batches:
            batches[batch_id] = common.get_batch(batch_id)
        if batches[batch_id]:
            recalled.append((order, batches[batch_id]))
    if not recalled:
        return None, None
    return min(recalled, key=lambda pair: SEVERITY_ORDER.get(pair[1]["severity"], 9))


def recall_fields(order, batch):
    return {
        "recallAffected": common.as_flag(batch),
        "recallOrderId": order["orderId"] if batch else "",
        "recallBatchId": batch["batchId"] if batch else "",
        "recallProduct": batch["product"] if batch else "",
        "recallReason": batch["reason"] if batch else "",
        "recallSeverity": batch["severity"] if batch else "",
        "recallAction": batch["action"] if batch else "",
    }


def open_case(customer_id):
    cases = common.table("cases").query(
        IndexName="byCustomer",
        KeyConditionExpression=Key("customerId").eq(customer_id),
        ScanIndexForward=False,
        Limit=10,
    )["Items"]
    return next((case for case in cases if case["status"] == "open"), None)


def order_line(order):
    status = common.STATUS_TEXT["en"][order["status"]]
    return f"{order['orderId']}: {order['items']} ({status})"


def greeting(customer, batch):
    name = customer["firstName"]
    if customer["language"] == "es":
        text = f"Hola, {name}. Gracias por llamar a Crunch Co."
        if batch:
            text += f" Uno de sus pedidos incluye {batch['product']}, que estamos retirando del mercado."
            if batch["severity"] == "high":
                text += f" Por favor, no lo coma, porque contiene {batch['reasonEs'].lower()}."
        return text
    text = f"Hi {name}, thanks for calling Crunch Co."
    if batch:
        text += f" One of your orders includes {batch['product']}, which we are recalling."
        if batch["severity"] == "high":
            text += f" Please do not eat it, because it contains {batch['reason'].lower()}."
    return text


def screen(request, result):
    """Ready-made text for the agent's screen, which cannot show empty values."""
    recognized = result["found"] == "true"
    recall = "None"
    if result["recallAffected"] == "true":
        recall = (
            f"{result['recallProduct']}, batch {result['recallBatchId']}, "
            f"in {result['recallOrderId']}. {result['recallReason']}. {result['recallAction']}"
        )
    case = "None"
    if result["openCaseId"]:
        case = f"{result['openCaseId']}: {result['openCaseSummary']}"

    return {
        "screenHeading": result["customerName"] if recognized else "Unknown caller",
        "screenNextStep": next_step(request, result),
        "screenCustomerId": result["customerId"] or "Not recognized",
        "screenVip": result["vipTier"].capitalize(),
        "screenLanguage": {"en": "English", "es": "Spanish"}[result["language"]],
        "screenIntent": request.get("intent").replace("_", " ").capitalize() or "Not given",
        "screenUrgency": request.get("urgency").capitalize() or "Normal",
        "screenSentiment": request.get("sentiment").capitalize() or "Not measured",
        "screenProfile": (
            f"{result['city']}. Customer since {result['customerSince']}. "
            f"Spent {result['lifetimeSpend']}."
            if recognized
            else "No profile matches this phone number."
        ),
        "screenOrder": result["latestOrderSummary"] or "None",
        "screenRecall": recall,
        "screenCase": case,
    }


def next_step(request, result):
    illness = request.get("illness").lower()
    if illness == "yes":
        return "Someone got sick. Make sure they are getting medical help, then take the details."
    if request.get("urgency").lower() == "high" and illness != "no":
        return "Urgent. Ask first whether anyone is unwell. If so, tell them to get medical help now."
    if result["recallSeverity"] == "high":
        return "Tell the caller not to eat the recalled snack, then offer the refund and replacement."
    if result["found"] == "false":
        return "Ask for a name and an order number."
    if result["openCaseId"]:
        return f"Ask whether this is about {result['openCaseId']}."
    if result["latestOrderStatus"] == "delayed":
        return "Apologize for the delayed order and confirm the new date."
    if result["vipTier"] != "none":
        return "Thank them for being a VIP customer."
    return "Ask how you can help."
