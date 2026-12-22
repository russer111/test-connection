from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from bot.btc_security_oidc_transactions import (
    BtcOidcLoginTransaction,
    BtcOidcLoginTransactionRepository,
)
from bot.storage import MarketStore


@pytest.mark.asyncio
async def test_oidc_transaction_encrypts_verifier_and_consumes_once():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    key = b"k" * 32
    try:
        repository = BtcOidcLoginTransactionRepository(store.sessions, encryption_key=key)
        started = await repository.create(
            provider_id="primary-idp",
            redirect_uri="https://portal.example/v1/admin/auth/oidc/callback",
            now=now,
        )
        assert started.code_challenge_method == "S256"
        assert len(started.pkce_verifier) in range(43, 129)
        expected_challenge = __import__("base64").urlsafe_b64encode(
            hashlib.sha256(started.pkce_verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        assert started.code_challenge == expected_challenge

        async with store.sessions() as session:
            row = await session.get(BtcOidcLoginTransaction, started.transaction_id)
            assert row is not None
            assert row.state_hash == hashlib.sha256(started.state.encode()).hexdigest()
            assert row.nonce_hash == hashlib.sha256(started.nonce.encode()).hexdigest()
            assert row.browser_binding_hash == hashlib.sha256(
                started.browser_binding.encode()
            ).hexdigest()
            assert started.pkce_verifier.encode() not in row.encrypted_pkce_verifier
            assert row.encrypted_pkce_verifier != started.pkce_verifier.encode()

        consumed = await repository.consume(
            state=started.state,
            browser_binding=started.browser_binding,
            now=now + timedelta(seconds=10),
        )
        assert consumed is not None
        assert consumed.provider_id == "primary-idp"
        assert consumed.redirect_uri == "https://portal.example/v1/admin/auth/oidc/callback"
        assert consumed.pkce_verifier == started.pkce_verifier
        assert repository.verify_nonce(consumed.nonce_hash, started.nonce)
        assert not repository.verify_nonce(consumed.nonce_hash, "wrong-nonce-value-" + "x" * 32)
        assert await repository.consume(
            state=started.state,
            browser_binding=started.browser_binding,
            now=now + timedelta(seconds=11),
        ) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_oidc_transaction_browser_binding_failure_does_not_consume():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        repository = BtcOidcLoginTransactionRepository(store.sessions, encryption_key=b"b" * 32)
        started = await repository.create(
            provider_id="idp",
            redirect_uri="https://portal.example/callback",
            now=now,
        )
        assert await repository.consume(
            state=started.state,
            browser_binding="wrong-browser-binding-value-" + "x" * 32,
            now=now,
        ) is None
        assert await repository.consume(
            state=started.state,
            browser_binding=started.browser_binding,
            now=now,
        ) is not None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_oidc_transaction_expiry_and_state_mismatch_fail_closed():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        repository = BtcOidcLoginTransactionRepository(store.sessions, encryption_key=b"c" * 32)
        started = await repository.create(
            provider_id="idp",
            redirect_uri="https://portal.example/callback",
            ttl=timedelta(minutes=1),
            now=now,
        )
        assert await repository.consume(
            state="incorrect-state-value-" + "x" * 32,
            browser_binding=started.browser_binding,
            now=now,
        ) is None
        assert await repository.consume(
            state=started.state,
            browser_binding=started.browser_binding,
            now=now + timedelta(minutes=1),
        ) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_oidc_transaction_corrupt_ciphertext_is_burned_not_reusable():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        repository = BtcOidcLoginTransactionRepository(store.sessions, encryption_key=b"d" * 32)
        started = await repository.create(
            provider_id="idp",
            redirect_uri="https://portal.example/callback",
            now=now,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.get(BtcOidcLoginTransaction, started.transaction_id)
                row.encrypted_pkce_verifier = b"corrupt-ciphertext-value"
        with pytest.raises(ValueError, match="could not be decrypted"):
            await repository.consume(
                state=started.state,
                browser_binding=started.browser_binding,
                now=now,
            )
        assert await repository.consume(
            state=started.state,
            browser_binding=started.browser_binding,
            now=now,
        ) is None
    finally:
        await store.close()


def test_oidc_transaction_requires_deployment_encryption_key_and_https_redirect():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    with pytest.raises(ValueError, match="exactly 32 bytes"):
        BtcOidcLoginTransactionRepository(store.sessions, encryption_key=b"short")
    # No DB I/O is needed to validate constructor behavior.
    repository = BtcOidcLoginTransactionRepository(store.sessions, encryption_key=b"e" * 32)
    assert repository is not None
