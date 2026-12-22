"""Single-use, browser-bound OIDC login transactions for BTC administration.

This repository stores transaction state only. It does not perform OIDC discovery,
authorization redirects, token exchange, ID-token validation, or create sessions.
PKCE encryption keys are injected from a deployment KMS/secret manager; key material
must never be stored in this database or repository.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Mapping
from urllib.parse import urlsplit
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import DateTime, LargeBinary, String, UniqueConstraint, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from bot.storage import Base


_PROVIDER_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_KEY_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
_LEGACY_KEY_VERSION = "legacy-v1"


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _valid_https_redirect_uri(value: str) -> bool:
    if not isinstance(value, str) or not value or len(value) > 2048:
        return False
    try:
        parsed = urlsplit(value)
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and not parsed.fragment
        )
    except ValueError:
        return False


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


class BtcOidcLoginTransaction(Base):
    __tablename__ = "btc_oidc_login_transactions"
    __table_args__ = (
        UniqueConstraint("state_hash", name="uq_btc_oidc_login_state_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    browser_binding_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(String(2048), nullable=False)
    encrypted_pkce_verifier: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    encryption_key_version: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@dataclass(frozen=True, slots=True)
class BtcOidcLoginStart:
    transaction_id: str
    state: str = field(repr=False)
    nonce: str = field(repr=False)
    pkce_verifier: str = field(repr=False)
    browser_binding: str = field(repr=False)
    code_challenge: str
    code_challenge_method: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class BtcOidcLoginConsumed:
    transaction_id: str
    provider_id: str
    redirect_uri: str
    nonce_hash: str
    pkce_verifier: str = field(repr=False)
    created_at: datetime
    expires_at: datetime


class BtcOidcLoginTransactionRepository:
    """Create and atomically consume short-lived OIDC login transactions."""

    MAX_TTL = timedelta(minutes=10)
    DEFAULT_TTL = timedelta(minutes=5)
    MAX_CLEANUP_BATCH = 1000

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        *,
        encryption_key: bytes | None = None,
        encryption_keys: Mapping[str, bytes] | None = None,
        current_encryption_key_version: str | None = None,
    ) -> None:
        # encryption_key is a compatibility path for existing callers. Deployments
        # performing rotation should inject a versioned keyring and current version.
        versioned_keyring = encryption_keys is not None
        keys = dict(encryption_keys or {})
        if versioned_keyring and current_encryption_key_version is None:
            raise ValueError("versioned OIDC keyrings require an explicit current key version")
        if encryption_key is not None:
            if _LEGACY_KEY_VERSION in keys and keys[_LEGACY_KEY_VERSION] != encryption_key:
                raise ValueError("conflicting legacy OIDC encryption keys")
            keys[_LEGACY_KEY_VERSION] = encryption_key
        if not keys:
            raise ValueError("at least one OIDC transaction encryption key is required")
        for version, key in keys.items():
            if not isinstance(version, str) or not _KEY_VERSION.fullmatch(version):
                raise ValueError("OIDC encryption key versions must be valid identifiers")
            if not isinstance(key, bytes) or len(key) != 32:
                raise ValueError("each OIDC transaction encryption key must be exactly 32 bytes")
        current = current_encryption_key_version or _LEGACY_KEY_VERSION
        if current not in keys:
            raise ValueError("current OIDC encryption key version is not present in keyring")
        if versioned_keyring and current == _LEGACY_KEY_VERSION:
            raise ValueError("legacy-v1 is reserved for decrypting existing ciphertext, not new writes")
        self._sessions = sessions
        self._aead_by_version = {version: AESGCM(key) for version, key in keys.items()}
        self._current_key_version = current

    @staticmethod
    def _associated_data(
        transaction_id: str, provider_id: str, redirect_uri: str, key_version: str
    ) -> bytes:
        if key_version == _LEGACY_KEY_VERSION:
            value = "btc-oidc-pkce-v1\0" + transaction_id + "\0" + provider_id + "\0" + redirect_uri
        else:
            value = (
                "btc-oidc-pkce-v2\0" + key_version + "\0" + transaction_id
                + "\0" + provider_id + "\0" + redirect_uri
            )
        return value.encode("utf-8")

    async def create(
        self,
        *,
        provider_id: str,
        redirect_uri: str,
        ttl: timedelta = DEFAULT_TTL,
        now: datetime | None = None,
    ) -> BtcOidcLoginStart:
        timestamp = _aware(now or _now(), "OIDC transaction creation time")
        if not isinstance(provider_id, str) or not _PROVIDER_ID.fullmatch(provider_id):
            raise ValueError("OIDC provider_id must be a configured identifier")
        if not _valid_https_redirect_uri(redirect_uri):
            raise ValueError(
                "OIDC redirect_uri must be a syntactically valid HTTPS callback URI; "
                "the trusted provider adapter must enforce the exact configured allowlist"
            )
        if ttl < timedelta(minutes=1) or ttl > self.MAX_TTL:
            raise ValueError("OIDC transaction lifetime must be between 1 and 10 minutes")

        transaction_id = str(uuid4())
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        browser_binding = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        expires_at = timestamp + ttl
        key_version = self._current_key_version
        encryption_nonce = secrets.token_bytes(12)
        encrypted_verifier = encryption_nonce + self._aead_by_version[key_version].encrypt(
            encryption_nonce,
            verifier.encode("ascii"),
            self._associated_data(transaction_id, provider_id, redirect_uri, key_version),
        )

        async with self._sessions() as session:
            async with session.begin():
                session.add(BtcOidcLoginTransaction(
                    id=transaction_id,
                    state_hash=_digest(state),
                    nonce_hash=_digest(nonce),
                    browser_binding_hash=_digest(browser_binding),
                    provider_id=provider_id,
                    redirect_uri=redirect_uri,
                    encrypted_pkce_verifier=encrypted_verifier,
                    encryption_key_version=key_version,
                    created_at=timestamp,
                    expires_at=expires_at,
                ))

        return BtcOidcLoginStart(
            transaction_id=transaction_id,
            state=state,
            nonce=nonce,
            pkce_verifier=verifier,
            browser_binding=browser_binding,
            code_challenge=challenge,
            code_challenge_method="S256",
            expires_at=expires_at,
        )

    async def consume(
        self,
        *,
        state: str,
        browser_binding: str,
        now: datetime | None = None,
    ) -> BtcOidcLoginConsumed | None:
        """Atomically burn a matching OIDC transaction before token exchange."""
        if (
            not isinstance(state, str) or not 32 <= len(state) <= 256
            or not isinstance(browser_binding, str)
            or not 32 <= len(browser_binding) <= 256
        ):
            return None
        timestamp = _aware(now or _now(), "OIDC transaction consumption time")

        async with self._sessions() as session:
            async with session.begin():
                result = await session.execute(
                    update(BtcOidcLoginTransaction)
                    .where(
                        BtcOidcLoginTransaction.state_hash == _digest(state),
                        BtcOidcLoginTransaction.browser_binding_hash == _digest(browser_binding),
                        BtcOidcLoginTransaction.consumed_at.is_(None),
                        BtcOidcLoginTransaction.expires_at > timestamp,
                    )
                    .values(consumed_at=timestamp)
                    .returning(
                        BtcOidcLoginTransaction.id,
                        BtcOidcLoginTransaction.nonce_hash,
                        BtcOidcLoginTransaction.provider_id,
                        BtcOidcLoginTransaction.redirect_uri,
                        BtcOidcLoginTransaction.encrypted_pkce_verifier,
                        BtcOidcLoginTransaction.encryption_key_version,
                        BtcOidcLoginTransaction.created_at,
                        BtcOidcLoginTransaction.expires_at,
                    )
                )
                row = result.one_or_none()

        if row is None:
            return None
        encrypted, key_version = row[4], row[5]
        aead = self._aead_by_version.get(key_version)
        if aead is None:
            raise ValueError("OIDC PKCE encryption key version is unavailable")
        if not isinstance(encrypted, bytes) or len(encrypted) < 13:
            raise ValueError("OIDC PKCE verifier ciphertext is malformed")
        try:
            verifier_bytes = aead.decrypt(
                encrypted[:12], encrypted[12:],
                self._associated_data(row[0], row[2], row[3], key_version),
            )
            verifier = verifier_bytes.decode("ascii")
        except Exception as exc:
            raise ValueError("OIDC PKCE verifier could not be decrypted") from exc
        if not 43 <= len(verifier) <= 128:
            raise ValueError("decrypted OIDC PKCE verifier has an invalid length")
        return BtcOidcLoginConsumed(
            transaction_id=row[0],
            provider_id=row[2],
            redirect_uri=row[3],
            nonce_hash=row[1],
            pkce_verifier=verifier,
            created_at=row[6],
            expires_at=row[7],
        )

    async def cleanup(
        self,
        *,
        now: datetime | None = None,
        retention: timedelta = timedelta(hours=1),
        batch_size: int = 100,
    ) -> int:
        """Delete a bounded batch of old consumed or expired transactions."""
        timestamp = _aware(now or _now(), "OIDC transaction cleanup time")
        if retention < timedelta(0) or retention > timedelta(days=30):
            raise ValueError("OIDC cleanup retention must be between 0 and 30 days")
        if isinstance(batch_size, bool) or not isinstance(batch_size, int):
            raise ValueError("OIDC cleanup batch_size must be an integer")
        if not 1 <= batch_size <= self.MAX_CLEANUP_BATCH:
            raise ValueError("OIDC cleanup batch_size must be between 1 and 1000")
        cutoff = timestamp - retention

        async with self._sessions() as session:
            async with session.begin():
                candidates = (
                    select(BtcOidcLoginTransaction.id)
                    .where(or_(
                        BtcOidcLoginTransaction.expires_at <= cutoff,
                        BtcOidcLoginTransaction.consumed_at <= cutoff,
                    ))
                    .order_by(BtcOidcLoginTransaction.expires_at.asc())
                    .limit(batch_size)
                    .with_for_update(skip_locked=True)
                )
                result = await session.execute(
                    delete(BtcOidcLoginTransaction)
                    .where(BtcOidcLoginTransaction.id.in_(candidates))
                )
                return max(result.rowcount or 0, 0)

    @staticmethod
    def verify_nonce(expected_nonce_hash: str, id_token_nonce: str) -> bool:
        if (
            not isinstance(expected_nonce_hash, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_nonce_hash)
            or not isinstance(id_token_nonce, str)
            or not 32 <= len(id_token_nonce) <= 256
        ):
            return False
        return hmac.compare_digest(_digest(id_token_nonce), expected_nonce_hash)
