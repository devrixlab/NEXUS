
import asyncio
from unittest.mock import AsyncMock

import pytest

from core.inline.bot_client import BotAPIError, BotClient


def test_set_my_settings_sends_correct_parameters():
    async def scenario():
        client = BotClient("123456:fake_token")
        client._request = AsyncMock(return_value=True)

        result = await client.set_my_settings(
            supports_inline_queries=True,
            inline_query_placeholder="NEXUS: выберите действие",
        )

        assert result is True

        client._request.assert_awaited_once_with(
            "setMySettings",
            {
                "supports_inline_queries": True,
                "inline_query_placeholder": "NEXUS: выберите действие",
            },
        )

    asyncio.run(scenario())


def test_set_my_settings_supports_false():
    async def scenario():
        client = BotClient("123456:fake_token")
        client._request = AsyncMock(return_value=True)

        await client.set_my_settings(
            supports_inline_queries=False,
        )

        client._request.assert_awaited_once_with(
            "setMySettings",
            {
                "supports_inline_queries": False,
            },
        )

    asyncio.run(scenario())


def test_set_my_settings_rejects_invalid_boolean():
    client = BotClient("123456:fake_token")

    with pytest.raises(ValueError):
        asyncio.run(
            client.set_my_settings(
                supports_inline_queries=1,
            )
        )


def test_set_my_settings_rejects_invalid_placeholder():
    client = BotClient("123456:fake_token")

    with pytest.raises(ValueError):
        asyncio.run(
            client.set_my_settings(
                inline_query_placeholder=123,
            )
        )


def test_set_my_settings_requires_at_least_one_parameter():
    client = BotClient("123456:fake_token")

    with pytest.raises(ValueError):
        asyncio.run(client.set_my_settings())


def test_set_my_settings_rejects_false_api_result():
    async def scenario():
        client = BotClient("123456:fake_token")
        client._request = AsyncMock(return_value=False)

        with pytest.raises(BotAPIError):
            await client.set_my_settings(
                supports_inline_queries=True,
            )

    asyncio.run(scenario())


def test_enable_inline_mode_configures_and_verifies_bot():
    async def scenario():
        client = BotClient("123456:fake_token")

        client.set_my_settings = AsyncMock(
            return_value=True
        )

        expected_info = {
            "id": 123456,
            "is_bot": True,
            "username": "nexus12345678_bot",
            "supports_inline_queries": True,
        }

        client.get_me = AsyncMock(
            return_value=expected_info
        )

        result = await client.enable_inline_mode()

        client.set_my_settings.assert_awaited_once_with(
            supports_inline_queries=True,
            inline_query_placeholder=(
                "NEXUS: выберите действие"
            ),
        )

        client.get_me.assert_awaited_once()
        assert result == expected_info

    asyncio.run(scenario())


def test_enable_inline_mode_rejects_unconfirmed_setting():
    async def scenario():
        client = BotClient("123456:fake_token")

        client.set_my_settings = AsyncMock(
            return_value=True
        )
        client.get_me = AsyncMock(
            return_value={
                "id": 123456,
                "supports_inline_queries": False,
            }
        )

        with pytest.raises(
            BotAPIError,
            match="не подтвердил включение Inline Mode",
        ):
            await client.enable_inline_mode()

    asyncio.run(scenario())


def test_enable_inline_mode_rejects_invalid_bot_info():
    async def scenario():
        client = BotClient("123456:fake_token")

        client.set_my_settings = AsyncMock(
            return_value=True
        )
        client.get_me = AsyncMock(return_value=None)

        with pytest.raises(BotAPIError):
            await client.enable_inline_mode()

    asyncio.run(scenario())


def test_enable_inline_mode_rejects_invalid_placeholder():
    client = BotClient("123456:fake_token")

    with pytest.raises(ValueError):
        asyncio.run(
            client.enable_inline_mode(placeholder=123)
        )
