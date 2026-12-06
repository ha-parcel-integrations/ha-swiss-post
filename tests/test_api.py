"""Tests for the Swiss Post public tracking client."""

import json
import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.swiss_post.const import TRACKING_SEARCH_URL
from custom_components.swiss_post.tracking.api import (
    SwissPostApiClient,
    SwissPostApiError,
)

from .payloads import (
    DELIVERED_CODE,
    delivered_sample,
    no_info_response,
    search_response,
)

DEVICE_ID = "5f0c2a1e-0000-5000-8000-000000000000"


def _response(status: int, body: object = None):
    """Build a mock aiohttp response context manager."""
    response = AsyncMock()
    response.status = status
    if isinstance(body, str):
        response.json = AsyncMock(side_effect=json.JSONDecodeError("x", body, 0))
    else:
        response.json = AsyncMock(return_value=body)
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=response)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


def _client(response) -> tuple[SwissPostApiClient, MagicMock]:
    session = MagicMock()
    session.get = MagicMock(return_value=response)
    return SwissPostApiClient(session, DEVICE_ID), session


async def test_known_code_returns_the_detail_record():
    detail = delivered_sample()
    client, session = _client(_response(200, search_response(detail)))

    assert await client.async_get_parcel(DELIVERED_CODE) == detail

    args, kwargs = session.get.call_args
    assert args == (TRACKING_SEARCH_URL,)
    assert kwargs["params"] == {"mailpieceId": DELIVERED_CODE, "dontFollow": "true"}
    assert kwargs["headers"]["x-device-id"] == DEVICE_ID
    assert "Authorization" not in kwargs["headers"]


async def test_a_404_is_not_found(caplog):
    client, _ = _client(_response(404))
    with caplog.at_level(logging.WARNING):
        assert await client.async_get_parcel(DELIVERED_CODE) is None
    assert "has no data for tracking code" in caplog.text


async def test_a_no_info_answer_is_not_found_not_registered():
    """An unknown code can answer 200 with a NOT_YET_SENT placeholder element."""
    client, _ = _client(_response(200, no_info_response(DELIVERED_CODE)))
    assert await client.async_get_parcel(DELIVERED_CODE) is None


async def test_the_not_found_warning_is_logged_once_per_code(caplog):
    session = MagicMock()
    session.get = MagicMock(side_effect=[_response(404), _response(404)])
    client = SwissPostApiClient(session, DEVICE_ID)
    with caplog.at_level(logging.WARNING):
        await client.async_get_parcel(DELIVERED_CODE)
        await client.async_get_parcel(DELIVERED_CODE)
    assert caplog.text.count("has no data for tracking code") == 1


async def test_an_unexpected_status_raises():
    client, _ = _client(_response(500))
    with pytest.raises(SwissPostApiError, match="HTTP 500"):
        await client.async_get_parcel(DELIVERED_CODE)


async def test_an_unparseable_body_raises():
    client, _ = _client(_response(200, "<html>"))
    with pytest.raises(SwissPostApiError, match="unparseable"):
        await client.async_get_parcel(DELIVERED_CODE)


async def test_a_non_object_body_raises():
    client, _ = _client(_response(200, []))
    with pytest.raises(SwissPostApiError, match="not a JSON object"):
        await client.async_get_parcel(DELIVERED_CODE)
