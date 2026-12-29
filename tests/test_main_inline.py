import os

os.environ.setdefault("API_ID", "123456")
os.environ.setdefault("API_HASH", "test_api_hash")
os.environ.setdefault("OWNER_ID", "123456789")

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import main


def test_start_inline_subsystem_uses_authenticated_user_id(monkeypatch):
    async def scenario():
        client = MagicMock()
        client.get_me = AsyncMock(
            return_value=SimpleNamespace(id=123456789)
        )

        registry = MagicMock()

        manager = MagicMock()
        manager.start = AsyncMock(
            return_value=SimpleNamespace(
                username="nexus12345678_bot",
                internal_id="NX-12345678",
            )
        )
        manager.stop = AsyncMock()

        registry_class = MagicMock(return_value=registry)
        manager_class = MagicMock(return_value=manager)

        monkeypatch.setattr(main, "BotRegistry", registry_class)
        monkeypatch.setattr(main, "InlineManager", manager_class)

        result = await main.start_inline_subsystem(client)

        registry_class.assert_called_once_with()
        manager_class.assert_called_once_with(
            client=client,
            registry=registry,
            owner_id=123456789,
        )

        manager.start.assert_awaited_once()
        assert result is manager
        assert client.inline_manager is manager

    asyncio.run(scenario())


def test_start_inline_subsystem_stops_manager_on_failure(monkeypatch):
    async def scenario():
        client = MagicMock()
        client.get_me = AsyncMock(
            return_value=SimpleNamespace(id=123456789)
        )

        manager = MagicMock()
        manager.start = AsyncMock(
            side_effect=RuntimeError("startup failed")
        )
        manager.stop = AsyncMock()

        monkeypatch.setattr(main, "BotRegistry", MagicMock())
        monkeypatch.setattr(
            main,
            "InlineManager",
            MagicMock(return_value=manager),
        )

        with pytest.raises(RuntimeError, match="startup failed"):
            await main.start_inline_subsystem(client)

        manager.stop.assert_awaited_once()
        assert client.inline_manager is None

    asyncio.run(scenario())


def test_start_inline_subsystem_propagates_cancellation(monkeypatch):
    async def scenario():
        client = MagicMock()
        client.get_me = AsyncMock(
            return_value=SimpleNamespace(id=123456789)
        )

        manager = MagicMock()
        manager.start = AsyncMock(
            side_effect=asyncio.CancelledError()
        )
        manager.stop = AsyncMock()

        monkeypatch.setattr(main, "BotRegistry", MagicMock())
        monkeypatch.setattr(
            main,
            "InlineManager",
            MagicMock(return_value=manager),
        )

        with pytest.raises(asyncio.CancelledError):
            await main.start_inline_subsystem(client)

        manager.stop.assert_awaited_once()
        assert client.inline_manager is None

    asyncio.run(scenario())


def test_stop_inline_subsystem():
    async def scenario():
        manager = MagicMock()
        manager.stop = AsyncMock()

        await main.stop_inline_subsystem(manager)

        manager.stop.assert_awaited_once()

    asyncio.run(scenario())


def test_stop_inline_subsystem_accepts_none():
    asyncio.run(main.stop_inline_subsystem(None))


def test_stop_inline_subsystem_handles_errors():
    async def scenario():
        manager = MagicMock()
        manager.stop = AsyncMock(
            side_effect=RuntimeError("stop failed")
        )

        await main.stop_inline_subsystem(manager)

    asyncio.run(scenario())


def test_inline_watchdog_recovers_stopped_polling():
    async def scenario():
        stop_event = asyncio.Event()

        manager = MagicMock()
        manager.is_running = False
        manager.start = AsyncMock()

        async def restart():
            manager.is_running = True
            stop_event.set()

        manager.start.side_effect = restart

        await main.inline_watchdog(
            manager,
            stop_event,
            check_interval=0.01,
            initial_retry_delay=0.01,
            max_retry_delay=0.02,
        )

        manager.start.assert_awaited_once()

    asyncio.run(scenario())


def test_inline_watchdog_retries_after_failure():
    async def scenario():
        stop_event = asyncio.Event()

        manager = MagicMock()
        manager.is_running = False

        calls = 0

        async def restart():
            nonlocal calls
            calls += 1

            if calls == 1:
                raise RuntimeError("temporary error")

            manager.is_running = True
            stop_event.set()

        manager.start = AsyncMock(side_effect=restart)

        await main.inline_watchdog(
            manager,
            stop_event,
            check_interval=0.01,
            initial_retry_delay=0.01,
            max_retry_delay=0.02,
        )

        assert calls == 2

    asyncio.run(scenario())


def test_inline_watchdog_uses_exponential_backoff(monkeypatch):
    async def scenario():
        stop_event = asyncio.Event()
        delays = []

        manager = MagicMock()
        manager.is_running = False
        manager.start = AsyncMock(
            side_effect=[
                RuntimeError("first"),
                RuntimeError("second"),
                RuntimeError("third"),
            ]
        )

        async def fake_wait_for(awaitable, timeout):
            delays.append(timeout)
            awaitable.close()

            if len(delays) == 3:
                stop_event.set()
                raise asyncio.TimeoutError

            raise asyncio.TimeoutError

        monkeypatch.setattr(
            main.asyncio,
            "wait_for",
            fake_wait_for,
        )

        await main.inline_watchdog(
            manager,
            stop_event,
            check_interval=0.01,
            initial_retry_delay=2,
            max_retry_delay=5,
        )

        assert delays == [2, 4, 5]
        assert manager.start.await_count == 3

    asyncio.run(scenario())


def test_inline_watchdog_stops_when_event_is_set():
    async def scenario():
        stop_event = asyncio.Event()
        stop_event.set()

        manager = MagicMock()
        manager.is_running = False
        manager.start = AsyncMock()

        await main.inline_watchdog(
            manager,
            stop_event,
        )

        manager.start.assert_not_awaited()

    asyncio.run(scenario())


def test_inline_watchdog_propagates_cancellation():
    async def scenario():
        stop_event = asyncio.Event()

        manager = MagicMock()
        manager.is_running = True

        task = asyncio.create_task(
            main.inline_watchdog(
                manager,
                stop_event,
                check_interval=60,
            )
        )

        await asyncio.sleep(0)
        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())


def test_inline_watchdog_does_not_restart_running_bot():
    async def scenario():
        stop_event = asyncio.Event()

        manager = MagicMock()
        manager.is_running = True
        manager.start = AsyncMock()

        async def stop_after_check():
            await asyncio.sleep(0.01)
            stop_event.set()

        stopper = asyncio.create_task(stop_after_check())

        await main.inline_watchdog(
            manager,
            stop_event,
            check_interval=0.001,
        )

        await stopper

        manager.start.assert_not_awaited()

    asyncio.run(scenario())
