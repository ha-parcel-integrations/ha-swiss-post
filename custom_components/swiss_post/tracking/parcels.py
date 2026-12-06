"""Canonical mapping for the public tracking-code lookup.

The lookup answers with the same per-parcel record an account hub fetches for
enrichment, so the account mapping is reused. That record lacks the summary
fields the account inbox puts on top of it; :func:`overview_from_detail`
rebuilds them from the record itself.
"""

from __future__ import annotations

from typing import Any

from ..account.parcels import normalize_account_parcel


def _newest_event_timestamp(detail: dict[str, Any]) -> int | None:
    """Return the newest event's epoch-millisecond timestamp, if any."""
    stamps = [
        stamp
        for event in detail.get("events") or []
        if isinstance(event, dict) and isinstance(stamp := event.get("timestamp"), int)
    ]
    return max(stamps) if stamps else None


def overview_from_detail(detail: dict[str, Any]) -> dict[str, Any]:
    """Return the record with the account overview's summary fields added.

    ``mailpieceStatus.timestamp`` is missing on some parcels (it was absent on a
    returned one), so the newest event stands in for it.
    """
    status = detail.get("mailpieceStatus") or {}
    timestamp = status.get("timestamp")
    return {
        **detail,
        "mailpieceStatusType": status.get("status"),
        "isComplete": status.get("isComplete"),
        "statusTimestamp": timestamp
        if isinstance(timestamp, int)
        else _newest_event_timestamp(detail),
        # The search answers for anyone; the user is never the sender here.
        "userIsSender": False,
    }


def normalize_parcel(raw: dict, *, include_history: bool = False) -> dict:
    """Return a carrier-agnostic parcel dict with the payload under ``raw``.

    The timeline arrives with every lookup, so ``include_history`` only decides
    whether it is published.
    """
    parcel = normalize_account_parcel(overview_from_detail(raw), detail=raw)
    if not include_history:
        parcel["history"] = None
    parcel["raw"] = raw
    return parcel
