"""Minimal read-only FastAPI surface for the portal foundation."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from bot.providers.thorchain import ThorchainClient


def create_app(thorchain_client: ThorchainClient | None = None) -> FastAPI:
    """Create the API app; inject a client in tests to avoid network access."""
    client = thorchain_client or ThorchainClient()
    app = FastAPI(
        title="THORCHAIN BTC ACCUMULATOR API",
        version="0.1.0",
        description="Read-only market data API. Live execution is not implemented.",
    )

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/system/status", tags=["system"])
    async def system_status() -> dict[str, Any]:
        return {
            "application": "thorchain-btc-accumulator",
            "mode": "read_only_paper",
            "live_execution_enabled": False,
            "providers": {
                "thorchain": {
                    "mode": "read_only",
                    "health": "not_checked",
                    "note": "Provider health is checked when a data endpoint is requested.",
                }
            },
        }

    @app.get("/v1/thorchain/pools", tags=["thorchain"])
    async def thorchain_pools(
        status: str = Query(default="available", min_length=1, max_length=32),
    ) -> dict[str, Any]:
        try:
            pools = await client.get_pools(status=status)
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="THORChain data provider is temporarily unavailable.",
            ) from exc
        return {
            "source": "THORChain Midgard",
            "status_filter": status,
            "count": len(pools),
            "data": pools,
        }

    static_dir = Path(__file__).parent / "static"
    if static_dir.is_dir():
        @app.get("/", include_in_schema=False)
        async def portal_home() -> FileResponse:
            return FileResponse(static_dir / "index.html")

        app.mount("/assets", StaticFiles(directory=static_dir), name="portal-assets")

    return app


app = create_app()
