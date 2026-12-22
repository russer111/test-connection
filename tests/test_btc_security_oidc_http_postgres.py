from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.btc_security_identity import BtcSecurityIdentityResolver
from bot.btc_security_oidc_http import (
    BtcOidcHttpDependencies,
    create_btc_oidc_http_router,
)
from bot.btc_security_oidc_http_config import BtcOidcHttpDeploymentPolicy
from bot.btc_security_oidc_login import BtcOidcAssurancePolicy
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginTransactionRepository
from bot.btc_security_oidc_validation import VerifiedBtcOidcIdToken
from bot.btc_security_sessions import BtcAdminSessionRepository
from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.identity import ExternalIdentity, PortalUser


ISSUER = "https://login.example.test"
ORIGIN = "https://portal.example.test"
CALLBACK = ORIGIN + "/v1/admin/auth/oidc/callback"
DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@asynccontextmanager
async def _postgres_security_schema():
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not configured")

    url = DATABASE_URL
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    schema = "btc_oidc_it_" + uuid4().hex
    admin_engine = create_async_engine(url, pool_pre_ping=True)
    scoped_engine = None
    try:
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))

        scoped_engine = create_async_engine(
            url,
            pool_pre_ping=True,
            connect_args={"server_settings": {"search_path": schema}},
        )
        async with scoped_engine.begin() as connection:
            await connection.run_sync(PortalUser.__table__.create)
            await connection.run_sync(ExternalIdentity.__table__.create)
            await connection.run_sync(
                __import__(
                    "bot.btc_security_oidc_transactions",
                    fromlist=["BtcOidcLoginTransaction"],
                ).BtcOidcLoginTransaction.__table__.create
            )
            await connection.run_sync(
                __import__(
                    "bot.btc_security_sessions",
                    fromlist=["BtcAdminSession"],
                ).BtcAdminSession.__table__.create
            )
        yield async_sessionmaker(scoped_engine, expire_on_commit=False)
    finally:
        if scoped_engine is not None:
            await scoped_engine.dispose()
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await admin_engine.dispose()


def _provider() -> BtcOidcProviderConfig:
    return BtcOidcProviderConfig(
        provider_id="test-provider",
        issuer=ISSUER,
        client_id="btc-admin-client",
        callback_uris=(CALLBACK,),
        jwks_policy=BtcOidcJwksPolicy(
            jwks_uri=ISSUER + "/.well-known/jwks.json",
            allowed_hosts=("login.example.test",),
            allowed_algorithms=("RS256",),
        ),
        authorization_uri=ISSUER + "/authorize",
        authorization_endpoint_allowed_hosts=("login.example.test",),
    )


class _FakeCodeExchanger:
    provider_id = "test-provider"

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []

    async def exchange_code(self, *, code: str, redirect_uri: str, code_verifier: str) -> str:
        self.calls.append({
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
        })
        return "fake-id-token"


class _FakeIdTokenVerifier:
    def __init__(
        self,
        provider: BtcOidcProviderConfig,
        transactions: BtcOidcLoginTransactionRepository,
        nonce: str,
    ) -> None:
        self.provider = provider
        self.transactions = transactions
        self.nonce = nonce

    async def verify(self, token: str, *, expected_nonce_hash: str) -> VerifiedBtcOidcIdToken:
        if token != "fake-id-token" or not self.transactions.verify_nonce(
            expected_nonce_hash, self.nonce
        ):
            raise ValueError("fake ID token nonce mismatch")
        now = datetime.now(UTC)
        return VerifiedBtcOidcIdToken(
            issuer=ISSUER,
            subject="preprovisioned-admin-subject",
            audiences=("btc-admin-client",),
            issued_at=now - timedelta(seconds=10),
            expires_at=now + timedelta(minutes=5),
            auth_time=now - timedelta(seconds=30),
            authorized_party=None,
            acr="urn:example:phishing-resistant",
            amr=("webauthn",),
        )


async def _provision_identity(sessions: async_sessionmaker, *, user_id: str) -> None:
    async with sessions() as session:
        async with session.begin():
            session.add(PortalUser(id=user_id, status="active"))
            session.add(ExternalIdentity(
                id=str(uuid4()),
                user_id=user_id,
                issuer=ISSUER,
                subject="preprovisioned-admin-subject",
            ))


def _app(dependencies: BtcOidcHttpDependencies) -> FastAPI:
    app = FastAPI()

    @app.middleware("http")
    async def trusted_test_proxy(request, call_next):
        request.scope["client"] = ("127.0.0.1", 54321)
        return await call_next(request)

    app.include_router(create_btc_oidc_http_router(dependencies))
    return app


@pytest.mark.asyncio
async def test_postgres_oidc_transaction_consumption_is_atomic_under_concurrency():
    async with _postgres_security_schema() as sessions:
        repository = BtcOidcLoginTransactionRepository(
            sessions, encryption_key=b"p" * 32
        )
        started = await repository.create(
            provider_id="test-provider",
            redirect_uri=CALLBACK,
        )

        results = await asyncio.gather(*(
            repository.consume(
                state=started.state,
                browser_binding=started.browser_binding,
            )
            for _ in range(8)
        ))

        assert sum(result is not None for result in results) == 1
        winner = next(result for result in results if result is not None)
        assert winner.pkce_verifier == started.pkce_verifier
        assert winner.redirect_uri == CALLBACK


@pytest.mark.asyncio
async def test_postgres_oidc_http_callback_uses_real_repositories_and_revokes_session():
    async with _postgres_security_schema() as sessions:
        user_id = str(uuid4())
        await _provision_identity(sessions, user_id=user_id)

        transactions = BtcOidcLoginTransactionRepository(
            sessions, encryption_key=b"q" * 32
        )
        started = await transactions.create(
            provider_id="test-provider",
            redirect_uri=CALLBACK,
        )
        provider = _provider()
        exchanger = _FakeCodeExchanger()
        admin_sessions = BtcAdminSessionRepository(sessions)
        dependencies = BtcOidcHttpDependencies(
            deployment=BtcOidcHttpDeploymentPolicy(
                enabled=True,
                public_origin=ORIGIN,
                allowed_origins=(ORIGIN,),
                trusted_proxy_networks=("127.0.0.1/32",),
            ),
            provider=provider,
            assurance=BtcOidcAssurancePolicy(
                provider_id="test-provider",
                accepted_acr_values=("urn:example:phishing-resistant",),
                required_amr_values=("webauthn",),
            ),
            transactions=transactions,
            exchanger=exchanger,
            verifier=_FakeIdTokenVerifier(provider, transactions, started.nonce),
            identities=BtcSecurityIdentityResolver(sessions),
            admin_sessions=admin_sessions,
        )

        with TestClient(_app(dependencies), base_url=ORIGIN) as client:
            client.cookies.set(
                "btc_admin_oidc_binding",
                started.browser_binding,
                domain="portal.example.test",
                path="/v1/admin/auth/oidc/callback",
            )
            query = urlencode({
                "state": started.state,
                "code": "single-use-authorization-code",
                "iss": ISSUER,
            })
            callback = client.get(
                "/v1/admin/auth/oidc/callback?" + query,
                follow_redirects=False,
            )

            assert callback.status_code == 303
            assert callback.headers["location"] == "/"
            assert len(exchanger.calls) == 1
            assert exchanger.calls[0]["redirect_uri"] == CALLBACK
            assert exchanger.calls[0]["code_verifier"] == started.pkce_verifier

            session_token = client.cookies.get("btc_admin_session")
            csrf_token = client.cookies.get("btc_admin_csrf")
            assert session_token and csrf_token
            resolved = await admin_sessions.resolve_session(session_token)
            assert resolved is not None
            assert resolved.principal_id == user_id
            assert resolved.issuer == ISSUER

            # Replaying the same callback cannot exchange the code or mint another session.
            client.cookies.set(
                "btc_admin_oidc_binding",
                started.browser_binding,
                domain="portal.example.test",
                path="/v1/admin/auth/oidc/callback",
            )
            replay = client.get(
                "/v1/admin/auth/oidc/callback?" + query,
                follow_redirects=False,
            )
            assert replay.status_code == 400
            assert len(exchanger.calls) == 1

            logout = client.post(
                "/v1/admin/auth/logout",
                headers={"Origin": ORIGIN, "X-CSRF-Token": csrf_token},
            )
            assert logout.status_code == 204
            assert await admin_sessions.resolve_session(session_token) is None


@pytest.mark.asyncio
async def test_postgres_admin_session_revocation_is_single_winner():
    async with _postgres_security_schema() as sessions:
        user_id = str(uuid4())
        await _provision_identity(sessions, user_id=user_id)
        principal = await BtcSecurityIdentityResolver(sessions).resolve(
            verified_issuer=ISSUER,
            verified_subject="preprovisioned-admin-subject",
        )
        assert principal is not None
        repository = BtcAdminSessionRepository(sessions)
        now = datetime.now(UTC)
        credentials = await repository.create_session(
            principal,
            auth_time=now - timedelta(seconds=20),
            acr="urn:example:phishing-resistant",
            amr=("webauthn",),
            now=now,
        )

        results = await asyncio.gather(*(
            repository.revoke_session(credentials.session_token, now=now)
            for _ in range(8)
        ))

        assert sum(results) == 1
        assert await repository.resolve_session(credentials.session_token, now=now) is None
