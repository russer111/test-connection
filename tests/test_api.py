from fastapi.testclient import TestClient

from bot.api import create_app


class FakeThorchainClient:
    async def get_pools(self, status: str = "available") -> list[dict[str, str]]:
        return [{"asset": "BTC.BTC", "status": status}]


def test_health_endpoint():
    client = TestClient(create_app(FakeThorchainClient()))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_system_status_is_read_only_by_default():
    client = TestClient(create_app(FakeThorchainClient()))
    response = client.get("/v1/system/status")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "read_only_paper"
    assert body["live_execution_enabled"] is False


def test_thorchain_pools_endpoint_uses_injected_provider():
    client = TestClient(create_app(FakeThorchainClient()))
    response = client.get("/v1/thorchain/pools?status=available")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "THORChain Midgard"
    assert body["count"] == 1
    assert body["data"][0]["asset"] == "BTC.BTC"


def test_portal_homepage_is_served():
    client = TestClient(create_app(FakeThorchainClient()))
    response = client.get("/")
    assert response.status_code == 200
    assert "THORCHAIN BTC ACCUMULATOR" in response.text
    assets = client.get("/assets/styles.css")
    assert assets.status_code == 200
