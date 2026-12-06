"""Tests for the pure parcel-mapping helpers.

These need no Home Assistant instance — the whole point of keeping
``parcels.py`` free of I/O is that the carrier-specific mapping (the part you
rewrite per carrier) can be tested as plain functions.
"""

from datetime import UTC, datetime, timedelta

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.swiss_post import parcels as parcels_module
from custom_components.swiss_post.const import (
    CAPABILITIES,
    CONF_DELIVERED_FILTER_AMOUNT,
    CONF_DELIVERED_FILTER_TYPE,
    DOMAIN,
    KNOWN_CAPABILITIES,
    ParcelStatus,
)
from custom_components.swiss_post.parcels import (
    apply_delivered_filter,
    format_dimensions,
    parse_iso,
    sort_parcels_by_ts,
)
from custom_components.swiss_post.tracking.parcels import (
    normalize_parcel,
    overview_from_detail,
)

from .payloads import (
    ACTIVE_CODE,
    DELIVERED_CODE,
    active_sample,
    delivered_sample,
    letter_sample,
    pickup_sample,
    with_status,
)


@pytest.fixture(autouse=True)
def _reset_one_shot_logs():
    """Clear the module's one-shot log state between tests."""
    parcels_module._warned_once.clear()


# ---------------------------------------------------------------------------
# timestamp helpers
# ---------------------------------------------------------------------------


def test_parse_iso_handles_z_naive_and_garbage():
    assert parse_iso("2026-04-16T10:28:29Z").tzinfo is not None
    # A naive value is assumed UTC so mixed lists still sort.
    assert parse_iso("2026-04-16T10:28:29").tzinfo == UTC
    assert parse_iso("not-a-date") is None
    assert parse_iso(None) is None


def test_format_dimensions_rounds_the_text():
    assert format_dimensions(27.9, 5.1, 27.9)["text"] == "28 x 5 x 28 cm"


def test_format_dimensions_needs_all_three_axes():
    assert format_dimensions(30, 20, 10) == {
        "length": 30,
        "width": 20,
        "height": 10,
        "text": "30 x 20 x 10 cm",
    }
    assert format_dimensions(30, None, 10) is None


# ---------------------------------------------------------------------------
# normalize_parcel — the canonical contract
# ---------------------------------------------------------------------------

CANONICAL_KEYS = [
    "carrier",
    "barcode",
    "sender",
    "receiver",
    "contents",
    "status",
    "raw_status",
    "delivered",
    "delivered_at",
    "planned_from",
    "planned_to",
    "pickup",
    "pickup_point",
    "url",
    "weight",
    "dimensions",
    "history",
    "raw",
]


def test_normalize_publishes_exactly_the_canonical_keys():
    """The aggregator and cross-carrier dashboards depend on this key set."""
    assert list(normalize_parcel(delivered_sample())) == CANONICAL_KEYS


def test_normalize_delivered_parcel():
    parcel = normalize_parcel(delivered_sample())
    assert parcel["carrier"] == "Swiss Post"
    assert parcel["barcode"] == DELIVERED_CODE
    assert parcel["receiver"] == "3011 Bern"
    assert parcel["status"] == ParcelStatus.DELIVERED
    assert parcel["raw_status"] == "DELIVERED"
    assert parcel["delivered"] is True
    assert parcel["delivered_at"] == "2026-04-16T08:28:29+00:00"
    assert parcel["planned_from"] is None
    assert parcel["planned_to"] is None
    assert parcel["pickup"] is False
    assert parcel["pickup_point"] is None
    assert parcel["url"] == (
        f"https://www.post.ch/swisspost-tracking?formattedParcelCodes={DELIVERED_CODE}"
    )
    assert parcel["weight"] == 1.14
    assert parcel["dimensions"]["length"] == 40.0
    assert parcel["history"] is None  # opt-in, default off


def test_delivered_at_falls_back_to_the_newest_event():
    """``mailpieceStatus.timestamp`` was missing on a real returned parcel."""
    raw = delivered_sample()
    raw["mailpieceStatus"].pop("timestamp")
    raw["events"][1]["timestamp"] = 1776400000000
    assert overview_from_detail(raw)["statusTimestamp"] == 1776400000000


def test_overview_from_detail_without_events_or_status():
    overview = overview_from_detail({"mailpieceId": ACTIVE_CODE})
    assert overview["mailpieceStatusType"] is None
    assert overview["statusTimestamp"] is None
    assert overview["userIsSender"] is False


def test_normalize_active_parcel_uses_the_planned_day():
    parcel = normalize_parcel(active_sample())
    assert parcel["status"] == ParcelStatus.IN_TRANSIT
    assert parcel["delivered"] is False
    assert parcel["delivered_at"] is None
    assert parcel["planned_from"] == "2026-04-15T22:00:00+00:00"
    assert parcel["planned_to"] == "2026-04-16T23:59:59+02:00"  # the whole day


def test_normalize_returned_parcel_is_not_delivered():
    raw = with_status(delivered_sample(), "RETURNED", complete=True)
    parcel = normalize_parcel(raw)
    assert parcel["status"] == ParcelStatus.RETURNING
    assert parcel["delivered"] is False


def test_normalize_letter():
    parcel = normalize_parcel(letter_sample())
    assert parcel["status"] == ParcelStatus.IN_TRANSIT
    assert parcel["weight"] is None
    assert parcel["dimensions"] is None


def test_normalize_pickup_parcel():
    parcel = normalize_parcel(pickup_sample())
    assert parcel["status"] == ParcelStatus.AT_PICKUP_POINT
    assert parcel["pickup"] is True
    assert parcel["pickup_point"] == "3011 Bern"
    assert parcel["planned_from"] is None


def test_normalize_pending_placeholder():
    """A tracked-but-not-yet-scanned code still yields a full parcel dict."""
    parcel = normalize_parcel({"mailpieceId": ACTIVE_CODE})
    assert parcel["barcode"] == ACTIVE_CODE
    assert parcel["status"] == ParcelStatus.UNKNOWN
    assert parcel["delivered"] is False
    assert parcel["raw_status"] is None
    assert parcel["receiver"] is None
    assert parcel["weight"] is None
    assert parcel["dimensions"] is None
    assert parcel["history"] is None


def test_normalize_without_a_tracking_number_has_no_deep_link():
    assert normalize_parcel({})["url"] is None


def test_normalize_history_is_opt_in():
    raw = delivered_sample()
    assert normalize_parcel(raw)["history"] is None
    history = normalize_parcel(raw, include_history=True)["history"]
    assert [entry["raw_status"] for entry in history] == [
        "Loading into delivery vehicle",
        "Delivered",
    ]
    # Coordinates never leave raw.
    assert all("location" not in entry for entry in history)


def test_normalize_keeps_raw_payload():
    raw = active_sample()
    assert normalize_parcel(raw)["raw"] is raw


# ---------------------------------------------------------------------------
# sort_parcels_by_ts
# ---------------------------------------------------------------------------


def test_sort_parcels_ascending_puts_unparseable_last():
    parcels = [
        {"barcode": "a", "planned_from": "2026-05-02T10:00:00Z"},
        {"barcode": "b", "planned_from": None},
        {"barcode": "c", "planned_from": "2026-05-01T10:00:00Z"},
    ]
    ordered = [p["barcode"] for p in sort_parcels_by_ts(parcels, "planned_from")]
    assert ordered == ["c", "a", "b"]


def test_sort_parcels_descending_still_puts_unparseable_last():
    parcels = [
        {"barcode": "a", "delivered_at": "2026-05-02T10:00:00Z"},
        {"barcode": "b", "delivered_at": "nonsense"},
        {"barcode": "c", "delivered_at": "2026-05-01T10:00:00Z"},
    ]
    ordered = [
        p["barcode"]
        for p in sort_parcels_by_ts(parcels, "delivered_at", descending=True)
    ]
    assert ordered == ["a", "c", "b"]


# ---------------------------------------------------------------------------
# apply_delivered_filter
# ---------------------------------------------------------------------------


def _entry(filter_type: str, amount: int) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        options={
            CONF_DELIVERED_FILTER_TYPE: filter_type,
            CONF_DELIVERED_FILTER_AMOUNT: amount,
        },
        unique_id=DOMAIN,
    )


def _delivered_pair() -> list[dict]:
    now = datetime.now(UTC)
    return [
        {"barcode": "RECENT", "delivered_at": (now - timedelta(days=1)).isoformat()},
        {"barcode": "OLD", "delivered_at": (now - timedelta(days=30)).isoformat()},
    ]


def test_delivered_filter_by_days():
    kept = apply_delivered_filter(_delivered_pair(), _entry("days", 7))
    assert [p["barcode"] for p in kept] == ["RECENT"]


def test_delivered_filter_by_count():
    parcels = _delivered_pair()
    assert apply_delivered_filter(parcels, _entry("parcels", 1)) == parcels[:1]


def test_delivered_filter_keeps_unparseable_timestamp():
    """Better to show a parcel with a broken date than to silently drop it."""
    parcels = [{"barcode": "WEIRD", "delivered_at": "nonsense"}]
    assert apply_delivered_filter(parcels, _entry("days", 7)) == parcels


def test_capabilities_are_known_values():
    """A typo here would silently misreport this carrier on the docs site."""
    assert CAPABILITIES <= KNOWN_CAPABILITIES


def test_capabilities_cover_every_known_field():
    """The search record fills every field the carrier can supply.

    ``contents`` is the one it never fills: only the user sets it.
    """
    assert KNOWN_CAPABILITIES - {"contents"} == CAPABILITIES
