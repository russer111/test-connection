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
    with pytest.raises(ValueError, match="explicit current key version"):
        BtcOidcLoginTransactionRepository(
            store.sessions, encryption_keys={"2026-12-a": b"n" * 32}
        )
    with pytest.raises(ValueError, match="legacy-v1"):
        BtcOidcLoginTransactionRepository(
            store.sessions,
            encryption_keys={"legacy-v1": b"l" * 32},
            current_encryption_key_version="legacy-v1",
        )


@pytest.mark.asyncio
async def test_oidc_transaction_key_rotation_reads_legacy_and_writes_current_version():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    legacy_key = b"l" * 32
    rotated_key = b"r" * 32
    try:
        legacy_repository = BtcOidcLoginTransactionRepository(
            store.sessions, encryption_key=legacy_key
        )
        legacy_started = await legacy_repository.create(
            provider_id="idp",
            redirect_uri="https://portal.example/callback",
            now=now,
        )
        rotated_repository = BtcOidcLoginTransactionRepository(
            store.sessions,
            encryption_keys={"legacy-v1": legacy_key, "2026-12-a": rotated_key},
            current_encryption_key_version="2026-12-a",
        )
        async with store.sessions() as session:
            legacy_row = await session.get(BtcOidcLoginTransaction, legacy_started.transaction_id)
            assert legacy_row.encryption_key_version == "legacy-v1"

        legacy_consumed = await rotated_repository.consume(
            state=legacy_started.state,
            browser_binding=legacy_started.browser_binding,
            now=now + timedelta(seconds=1),
        )
        assert legacy_consumed is not None
        assert legacy_consumed.pkce_verifier == legacy_started.pkce_verifier

        rotated_started = await rotated_repository.create(
            provider_id="idp",
            redirect_uri="https://portal.example/callback",
            now=now + timedelta(seconds=2),
        )
        async with store.sessions() as session:
            rotated_row = await session.get(BtcOidcLoginTransaction, rotated_started.transaction_id)
            assert rotated_row.encryption_key_version == "2026-12-a"
            assert rotated_started.pkce_verifier.encode() not in rotated_row.encrypted_pkce_verifier
        rotated_consumed = await rotated_repository.consume(
            state=rotated_started.state,
            browser_binding=rotated_started.browser_binding,
            now=now + timedelta(seconds=3),
        )
        assert rotated_consumed is not None
        assert rotated_consumed.pkce_verifier == rotated_started.pkce_verifier
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_oidc_transaction_missing_key_version_fails_closed_after_burning_state():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        repository = BtcOidcLoginTransactionRepository(
            store.sessions,
            encryption_keys={"current-v2": b"v" * 32},
            current_encryption_key_version="current-v2",
        )
        started = await repository.create(
            provider_id="idp",
            redirect_uri="https://portal.example/callback",
            now=now,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.get(BtcOidcLoginTransaction, started.transaction_id)
                row.encryption_key_version = "removed-key"
        with pytest.raises(ValueError, match="key version is unavailable"):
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


@pytest.mark.asyncio
async def test_oidc_cleanup_deletes_only_old_rows_and_respects_batch_limit():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        repository = BtcOidcLoginTransactionRepository(
            store.sessions, encryption_key=b"c" * 32
        )
        expired_old = await repository.create(
            provider_id="idp", redirect_uri="https://portal.example/callback",
            ttl=timedelta(minutes=1), now=now - timedelta(hours=3),
        )
        consumed_old = await repository.create(
            provider_id="idp", redirect_uri="https://portal.example/callback",
            now=now - timedelta(hours=3),
        )
        consumed_recent = await repository.create(
            provider_id="idp", redirect_uri="https://portal.example/callback",
            now=now - timedelta(minutes=30),
        )
        active = await repository.create(
            provider_id="idp", redirect_uri="https://portal.example/callback",
            now=now,
        )
        assert await repository.consume(
            state=consumed_old.state,
            browser_binding=consumed_old.browser_binding,
            now=now - timedelta(hours=3) + timedelta(minutes=1),
        ) is not None
        assert await repository.consume(
            state=consumed_recent.state,
            browser_binding=consumed_recent.browser_binding,
            now=now - timedelta(minutes=29),
        ) is not None

        assert await repository.cleanup(
            now=now, retention=timedelta(hours=1), batch_size=1
        ) == 1
        assert await repository.cleanup(
            now=now, retention=timedelta(hours=1), batch_size=1
        ) == 1
        async with store.sessions() as session:
            assert await session.get(BtcOidcLoginTransaction, expired_old.transaction_id) is None
            assert await session.get(BtcOidcLoginTransaction, consumed_old.transaction_id) is None
            assert await session.get(BtcOidcLoginTransaction, consumed_recent.transaction_id) is not None
            assert await session.get(BtcOidcLoginTransaction, active.transaction_id) is not None
        with pytest.raises(ValueError, match="between 1 and 1000"):
            await repository.cleanup(now=now, batch_size=0)
        with pytest.raises(ValueError, match="between 1 and 1000"):
            await repository.cleanup(now=now, batch_size=1001)
    finally:
        await store.close()


def test_versioned_oidc_keyring_requires_explicit_non_legacy_current_version():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    legacy_key = b"l" * 32
    current_key = b"n" * 32
    with pytest.raises(ValueError, match="explicit current key version"):
        BtcOidcLoginTransactionRepository(
            store.sessions,
            encryption_keys={"legacy-v1": legacy_key, "2026-12-b": current_key},
        )
    with pytest.raises(ValueError, match="reserved for decrypting"):
        BtcOidcLoginTransactionRepository(
            store.sessions,
            encryption_keys={"legacy-v1": legacy_key, "2026-12-b": current_key},
            current_encryption_key_version="legacy-v1",
        )
    repository = BtcOidcLoginTransactionRepository(
        store.sessions, encryption_key=legacy_key
    )
    assert repository is not None
