"""crunch-order-status: looks up one order. See docs/crunch-customer-data.md."""

import re

import common

MESSAGES = {
    "en": {
        "not_found": "I could not find that order. Please check the number and try again.",
        "no_orders": "I don't see any orders on your account yet.",
        "verify_needed": "To look that up, I need the order number and the ZIP code it ships to.",
    },
    "es": {
        "not_found": "No encontré ese pedido. Verifique el número e intente de nuevo.",
        "no_orders": "Todavía no veo pedidos en su cuenta.",
        "verify_needed": "Para buscarlo, necesito el número de pedido y el código postal de entrega.",
    },
}


def handler(event, context):
    request = common.Request(event)
    customer = common.find_customer(request)
    language = request.language or (customer["language"] if customer else "en")

    order, reason = find_order(request, customer)
    if not order:
        return empty(reason, language)

    batch = common.get_batch(order.get("batchId"))
    due = common.day(order["dueInDays"])
    return {
        "found": "true",
        "reason": "ok",
        "orderId": order["orderId"],
        "customerId": order["customerId"],
        "status": order["status"],
        "statusText": common.STATUS_TEXT[language][order["status"]],
        "items": order["items"],
        "total": order["total"],
        "orderDate": common.day(-order["orderedDaysAgo"]).isoformat(),
        "expectedDelivery": due.isoformat(),
        "carrier": order["carrier"],
        "recallAffected": common.as_flag(batch),
        "recallBatchId": batch["batchId"] if batch else "",
        "recallProduct": batch["product"] if batch else "",
        "language": language,
        "spokenSummary": spoken_summary(order, batch, due, language),
    }


def find_order(request, customer):
    """Returns (order, reason). Never reveals that someone else's order exists."""
    order_id = common.normalize_order_id(request.get("orderId"))
    if not order_id:
        if not customer:
            return None, "verify_needed"
        orders = common.orders_for(customer["customerId"])
        return (orders[0], "ok") if orders else (None, "no_orders")

    postal_code = re.sub(r"\D", "", request.get("postalCode"))[:5]
    if not customer and not postal_code:
        return None, "verify_needed"

    order = common.table("orders").get_item(Key={"orderId": order_id}).get("Item")
    if not order:
        return None, "not_found"
    if customer and customer["customerId"] == order["customerId"]:
        return order, "ok"
    if postal_code:
        owner = common.get_customer(order["customerId"])
        if owner and owner["postalCode"] == postal_code:
            return order, "ok"
    return None, "not_found"


def empty(reason, language):
    keys = (
        "orderId customerId status statusText items total orderDate "
        "expectedDelivery carrier recallBatchId recallProduct"
    ).split()
    return {
        **dict.fromkeys(keys, ""),
        "found": "false",
        "reason": reason,
        "recallAffected": "false",
        "language": language,
        "spokenSummary": MESSAGES[language][reason],
    }


def spoken_summary(order, batch, due, language):
    number = common.spoken_id(order["orderId"])
    status = order["status"]
    status_text = common.STATUS_TEXT[language][status]
    date = common.spoken_date(due, language)

    if language == "es":
        text = f"Su pedido {number} está {status_text}."
        if status in ("processing", "shipped"):
            text += f" Debe llegar el {date}."
        elif status == "delayed":
            text += f" Lamentamos la demora. La nueva fecha es el {date}."
        if batch:
            text += (
                f" Incluye {batch['product']} del lote {common.spoken_id(batch['batchId'])},"
                f" que estamos retirando del mercado. Motivo: {batch['reasonEs'].lower()}."
            )
            if batch["severity"] == "high":
                text += " Por favor, no lo consuma."
        return text

    verb = "was" if status == "delivered" else "is"
    text = f"Your order {number} {verb} {status_text}."
    if status in ("processing", "shipped"):
        text += f" It should arrive on {date}."
    elif status == "delayed":
        text += f" We're sorry about that. The new date is {date}."
    if batch:
        text += (
            f" It includes {batch['product']} from batch {common.spoken_id(batch['batchId'])},"
            f" which we are recalling. The reason is: {batch['reason'].lower()}."
        )
        if batch["severity"] == "high":
            text += " Please do not eat it."
    return text
