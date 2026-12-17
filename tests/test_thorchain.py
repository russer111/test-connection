import httpx
import pytest

from bot.providers.thorchain import ThorchainClient


@pytest.mark.asyncio
async def test_thorchain_retries_transient_server_error():
    attempts = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, json=[{"asset": "BTC.BTC"}])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = ThorchainClient(client=http)
        pools = await client.get_pools()
    assert attempts == 2
    assert pools == [{"asset": "BTC.BTC"}]
