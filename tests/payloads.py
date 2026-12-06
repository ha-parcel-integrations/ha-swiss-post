"""Sample Swiss Post API payloads shared by the test modules.

Shaped after real, live-captured responses with every identifying field either
blanked or replaced by an invented value — the tracking numbers below are made
up, not somebody's parcel. Kept in one module rather than inline in each test:
when the payload shape turns out to differ from what we assumed, there is then
exactly one place to fix.

Both sources read the app backend's per-parcel record: a tracking hub gets it
from the anonymous search, an account hub as enrichment on top of its inbox.
"""

from __future__ import annotations

ACTIVE_CODE = "990012345678901234"
DELIVERED_CODE = "990098765432109876"


# A planned delivery day, as ``deliveryAddress.timeRange.from`` carries it:
# midnight Swiss time on 2026-04-16.
PLANNED_DAY_MS = 1776290400000


def with_status(sample: dict, status: str, *, complete: bool = False) -> dict:
    """Set the record's ``mailpieceStatus`` to ``status``."""
    sample["mailpieceStatus"] = {
        **sample["mailpieceStatus"],
        "status": status,
        "isComplete": complete,
    }
    return sample


def with_planned_day(sample: dict, from_ms: int | None) -> dict:
    """Set (or clear) the planned delivery day on the delivery address."""
    address = sample["deliveryAddress"]
    if from_ms is None:
        address.pop("timeRange", None)
    else:
        address["timeRange"] = {"from": from_ms, "to": None}
    return sample


def delivered_sample(code: str = DELIVERED_CODE) -> dict:
    """The search record for a delivered parcel."""
    return account_detail(code)


def active_sample(code: str = ACTIVE_CODE) -> dict:
    """A parcel on its way, with a planned delivery day."""
    sample = with_status(account_detail(code), "ON_GOING_DELIVERY")
    sample["mailpieceStatus"].pop("timestamp")
    sample["events"] = sample["events"][1:]
    return with_planned_day(sample, PLANNED_DAY_MS)


def letter_sample(code: str = ACTIVE_CODE) -> dict:
    """A letter in transit."""
    sample = active_sample(code)
    sample.update({"mailpieceType": "LETTER", "productName": "A Mail Plus"})
    sample["physicalDimensions"] = {"dimensions": None, "weight": None}
    return sample


def pickup_sample(code: str = ACTIVE_CODE) -> dict:
    """A parcel waiting at a post office."""
    sample = with_status(active_sample(code), "WAITING_FOR_PICKUP")
    sample["deliveryAddress"]["pickupOffice"] = "3011 Bern"
    return sample


def search_response(detail: dict) -> dict:
    """The envelope the search answers a known code with."""
    return {"detail": detail, "singleResult": True, "singleResultNoInfo": False}


def no_info_response(code: str) -> dict:
    """What the search answers for a code Swiss Post knows nothing about."""
    return {
        "overviewElements": [
            {
                "mailpieceId": code,
                "mailpieceType": "UNKNOWN",
                "mailpieceStatusType": "NOT_YET_SENT",
                "isComplete": False,
            }
        ],
        "singleResult": False,
        "singleResultNoInfo": True,
    }


# ---------------------------------------------------------------------------
# Account inbox (mobserv overview) samples
#
# Field names and the status vocabulary come from the 9.6.0 APK's
# ``MailpieceTrackingOverviewElement`` / ``MailpieceStatusType`` models, so these
# mirror the real wire shape rather than a guess. Person/address fields are
# blanked per the suite's privacy rule.
# ---------------------------------------------------------------------------

ACCOUNT_IN_ID = "990011112222333344"
ACCOUNT_OUT_ID = "990055556666777788"
ACCOUNT_LETTER_ID = "990099998888777766"


def account_element(
    mailpiece_id: str = ACCOUNT_IN_ID,
    *,
    status: str = "ON_GOING_DELIVERY",
    complete: bool = False,
    mailpiece_type: str = "PARCEL",
    outgoing: bool = False,
    pickup_office: str | None = None,
    timestamp: int | None = 1776328109000,
) -> dict:
    """One ``MailpieceTrackingOverviewElement`` as the inbox returns it."""
    return {
        "mailpieceId": mailpiece_id,
        "mailpieceKey": "opaque-detail-key",
        "mailpieceType": mailpiece_type,
        "productName": "Parcel",
        "mailpieceStatusType": status,
        "statusTimestamp": timestamp,
        "statusEndTimestamp": None,
        "signatureRequired": False,
        "summaryDescription": "99.00.111122.22333344",
        "demoMode": "OFF",
        "isComplete": complete,
        "deliveryAddress": {
            "location": {"latitude": 46.94, "longitude": 7.44},
            "locationName": None,
            "address": "",
            "addressDetail": {
                "name1": None,
                "name2": None,
                "name3": None,
                "street": None,
                "houseNumber": None,
                "city": "Bern",
                "zip4": "3011",
                "country": "CH",
            },
            "addressType": "OTHER",
            "pickupOffice": pickup_office,
            "collectionCode": None,
            "postboxDeliveryStatus": "NOT_POSSIBLE",
        },
        "displayDeliveryAddress": True,
        "liveTrackingInfo": None,
        "hasOpenImportPayment": False,
        "openBillingItem": None,
        "isDeletable": False,
        "userIsAddressee": not outgoing,
        "userIsSender": outgoing,
        "proofOfDeliveryImageAvailable": False,
    }


def account_detail(
    mailpiece_id: str = ACCOUNT_IN_ID,
    *,
    weight: str | None = "1.14 kg",
    dimensions: str | None = "40.0 x 25.0 x 15.5 cm",
    events: list | None = None,
) -> dict:
    """The per-parcel enrichment record, as the live 200 returned it.

    Copied from a real response (``996014474200248609``, 2026-09-24) with the
    address fields blanked: weight and dimensions really are **formatted
    strings**, and event timestamps really are epoch milliseconds.
    """
    return {
        "mailpieceId": mailpiece_id,
        "mailpieceKey": "opaque-detail-key",
        "mailpieceType": "PARCEL",
        "productName": "Parcel",
        "isInternationalShipment": False,
        "userAddressIsVerified": False,
        "valueAddedServices": [],
        "mailpieceBadges": [],
        "billingItems": [],
        "orders": {"orderedServices": []},
        "events": events
        if events is not None
        else [
            {
                "timestamp": 1776328109000,
                "title": "Delivered",
                "subtitle": "Deposited with authorization for delivery",
                "eventType": "OTHER",
            },
            {
                "timestamp": 1776314232000,
                "title": "Loading into delivery vehicle",
                "subtitle": "8902 Urdorf Zustellung Pakete",
                "eventType": "OTHER",
                "location": {"latitude": 47.36763, "longitude": 8.42760},
                "locationPrecision": "HOUSE",
            },
        ],
        "mailpieceStatus": {
            "status": "DELIVERED",
            "title": "Delivered",
            "subtitle": "16 April 2026 10:28",
            "timestamp": 1776328109000,
            "isComplete": True,
        },
        "deliveryAddress": {
            "addressDetail": {"city": "Bern", "zip4": "3011"},
            "addressType": "OTHER",
            "postboxDeliveryStatus": "NOT_POSSIBLE",
        },
        "physicalDimensions": {"dimensions": dimensions, "weight": weight},
    }


def detail_response(detail: dict | None = None) -> dict:
    """The envelope the enrichment call answers with."""
    return {
        "detail": detail if detail is not None else account_detail(),
        "singleResult": True,
        "singleResultNoInfo": detail is None,
    }


def overview_response(
    in_progress: list | None = None, completed: list | None = None
) -> dict:
    """A ``MailpieceTrackingOverview`` envelope."""
    return {
        "inProgress": in_progress if in_progress is not None else [],
        "completed": completed if completed is not None else [],
        "standaloneTaxCards": [],
    }
