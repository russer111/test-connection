import httpx
import pytest

from bot.notifications import TelegramNotifier


@pytest.mark.asyncio
async def test_telegram_notifier_reports_success_without_logging_token(caplog):
    def handler(request):
        assert request.url.path.endswith("/sendMessage")
        assert request.read()
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    notifier = TelegramNotifier(
        token="test-secret-token",
        chat_id="12345",
        transport=httpx.MockTransport(handler),
    )
    assert await notifier.send("Test alert") is True
    assert "test-secret-token" not in caplog.text


@pytest.mark.asyncio
async def test_telegram_notifier_reports_api_rejection():
    notifier = TelegramNotifier(
        token="test-secret-token",
        chat_id="12345",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"ok": False, "description": "blocked"})
        ),
    )
    assert await notifier.send("Test alert") is False


@pytest.mark.asyncio
async def test_telegram_notifier_is_disabled_without_credentials():
    notifier = TelegramNotifier(token="", chat_id="")
    assert notifier.enabled is False
    assert await notifier.send("Test alert") is False
