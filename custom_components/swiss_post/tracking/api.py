"""Swiss Post public tracking API client.

One keyless call per parcel: the app backend's anonymous ``search``, the same
lookup an account hub uses for enrichment. It needs no session and no bearer,
only an ``x-device-id``.

The contract the coordinator relies on:

* ``async_get_parcel`` returns the raw per-parcel dict on success,
* returns ``None`` when Swiss Post has nothing for the tracking code — an
  unknown number, or one that has not been scanned yet (a normal, expected
  state, never an error),
* raises :class:`SwissPostApiError` for anything else,
* lets ``aiohttp.ClientError`` propagate untouched — ``DataUpdateCoordinator``
  already wraps those into ``UpdateFailed``.
"""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from ..const import TRACKING_SEARCH_URL

_LOGGER = logging.getLogger(__name__)

# Tracking codes we have already reported as empty, so each is logged once per
# HA session instead of on every poll.
_empty_result_logged: set[str] = set()


class SwissPostApiError(Exception):
    """Raised when a Swiss Post API call returns an unexpected response."""

    def __init__(self, detail: str) -> None:
        """Store the detail that triggered the error."""
        super().__init__(f"Swiss Post API request failed: {detail}")
        self.detail = detail


class SwissPostApiClient:
    """Client for Swiss Post's public tracking lookup."""

    def __init__(self, session: aiohttp.ClientSession, device_id: str) -> None:
        """Initialise the client with HA's shared session and a stable device id."""
        self._session = session
        self._device_id = device_id

    async def async_get_parcel(self, tracking_code: str) -> dict[str, Any] | None:
        """Fetch one parcel's record, or ``None`` when Swiss Post has none.

        An unknown code answers ``404``, or ``200`` with no ``detail`` (then
        carrying a placeholder ``overviewElements`` entry instead).
        """
        async with self._session.get(
            TRACKING_SEARCH_URL,
            # dontFollow keeps the lookup from adding the parcel to this
            # device's followed list on every poll.
            params={"mailpieceId": tracking_code, "dontFollow": "true"},
            headers={"x-device-id": self._device_id, "Accept": "application/json"},
        ) as response:
            if response.status == 404:
                self._warn_empty_result(tracking_code)
                return None
            if response.status != 200:
                raise SwissPostApiError(
                    f"HTTP {response.status} from the tracking lookup"
                )
            try:
                payload = await response.json(content_type=None)
            except ValueError as err:
                raise SwissPostApiError(f"unparseable tracking body ({err})") from err

        if not isinstance(payload, dict):
            raise SwissPostApiError("unexpected tracking body (not a JSON object)")
        detail = payload.get("detail")
        if not isinstance(detail, dict):
            self._warn_empty_result(tracking_code)
            return None
        return detail

    @staticmethod
    def _warn_empty_result(tracking_code: str) -> None:
        """Warn once that Swiss Post resolved a tracking code to nothing."""
        if tracking_code in _empty_result_logged:
            return
        _empty_result_logged.add(tracking_code)
        _LOGGER.warning(
            "Swiss Post has no data for tracking code %s — either the number is "
            "unknown to them or the parcel has not been scanned yet. It stays "
            "tracked and fills in as soon as Swiss Post picks it up",
            tracking_code,
        )
