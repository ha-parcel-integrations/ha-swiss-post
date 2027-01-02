"""Coordinator for the SwissID account inbox source.

Unlike the public tracking coordinator (which polls each code and can suspend
entirely), the account inbox is one batched fetch and is polled at a steady
cadence. It publishes the same canonical parcel lists, split four ways
(incoming/outgoing x active/delivered), so the shared presentation layer can
read them through its ``_bucket`` helper.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
import logging
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ..const import (
    ACCOUNT_DETAIL_CONCURRENCY,
    CONF_ACCOUNT_DETAILS,
    DEFAULT_ACCOUNT_DETAILS,
    DOMAIN,
    MID_INTERVAL_MINUTES,
    ParcelStatus,
)
from ..contents import ContentsStore, normalize_code
from ..events import (
    fire_incoming_change_events,
    fire_outgoing_change_events,
    snapshot_delivery_times,
    snapshot_states,
)
from ..parcels import apply_delivered_filter, sort_parcels_by_ts
from .client import (
    SwissPostAccountApiError,
    SwissPostAccountClient,
    SwissPostAccountForbidden,
    SwissPostAccountReauthRequired,
)
from .parcels import is_outgoing, normalize_account_parcel

_LOGGER = logging.getLogger(__name__)


class SwissPostAccountCoordinator(DataUpdateCoordinator[dict[str, list[dict]]]):
    """Refresh the whole account inbox on a steady cadence."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        client: SwissPostAccountClient,
        entry: ConfigEntry,
    ) -> None:
        """Initialise a continuously-polled account inbox coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} account",
            update_interval=timedelta(minutes=MID_INTERVAL_MINUTES),
        )
        self._client = client
        self.contents_store = ContentsStore(hass, entry.entry_id)
        # update_contents asks which entry a code belongs to.
        self.known_codes: frozenset[str] = frozenset()
        # id(parcel) -> the barcode its contents are stored under, so a contents
        # change can be re-applied without a poll.
        self._parcel_codes: dict[int, str] = {}
        # None on the first refresh deliberately suppresses historical events.
        self._known_state: dict[str, ParcelStatus] | None = None
        self._known_delivery_times: dict[str, tuple[str | None, str | None]] | None = (
            None
        )
        self._known_outgoing_state: dict[str, ParcelStatus] | None = None
        self._cached_device_id: str | None = None
        self.last_success_time: datetime | None = None
        # Account polling never suspends and never skips an individual parcel,
        # so these two mirror the tracking coordinator's interface as constants.
        self._current_tier_minutes: int | None = MID_INTERVAL_MINUTES

    def _apply_contents(self, parcel: dict) -> dict:
        """Put the user's own contents text over the carrier's, when there is one."""
        if parcel["barcode"]:
            user_value = self.contents_store.get(parcel["barcode"])
            if user_value is not None:
                parcel["contents"] = user_value
        return parcel

    @callback
    def async_reapply_contents(self) -> None:
        """Re-read the contents store into the published parcels, without a poll.

        Publishes new dicts: Home Assistant's current states hold the old ones,
        so changing those in place would look like no change at all.
        """
        codes: dict[int, str] = {}

        def reapplied(parcels: list[dict]) -> list[dict]:
            fresh = []
            for parcel in parcels:
                code = self._parcel_codes.get(id(parcel), parcel["barcode"])
                user_value = self.contents_store.get(code) if code else None
                copy = {**parcel, "contents": user_value}
                codes[id(copy)] = code
                fresh.append(copy)
            return fresh

        self.data = {
            key: reapplied(parcels) for key, parcels in (self.data or {}).items()
        }
        self._parcel_codes = codes
        self.async_update_listeners()

    @property
    def current_tier_minutes(self) -> int | None:
        """Steady account cadence (diagnostics only)."""
        return self._current_tier_minutes

    @property
    def delivered_codes(self) -> set[str]:
        """Account polls are batched; no parcel is ever skipped from a fetch."""
        return set()

    async def _async_details(self, items: list[dict]) -> list[dict[str, Any] | None]:
        """Fetch the per-parcel enrichment record for each inbox item.

        One extra request per parcel, which is why it is opt-in. A parcel whose
        enrichment fails keeps its summary-only fields rather than failing the
        whole poll — the inbox itself already succeeded, and losing a weight is
        not worth losing every parcel.
        """
        semaphore = asyncio.Semaphore(ACCOUNT_DETAIL_CONCURRENCY)

        async def one(item: dict) -> dict[str, Any] | None:
            async with semaphore:
                return await self._client.async_get_detail(
                    str(item.get("mailpieceId") or "")
                )

        results = await asyncio.gather(
            *(one(item) for item in items), return_exceptions=True
        )
        details: list[dict[str, Any] | None] = []
        for item, result in zip(items, results, strict=True):
            if isinstance(result, BaseException):
                if not isinstance(
                    result, (SwissPostAccountApiError, aiohttp.ClientError)
                ):
                    raise result
                _LOGGER.warning(
                    "Swiss Post could not load the details of %s: %s",
                    item.get("mailpieceId"),
                    result,
                )
                details.append(None)
            else:
                details.append(result)
        return details

    def _device_id(self) -> str | None:
        """Resolve (and cache) this entry's device id for event payloads."""
        if self._cached_device_id is not None:
            return self._cached_device_id
        registry = dr.async_get(self.hass)
        device = next(
            iter(
                dr.async_entries_for_config_entry(registry, self.config_entry.entry_id)
            ),
            None,
        )
        if device is not None:
            self._cached_device_id = device.id
        return self._cached_device_id

    async def _async_update_data(self) -> dict[str, list[dict]]:
        """Fetch the inbox and split it four ways."""
        try:
            payload = await self._client.async_get_overview()
        except SwissPostAccountReauthRequired as err:
            # ConfigEntryAuthFailed is the only exception DataUpdateCoordinator
            # turns into HA's reauth flow. Anything else — including re-raising
            # our own error — is swallowed into ConfigEntryNotReady/UpdateFailed
            # and the entry would retry a dead refresh chain forever instead of
            # asking the user to sign in again.
            raise ConfigEntryAuthFailed(
                f"Swiss Post account needs to be signed in again: {err}"
            ) from err
        except SwissPostAccountForbidden as err:
            # Deliberately not ConfigEntryAuthFailed: the token validated and
            # the account was refused anyway, so a reauth prompt would send the
            # user through a login that lands on the same refusal.
            raise UpdateFailed(
                f"Swiss Post refused this account's inbox ({err}); "
                "signing in again will not change that"
            ) from err
        except SwissPostAccountApiError as err:
            raise UpdateFailed(
                f"Unable to update Swiss Post account inbox: {err}"
            ) from err

        raw_items = [
            item
            for key in ("inProgress", "completed")
            for item in (payload.get(key) or [])
            if isinstance(item, dict)
        ]

        # The inbox is a summary; weight, dimensions and the event timeline need
        # a second call per parcel. Opt-in for exactly that reason, and read
        # fresh every poll so toggling the option takes effect on the next one.
        if self.config_entry.options.get(CONF_ACCOUNT_DETAILS, DEFAULT_ACCOUNT_DETAILS):
            details = await self._async_details(raw_items)
        else:
            details = [None] * len(raw_items)

        parcels = [
            self._apply_contents(normalize_account_parcel(item, detail=detail))
            for item, detail in zip(raw_items, details, strict=True)
        ]
        self.known_codes = frozenset(
            normalize_code(p["barcode"]) for p in parcels if p["barcode"]
        )
        self._parcel_codes = {id(p): p["barcode"] or "" for p in parcels}
        incoming = [
            p
            for p, item in zip(parcels, raw_items, strict=True)
            if not is_outgoing(item)
        ]
        outgoing = [
            p for p, item in zip(parcels, raw_items, strict=True) if is_outgoing(item)
        ]

        device_id = self._device_id()

        incoming_active = sort_parcels_by_ts(
            [p for p in incoming if not p["delivered"]], "planned_from"
        )
        incoming_delivered_sorted = sort_parcels_by_ts(
            [p for p in incoming if p["delivered"]], "delivered_at", descending=True
        )
        incoming_delivered = apply_delivered_filter(
            incoming_delivered_sorted, self.config_entry
        )
        outgoing_active = sort_parcels_by_ts(
            [p for p in outgoing if not p["delivered"]], "planned_from"
        )
        outgoing_delivered_sorted = sort_parcels_by_ts(
            [p for p in outgoing if p["delivered"]], "delivered_at", descending=True
        )
        outgoing_delivered = apply_delivered_filter(
            outgoing_delivered_sorted, self.config_entry
        )

        # Events and remembered state cover every parcel; the retention option
        # only limits what the delivered sensor shows.
        seen_incoming = incoming_active + incoming_delivered_sorted
        fire_incoming_change_events(
            self.hass,
            seen_incoming,
            self._known_state,
            self._known_delivery_times,
            device_id,
        )
        self._known_state = snapshot_states(seen_incoming)
        self._known_delivery_times = snapshot_delivery_times(seen_incoming)

        seen_outgoing = outgoing_active + outgoing_delivered_sorted
        fire_outgoing_change_events(
            self.hass, seen_outgoing, self._known_outgoing_state, device_id
        )
        self._known_outgoing_state = snapshot_states(seen_outgoing)

        self.last_success_time = datetime.now(UTC)
        return {
            "incoming_active": incoming_active,
            "incoming_delivered": incoming_delivered,
            "outgoing_active": outgoing_active,
            "outgoing_delivered": outgoing_delivered,
        }
