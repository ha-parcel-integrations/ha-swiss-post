"""Swiss Post parcel tracker custom component for Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import uuid

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .account.client import (
    SwissPostAccountApiError,
    SwissPostAccountClient,
    async_revoke,
)
from .account.coordinator import SwissPostAccountCoordinator
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_DEVICE_ID,
    CONF_ID_TOKEN,
    CONF_KLP_PROFILE_ID,
    CONF_REFRESH_TOKEN,
    CONF_SOURCE,
    DOMAIN,
    PLATFORMS,
    SOURCE_ACCOUNT,
    SOURCE_TRACKING,
)
from .contents import ContentsStore
from .services import async_setup_services, async_unload_services
from .tracking.api import SwissPostApiClient
from .tracking.coordinator import SwissPostCoordinator

_LOGGER = logging.getLogger(__name__)


@dataclass
class SwissPostData:
    """Runtime data attached to the Swiss Post config entry."""

    client: SwissPostApiClient | SwissPostAccountClient
    coordinator: SwissPostCoordinator | SwissPostAccountCoordinator


type SwissPostConfigEntry = ConfigEntry[SwissPostData]


def _is_account(entry: ConfigEntry) -> bool:
    """Whether this entry is an account inbox (vs a public tracking hub)."""
    return entry.data.get(CONF_SOURCE) == SOURCE_ACCOUNT


async def async_setup_entry(hass: HomeAssistant, entry: SwissPostConfigEntry) -> bool:
    """Set up Swiss Post from a config entry."""
    if _is_account(entry):

        async def async_store_tokens(tokens: dict[str, str]) -> None:
            """Persist the rotated token pair after every refresh."""
            hass.config_entries.async_update_entry(
                entry,
                data={
                    **entry.data,
                    CONF_ID_TOKEN: tokens["id_token"],
                    CONF_REFRESH_TOKEN: tokens["refresh_token"],
                    CONF_ACCESS_TOKEN: tokens.get("access_token", ""),
                },
            )

        async def async_store_profile(profile_id: str) -> None:
            """Persist the Post profile the inbox asked us to choose."""
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_KLP_PROFILE_ID: profile_id}
            )

        client: SwissPostApiClient | SwissPostAccountClient
        account_client = SwissPostAccountClient(
            async_get_clientsession(hass),
            id_token=entry.data.get(CONF_ID_TOKEN),
            refresh_token=entry.data.get(CONF_REFRESH_TOKEN),
            device_id=entry.data.get(CONF_DEVICE_ID),
            klp_profile_id=entry.data.get(CONF_KLP_PROFILE_ID),
            token_callback=async_store_tokens,
            profile_callback=async_store_profile,
        )
        client = account_client
        coordinator: SwissPostCoordinator | SwissPostAccountCoordinator = (
            SwissPostAccountCoordinator(hass, account_client, entry)
        )
    else:
        # The lookup wants a device id; derived from the entry so it is stable
        # across restarts without storing one.
        tracking_client = SwissPostApiClient(
            async_get_clientsession(hass),
            str(uuid.uuid5(uuid.NAMESPACE_URL, f"{DOMAIN}:{entry.entry_id}")),
        )
        coordinator = SwissPostCoordinator(hass, tracking_client, entry)
        client = tracking_client

    # Fetch initial data here, before forwarding to platforms. Raising
    # ConfigEntryNotReady from a forwarded platform is too late for HA to catch
    # cleanly; doing the first refresh here lets a transient failure fail the
    # whole entry so HA retries it with backoff. A dead refresh chain surfaces
    # as ConfigEntryAuthFailed from the account coordinator, which HA turns into
    # the reauth flow on its own.
    await coordinator.contents_store.async_load()
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = SwissPostData(client=client, coordinator=coordinator)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Apply option changes (added/removed parcels, history) live via a
    # coordinator refresh — no reload — so per-parcel sensors appear and
    # disappear immediately.
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))

    # track_parcel only makes sense for a tracking hub; the account inbox
    # discovers its own parcels. update_contents serves every entry.
    async_setup_services(hass, hub=not _is_account(entry))

    return True


async def _async_options_updated(
    hass: HomeAssistant, entry: SwissPostConfigEntry
) -> None:
    """Apply changed options by refreshing the coordinator."""
    await entry.runtime_data.coordinator.async_request_refresh()


async def async_unload_entry(hass: HomeAssistant, entry: SwissPostConfigEntry) -> bool:
    """Unload the Swiss Post config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    # Drop a service when the last entry that needs it goes, so unloading one
    # entry never breaks the others.
    others = [
        other
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id and other.state is ConfigEntryState.LOADED
    ]
    hubs_left = any(
        other.data.get(CONF_SOURCE, SOURCE_TRACKING) == SOURCE_TRACKING
        for other in others
    )
    async_unload_services(hass, hubs_left=hubs_left, entries_left=bool(others))
    return True


async def async_remove_entry(hass: HomeAssistant, entry: SwissPostConfigEntry) -> None:
    """Delete the entry's contents and end an account's login."""
    await ContentsStore(hass, entry.entry_id).async_remove()
    refresh_token = entry.data.get(CONF_REFRESH_TOKEN)
    if not _is_account(entry) or not refresh_token:
        return
    try:
        await async_revoke(async_get_clientsession(hass), refresh_token)
    except SwissPostAccountApiError as err:
        _LOGGER.warning(
            "Could not end the Swiss Post login of entry %s: %s", entry.entry_id, err
        )
