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


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "amount",
    [True, False, 0, -1, 1.5, "100"],
)
async def test_thorchain_quote_rejects_non_integer_or_non_positive_amount(amount):
    client = ThorchainClient()
    with pytest.raises(ValueError, match="amount_base_units"):
        await client.quote_swap("BTC.BTC", "ETH.ETH", amount, "destination")


@pytest.mark.asyncio
async def test_thorchain_quote_rejects_invalid_streaming_parameters():
    client = ThorchainClient()
    with pytest.raises(ValueError, match="streaming_interval"):
        await client.quote_swap(
            "BTC.BTC", "ETH.ETH", 100_000_000, "destination",
            streaming_interval=0,
        )
    with pytest.raises(ValueError, match="streaming_quantity"):
        await client.quote_swap(
            "BTC.BTC", "ETH.ETH", 100_000_000, "destination",
            streaming_quantity=-1,
        )


@pytest.mark.asyncio
async def test_thorchain_read_only_quote_can_omit_destination():
    seen: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"expected_amount_out": "123"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = ThorchainClient(client=http)
        result = await client.quote_swap("BTC.BTC", "ETH.ETH", 100_000_000)

    assert result["expected_amount_out"] == "123"
    assert len(seen) == 1
    assert "destination" not in dict(seen[0].url.params)


@pytest.mark.asyncio
async def test_thorchain_quote_rejects_blank_optional_destination():
    client = ThorchainClient()
    with pytest.raises(ValueError, match="destination"):
        await client.quote_swap("BTC.BTC", "ETH.ETH", 100_000_000, "  ")
