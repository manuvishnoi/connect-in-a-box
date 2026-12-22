"""Shared pieces of the Crunch Co. functions: input, data access, and wording."""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3

_dynamodb = boto3.resource("dynamodb")


def _load(name, key):
    rows = json.loads((Path(__file__).parent / "data" / f"{name}.json").read_text("utf-8"))
    return {row[key]: row for row in rows}


# The made-up data ships with the functions. Only cases change, so only they
# are in a table.
CUSTOMERS = _load("customers", "customerId")
ORDERS = _load("orders", "orderId")
BATCHES = _load("batches", "batchId")

# Contact attributes that stand in for a parameter that was not passed.
ATTRIBUTE_FALLBACKS = ("customerId", "language", "intent", "urgency", "sentiment", "illness")

STATUS_TEXT = {
    "en": {
        "processing": "being packed",
        "shipped": "on its way",
        "out_for_delivery": "out for delivery today",
        "delivered": "delivered",
        "delayed": "delayed",
        "recall_hold": "on hold because of our recall",
    },
    "es": {
        "processing": "en preparación",
        "shipped": "en camino",
        "out_for_delivery": "en reparto hoy",
        "delivered": "entregado",
        "delayed": "retrasado",
        "recall_hold": "retenido por nuestro retiro de producto",
    },
}

MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
}


def cases_table():
    return _dynamodb.Table(os.environ["CASES_TABLE"])


class Request:
    """Input from a flow, or a flat object from another Lambda function."""

    def __init__(self, event):
        event = event or {}
        details = event.get("Details")
        if details is None:
            self.parameters, self.contact = event, {}
        else:
            self.parameters = details.get("Parameters") or {}
            self.contact = details.get("ContactData") or {}
        self.attributes = self.contact.get("Attributes") or {}

    def get(self, name):
        value = clean(self.parameters.get(name))
        if not value and name in ATTRIBUTE_FALLBACKS:
            value = clean(self.attributes.get(name))
        return value

    @property
    def phone(self):
        endpoint = self.contact.get("CustomerEndpoint") or {}
        return normalize_phone(self.get("phone") or clean(endpoint.get("Address")))

    @property
    def language(self):
        """The requested language, or "" if there is none we support."""
        language = self.get("language")[:2].lower()
        return language if language in STATUS_TEXT else ""

    @property
    def contact_id(self):
        return (
            self.get("contactId")
            or clean(self.contact.get("InitialContactId"))
            or clean(self.contact.get("ContactId"))
        )


def clean(value):
    return "" if value is None else str(value).strip()


def as_flag(value):
    return "true" if value else "false"


def normalize_phone(value):
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        digits = "1" + digits
    return f"+{digits}" if digits else ""


def normalize_order_id(value):
    digits = re.sub(r"\D", "", value)
    return f"CR-{digits}" if digits else ""


def normalize_batch_id(value):
    """Accepts LOT-4417, or just the 4417 that callers read off the bag."""
    digits = re.sub(r"\D", "", value)
    return f"LOT-{digits}" if digits else ""


def find_customer(request):
    """The customer named by customerId, else the one who has this phone number."""
    customer_id = request.get("customerId").upper()
    if customer_id:
        customer = CUSTOMERS.get(customer_id)
        if customer:
            return customer

    phone = request.phone
    if not phone:
        return None

    # Lets a real phone play one of the made-up customers during a demo.
    demo_callers = json.loads(os.environ.get("DEMO_CALLERS") or "{}")
    if phone in demo_callers:
        return CUSTOMERS.get(demo_callers[phone])

    return next((customer for customer in CUSTOMERS.values() if customer["phone"] == phone), None)


def orders_for(customer_id):
    """The customer's orders, newest first."""
    orders = [order for order in ORDERS.values() if order["customerId"] == customer_id]
    return sorted(orders, key=lambda order: order["orderedDaysAgo"])


def full_name(customer):
    return f"{customer['firstName']} {customer['lastName']}"


def day(offset):
    """Order dates are stored as offsets from today, so the demo never looks old."""
    return (datetime.now(timezone.utc) + timedelta(days=int(offset))).date()


def spoken_date(date, language):
    month = MONTHS[language][date.month - 1]
    return f"{date.day} de {month}" if language == "es" else f"{month} {date.day}"


def spoken_id(value):
    """Reads an ID digit by digit: CR-20418 becomes 2 0 4 1 8."""
    return " ".join(re.sub(r"\D", "", value))
