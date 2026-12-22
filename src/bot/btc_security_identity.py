"""Global BTC security identity resolution, independent of tenant membership.

The caller must pass issuer and subject only after a trusted OIDC adapter has
validated the ID token. This resolver performs exact binding lookup and never
auto-provisions or links identities.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.identity import ExternalIdentity, PortalUser


@dataclass(frozen=True, slots=True)
class VerifiedBtcSecurityPrincipal:
    """An existing active internal principal bound to one exact OIDC identity."""

    principal_id: str
    issuer: str
    subject: str


class BtcSecurityIdentityResolver:
    """Resolve a verified OIDC issuer/subject pair to an active global principal."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def resolve(
        self, *, verified_issuer: str, verified_subject: str
    ) -> VerifiedBtcSecurityPrincipal | None:
        # Do not normalize issuer or subject: OIDC identity matching is exact.
        if (
            not isinstance(verified_issuer, str)
            or not verified_issuer
            or verified_issuer != verified_issuer.strip()
            or len(verified_issuer) > 512
            or not isinstance(verified_subject, str)
            or not verified_subject
            or verified_subject != verified_subject.strip()
            or len(verified_subject) > 255
        ):
            return None

        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(
                        PortalUser.id,
                        ExternalIdentity.issuer,
                        ExternalIdentity.subject,
                    )
                    .join(
                        ExternalIdentity,
                        ExternalIdentity.user_id == PortalUser.id,
                    )
                    .where(
                        ExternalIdentity.issuer == verified_issuer,
                        ExternalIdentity.subject == verified_subject,
                        PortalUser.status == "active",
                    )
                )
            ).one_or_none()

        if row is None:
            return None
        return VerifiedBtcSecurityPrincipal(
            principal_id=row[0],
            issuer=row[1],
            subject=row[2],
        )
