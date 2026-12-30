
import asyncio

import pytest

from core.inline.bot_client import (
    BotAPIError,
    BotClient,
)

TOKEN = "123456789:TEST_SECRET_TOKEN_123456789012345"


class FakeResponse:
    def __init__(self, data):
        self.data = data

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False

    async def json(self, content_type=None):
        if isinstance(self.data, BaseException):
            raise self.data

        return self.data


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.closed = False

    def post(self, url, json=None):
        self.calls.append({
            "url": url,
            "json": json,
        })

        if not self.responses:
            raise RuntimeError("Нет подготовленного ответа")

        return FakeResponse(self.responses.pop(0))

    async def close(self):
        self.closed = True


def run_async(coroutine):
    return asyncio.run(coroutine)


def make_client(responses):
    session = FakeSession(responses)

    client = BotClient(
        TOKEN,
        session=session,
    )

    return client, session


def api_success(result):
    return {
        "ok": True,
        "result": result,
    }


def api_error(code, description="Test error", parameters=None):
    data = {
        "ok": False,
        "error_code": code,
        "description": description,
    }

    if parameters is not None:
        data["parameters"] = parameters

    return data


def test_invalid_token_is_rejected():
    with pytest.raises(ValueError):
        BotClient("")

    with pytest.raises(ValueError):
        BotClient(None)


def test_invalid_timeouts_are_rejected():
    for value in (0, -1, True, "10", float("inf"), float("nan")):
        with pytest.raises(ValueError):
            BotClient(TOKEN, request_timeout=value)

    for value in (-1, 51, True, 1.5):
        with pytest.raises(ValueError):
            BotClient(TOKEN, poll_timeout=value)


def test_get_me():
    client, session = make_client([
        api_success({
            "id": 123456789,
            "username": "nexus_test_bot",
        }),
    ])

    result = run_async(client.get_me())

    assert result["id"] == 123456789
    assert result["username"] == "nexus_test_bot"
    assert session.calls[0]["url"].endswith("/getMe")


def test_get_updates():
    client, session = make_client([
        api_success([
            {
                "update_id": 10,
                "message": {
                    "text": "/start",
                },
            },
        ]),
    ])

    result = run_async(
        client.get_updates(
            offset=10,
            timeout=20,
            allowed_updates=["message"],
        )
    )

    assert result[0]["update_id"] == 10

    assert session.calls[0]["json"] == {
        "offset": 10,
        "timeout": 20,
        "allowed_updates": ["message"],
    }


def test_get_updates_rejects_invalid_timeout():
    client, _ = make_client([])

    with pytest.raises(ValueError):
        run_async(client.get_updates(timeout=100))

    with pytest.raises(ValueError):
        run_async(client.get_updates(timeout=True))


def test_api_error_does_not_expose_token():
    client, _ = make_client([
        api_error(401, "Unauthorized"),
    ])

    with pytest.raises(BotAPIError) as error:
        run_async(client.get_me())

    assert "401" in str(error.value)
    assert error.value.error_code == 401
    assert TOKEN not in str(error.value)


def test_api_error_preserves_retry_after():
    client, _ = make_client([
        api_error(
            429,
            parameters={"retry_after": 15},
        ),
    ])

    with pytest.raises(BotAPIError) as error:
        run_async(client.get_me())

    assert error.value.error_code == 429
    assert error.value.retry_after == 15


def test_invalid_json_is_rejected():
    client, _ = make_client([
        ValueError("invalid json"),
    ])

    with pytest.raises(BotAPIError, match="некорректный JSON"):
        run_async(client.get_me())


def test_non_dictionary_response_is_rejected():
    client, _ = make_client(["invalid"])

    with pytest.raises(BotAPIError, match="некорректный ответ"):
        run_async(client.get_me())


def test_answer_callback_query():
    client, session = make_client([
        api_success(True),
    ])

    run_async(
        client.answer_callback_query(
            "callback-123",
            text="Готово",
            show_alert=True,
        )
    )

    assert session.calls[0]["json"] == {
        "callback_query_id": "callback-123",
        "text": "Готово",
        "show_alert": True,
    }


def test_answer_inline_query():
    client, session = make_client([
        api_success(True),
    ])

    results = [
        {
            "type": "article",
            "id": "config",
            "title": "Настройки NEXUS",
            "input_message_content": {
                "message_text": "NEXUS config",
            },
        },
    ]

    run_async(
        client.answer_inline_query(
            "inline-123",
            results,
            cache_time=5,
        )
    )

    assert session.calls[0]["json"] == {
        "inline_query_id": "inline-123",
        "results": results,
        "cache_time": 5,
        "is_personal": True,
    }


def test_send_message():
    client, session = make_client([
        api_success({
            "message_id": 10,
        }),
    ])

    run_async(
        client.send_message(
            123456789,
            "Привет",
            parse_mode="HTML",
        )
    )

    assert session.calls[0]["json"] == {
        "chat_id": 123456789,
        "text": "Привет",
        "parse_mode": "HTML",
    }


def test_edit_message_text():
    client, session = make_client([
        api_success({
            "message_id": 10,
        }),
    ])

    run_async(
        client.edit_message_text(
            "Обновлено",
            chat_id=123456789,
            message_id=10,
        )
    )

    assert session.calls[0]["json"] == {
        "chat_id": 123456789,
        "message_id": 10,
        "text": "Обновлено",
    }


def test_edit_inline_message():
    client, session = make_client([
        api_success(True),
    ])

    run_async(
        client.edit_message_text(
            "Обновлено",
            inline_message_id="inline-message-123",
        )
    )

    assert session.calls[0]["json"] == {
        "inline_message_id": "inline-message-123",
        "text": "Обновлено",
    }


def test_edit_message_requires_identifiers():
    client, _ = make_client([])

    with pytest.raises(ValueError):
        run_async(client.edit_message_text("Текст"))

    with pytest.raises(ValueError):
        run_async(
            client.edit_message_text(
                "Текст",
                chat_id=123,
                message_id=10,
                inline_message_id="inline-123",
            )
        )


def test_send_message_rejects_empty_text():
    client, _ = make_client([])

    with pytest.raises(ValueError):
        run_async(client.send_message(123456789, ""))


def test_answer_inline_query_rejects_invalid_results():
    client, _ = make_client([])

    with pytest.raises(ValueError):
        run_async(
            client.answer_inline_query(
                "inline-123",
                {},
            )
        )


def test_start_checks_bot_and_starts_polling():
    async def scenario():
        client, _ = make_client([
            api_success({
                "id": 123456789,
                "username": "nexus_test_bot",
            }),
        ])

        async def handler(update):
            pass

        result = await client.start(handler)

        assert result["id"] == 123456789
        assert client.is_running

        await client.stop()

        assert not client.is_running

    run_async(scenario())


def test_start_rejects_non_callable_handler():
    client, _ = make_client([])

    with pytest.raises(ValueError):
        run_async(client.start(None))


def test_stop_closes_owned_session():
    async def scenario():
        client = BotClient(TOKEN)

        await client._ensure_session()
        session = client._session

        await client.stop()

        assert session.closed
        assert client._session is None

    run_async(scenario())


def test_external_session_is_not_closed():
    async def scenario():
        session = FakeSession([])

        client = BotClient(
            TOKEN,
            session=session,
        )

        await client.close()

        assert not session.closed

    run_async(scenario())


def test_start_cancellation_closes_owned_session(monkeypatch):
    async def scenario():
        session = FakeSession([
            asyncio.CancelledError(),
        ])

        monkeypatch.setattr(
            "core.inline.bot_client.aiohttp.ClientSession",
            lambda timeout: session,
        )

        client = BotClient(TOKEN)

        async def handler(update):
            pass

        with pytest.raises(asyncio.CancelledError):
            await client.start(handler)

        assert session.closed
        assert client._session is None
        assert not client.is_running

    run_async(scenario())


def test_start_failure_closes_owned_session(monkeypatch):
    async def scenario():
        session = FakeSession([
            api_error(401),
        ])

        monkeypatch.setattr(
            "core.inline.bot_client.aiohttp.ClientSession",
            lambda timeout: session,
        )

        client = BotClient(TOKEN)

        async def handler(update):
            pass

        with pytest.raises(BotAPIError):
            await client.start(handler)

        assert session.closed
        assert client._session is None

    run_async(scenario())


def test_polling_processes_updates_and_advances_offset():
    async def scenario():
        client, session = make_client([
            api_success({"id": 123456789}),
            api_success([
                {
                    "update_id": 10,
                    "inline_query": {
                        "id": "inline-1",
                    },
                },
            ]),
        ])

        received = []

        async def handler(update):
            received.append(update)
            client._stop_event.set()

        await client.start(handler)

        task = client._polling_task
        await task

        assert len(received) == 1
        assert received[0]["update_id"] == 10
        assert client._polling_task.done()

        polling_call = session.calls[1]
        assert polling_call["json"]["timeout"] == 30

        await client.stop()

    run_async(scenario())


def test_polling_stops_on_webhook_conflict():
    async def scenario():
        client, session = make_client([
            api_success({"id": 123456789}),
            api_error(
                409,
                "Conflict: webhook is active",
            ),
        ])

        async def handler(update):
            pass

        await client.start(handler)

        task = client._polling_task
        await task

        assert task.done()
        assert len(session.calls) == 2
        assert not client.is_running

        await client.stop()

    run_async(scenario())


def test_polling_stops_on_unauthorized_error():
    async def scenario():
        client, session = make_client([
            api_success({"id": 123456789}),
            api_error(401, "Unauthorized"),
        ])

        async def handler(update):
            pass

        await client.start(handler)

        task = client._polling_task
        await task

        assert task.done()
        assert len(session.calls) == 2
        assert not client.is_running

        await client.stop()

    run_async(scenario())


def test_polling_retries_temporary_api_error():
    async def scenario():
        client, session = make_client([
            api_success({"id": 123456789}),
            api_error(500),
            api_success([
                {
                    "update_id": 20,
                    "message": {
                        "text": "test",
                    },
                },
            ]),
        ])

        async def no_wait(delay):
            pass

        client._wait_before_retry = no_wait

        received = []

        async def handler(update):
            received.append(update)
            client._stop_event.set()

        await client.start(handler)

        task = client._polling_task
        await task

        assert len(session.calls) == 3
        assert len(received) == 1
        assert received[0]["update_id"] == 20

        await client.stop()

    run_async(scenario())


def test_polling_uses_retry_after():
    async def scenario():
        client, _session = make_client([
            api_success({"id": 123456789}),
            api_error(
                429,
                parameters={"retry_after": 15},
            ),
            api_success([
                {
                    "update_id": 21,
                },
            ]),
        ])

        delays = []

        async def fake_wait(delay):
            delays.append(delay)

        client._wait_before_retry = fake_wait

        async def handler(update):
            client._stop_event.set()

        await client.start(handler)

        task = client._polling_task
        await task

        assert delays == [15]

        await client.stop()

    run_async(scenario())


def test_stop_is_idempotent():
    async def scenario():
        client, _ = make_client([
            api_success({"id": 123456789}),
        ])

        async def handler(update):
            pass

        await client.start(handler)

        await client.stop()
        await client.stop()

        assert not client.is_running

    run_async(scenario())


def test_client_can_restart_after_stop():
    async def scenario():
        client, session = make_client([
            api_success({"id": 123456789}),
            api_success({"id": 123456789}),
        ])

        async def handler(update):
            pass

        await client.start(handler)
        await client.stop()

        await client.start(handler)

        assert client.is_running
        assert len(session.calls) == 2

        await client.stop()

    run_async(scenario())


def test_polling_handler_error_does_not_crash_loop():
    async def scenario():
        client, _ = make_client([
            api_success({"id": 123456789}),
            api_success([
                {"update_id": 1},
                {"update_id": 2},
            ]),
        ])

        received = []

        async def handler(update):
            received.append(update)

            if update["update_id"] == 2:
                client._stop_event.set()
                return

            raise RuntimeError("handler error")

        await client.start(handler)

        task = client._polling_task
        await task

        assert [item["update_id"] for item in received] == [1, 2]

        await client.stop()

    run_async(scenario())


def test_polling_ignores_invalid_update_entries():
    async def scenario():
        client, _ = make_client([
            api_success({"id": 123456789}),
            api_success([
                None,
                "invalid",
                {"update_id": 1},
            ]),
        ])

        received = []

        async def handler(update):
            received.append(update)
            client._stop_event.set()

        await client.start(handler)

        task = client._polling_task
        await task

        assert len(received) == 1

        await client.stop()

    run_async(scenario())


def test_stop_cancels_active_polling_task():
    async def scenario():
        client, _ = make_client([
            api_success({"id": 123456789}),
        ])

        async def handler(update):
            pass

        await client.start(handler)

        task = client._polling_task

        await client.stop()

        assert task.cancelled()
        assert not client.is_running

    run_async(scenario())
