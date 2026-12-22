"""Pinned, bounded HTTPS transport for an operator-configured OIDC JWKS endpoint.

This module deliberately accepts one immutable JWKS policy and never accepts a
caller-controlled destination. DNS is resolved once per fresh connection; every
answer is validated and the validated numeric addresses are returned directly
to aiohttp, while the request URL retains the configured hostname for Host,
SNI, and certificate verification.
"""
from __future__ import annotations

import asyncio
import ipaddress
import math
import socket
import ssl
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from bot.btc_security_jwks import BtcOidcJwksError, BtcOidcJwksPolicy


class BtcOidcJwksTransportError(RuntimeError):
    """Raised when the configured JWKS endpoint cannot be fetched safely."""


GetAddrInfo = Callable[[str, int], Awaitable[list[tuple[Any, ...]]]]


async def _system_getaddrinfo(host: str, port: int) -> list[tuple[Any, ...]]:
    return await asyncio.get_running_loop().getaddrinfo(
        host, port, type=socket.SOCK_STREAM
    )


class BtcOidcPinnedResolver(aiohttp.abc.AbstractResolver):
    """Resolve one configured hostname and pin only globally routable answers."""

    def __init__(
        self,
        *,
        hostname: str,
        getaddrinfo: GetAddrInfo = _system_getaddrinfo,
        max_addresses: int = 16,
        dns_timeout_seconds: float = 3.0,
    ) -> None:
        if not isinstance(hostname, str) or not hostname:
            raise ValueError("JWKS resolver hostname is invalid")
        if not callable(getaddrinfo):
            raise ValueError("JWKS resolver callback must be callable")
        if (
            isinstance(max_addresses, bool)
            or not isinstance(max_addresses, int)
            or not 1 <= max_addresses <= 32
        ):
            raise ValueError("JWKS DNS answer limit is invalid")
        if (
            isinstance(dns_timeout_seconds, bool)
            or not isinstance(dns_timeout_seconds, (int, float))
            or not math.isfinite(dns_timeout_seconds)
            or dns_timeout_seconds <= 0
            or dns_timeout_seconds > 30
        ):
            raise ValueError("JWKS DNS timeout must be positive and at most 30 seconds")
        self._hostname = hostname.lower()
        self._getaddrinfo = getaddrinfo
        self._max_addresses = max_addresses
        self._dns_timeout_seconds = float(dns_timeout_seconds)

    async def resolve(
        self, host: str, port: int = 0, family: int = socket.AF_UNSPEC
    ) -> list[dict[str, Any]]:
        if not isinstance(host, str) or host.lower() != self._hostname:
            raise OSError("JWKS resolver received an unexpected hostname")
        if isinstance(port, bool) or not isinstance(port, int) or port != 443:
            raise OSError("JWKS resolver received an unexpected port")
        if family not in (socket.AF_UNSPEC, socket.AF_INET, socket.AF_INET6):
            raise OSError("JWKS resolver received an unsupported address family")
        try:
            answers = await asyncio.wait_for(
                self._getaddrinfo(self._hostname, port),
                timeout=self._dns_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise OSError("JWKS DNS resolution timed out") from exc
        except Exception as exc:
            raise OSError("JWKS DNS resolution failed") from exc
        if not isinstance(answers, list) or not answers or len(answers) > self._max_addresses:
            raise OSError("JWKS DNS answer set is empty or exceeds its limit")

        resolved: list[dict[str, Any]] = []
        seen: set[tuple[int, str]] = set()
        for answer in answers:
            if not isinstance(answer, tuple) or len(answer) != 5:
                raise OSError("JWKS DNS answer has an invalid shape")
            answer_family, socktype, proto, _canonname, sockaddr = answer
            if answer_family not in (socket.AF_INET, socket.AF_INET6):
                raise OSError("JWKS DNS answer has an unsupported address family")
            if socktype not in (0, socket.SOCK_STREAM):
                raise OSError("JWKS DNS answer has an unsupported socket type")
            if proto not in (0, socket.IPPROTO_TCP):
                raise OSError("JWKS DNS answer has an unsupported transport protocol")
            if not isinstance(sockaddr, tuple) or not sockaddr:
                raise OSError("JWKS DNS answer has an invalid socket address")
            raw_ip = sockaddr[0]
            if (
                not isinstance(raw_ip, str)
                or "%"
                in raw_ip
                or (answer_family == socket.AF_INET6 and len(sockaddr) > 3 and sockaddr[3] != 0)
            ):
                raise OSError("JWKS DNS answer contains a scoped or malformed address")
            try:
                address = ipaddress.ip_address(raw_ip)
            except ValueError as exc:
                raise OSError("JWKS DNS answer contains a malformed IP address") from exc
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
                raise OSError("JWKS DNS answer contains an IPv4-mapped IPv6 address")
            special_purpose_networks = (
                (
                    ipaddress.ip_network("192.0.0.0/24"),
                    ipaddress.ip_network("192.88.99.0/24"),
                )
                if address.version == 4
                else (ipaddress.ip_network("2001::/23"),)
            )
            if (
                not address.is_global
                or address.is_private
                or address.is_loopback
                or address.is_link_local
                or address.is_multicast
                or address.is_reserved
                or address.is_unspecified
                or any(address in network for network in special_purpose_networks)
            ):
                raise OSError("JWKS DNS answer contains a non-public or special-purpose IP address")
            expected_family = socket.AF_INET if address.version == 4 else socket.AF_INET6
            if answer_family != expected_family:
                raise OSError("JWKS DNS answer family does not match its IP address")
            key = (answer_family, str(address))
            if key in seen:
                continue
            seen.add(key)
            resolved.append(
                {
                    "hostname": self._hostname,
                    "host": str(address),
                    "port": port,
                    "family": answer_family,
                    "proto": socket.IPPROTO_TCP if proto in (0, None) else proto,
                    "flags": 0,
                }
            )
        if family != socket.AF_UNSPEC:
            resolved = [item for item in resolved if item["family"] == family]
        if not resolved:
            raise OSError("JWKS DNS answer set contains no usable addresses for requested family")
        return resolved

    async def close(self) -> None:
        return None


class BtcOidcJwksHttpsTransport:
    """Fetch bounded JWKS bytes from exactly one configured HTTPS URI."""

    def __init__(
        self,
        *,
        policy: BtcOidcJwksPolicy,
        timeout_total_seconds: float = 10.0,
        timeout_connect_seconds: float = 3.0,
        timeout_sock_connect_seconds: float = 3.0,
        timeout_sock_read_seconds: float = 5.0,
        timeout_dns_seconds: float = 3.0,
    ) -> None:
        self._policy = policy
        self._uri = policy.jwks_uri
        parsed = urlsplit(self._uri)
        self._hostname = parsed.hostname
        if not self._hostname:
            raise ValueError("Configured JWKS hostname is missing")
        limits = (
            timeout_total_seconds,
            timeout_connect_seconds,
            timeout_sock_connect_seconds,
            timeout_sock_read_seconds,
            timeout_dns_seconds,
        )
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
            or value > 30
            for value in limits
        ):
            raise ValueError("JWKS transport timeouts must be positive and at most 30 seconds")
        self._dns_timeout_seconds = float(timeout_dns_seconds)
        self._timeout = aiohttp.ClientTimeout(
            total=timeout_total_seconds,
            connect=timeout_connect_seconds,
            sock_connect=timeout_sock_connect_seconds,
            sock_read=timeout_sock_read_seconds,
        )

    async def __call__(self, uri: str) -> bytes:
        if not isinstance(uri, str) or uri != self._uri:
            raise BtcOidcJwksTransportError("JWKS transport destination does not match policy")
        # Revalidate at the network boundary in case an object was constructed
        # through unusual means or a future caller bypasses normal configuration.
        try:
            BtcOidcJwksPolicy(
                jwks_uri=self._uri,
                allowed_hosts=self._policy.allowed_hosts,
                allowed_algorithms=self._policy.allowed_algorithms,
                max_response_bytes=self._policy.max_response_bytes,
                max_keys=self._policy.max_keys,
            )
        except (BtcOidcJwksError, TypeError, ValueError) as exc:
            raise BtcOidcJwksTransportError("Configured JWKS policy is invalid") from exc

        resolver = BtcOidcPinnedResolver(
            hostname=self._hostname,
            dns_timeout_seconds=self._dns_timeout_seconds,
        )
        connector = aiohttp.TCPConnector(
            resolver=resolver,
            use_dns_cache=False,
            force_close=True,
            limit=1,
            limit_per_host=1,
            family=socket.AF_UNSPEC,
            happy_eyeballs_delay=None,
            ssl=True,
        )
        try:
            async with aiohttp.ClientSession(
                connector=connector,
                timeout=self._timeout,
                trust_env=False,
                auto_decompress=False,
                cookie_jar=aiohttp.DummyCookieJar(),
                headers={
                    "Accept": "application/json, application/jwk-set+json",
                    "Accept-Encoding": "identity",
                },
            ) as session:
                async with session.get(
                    self._uri,
                    allow_redirects=False,
                    proxy=None,
                ) as response:
                    if response.status != 200:
                        raise BtcOidcJwksTransportError(
                            "JWKS endpoint returned a non-success status"
                        )
                    content_types = response.headers.getall("Content-Type", [])
                    if len(content_types) != 1:
                        raise BtcOidcJwksTransportError(
                            "JWKS endpoint returned an invalid content type"
                        )
                    content_type = content_types[0].split(";", 1)[0].strip().lower()
                    if content_type not in {"application/json", "application/jwk-set+json"}:
                        raise BtcOidcJwksTransportError(
                            "JWKS endpoint returned an unsupported content type"
                        )
                    encodings = response.headers.getall("Content-Encoding", [])
                    if encodings and (
                        len(encodings) != 1 or encodings[0].strip().lower() != "identity"
                    ):
                        raise BtcOidcJwksTransportError(
                            "JWKS endpoint returned an unsupported content encoding"
                        )
                    lengths = response.headers.getall("Content-Length", [])
                    if len(lengths) > 1:
                        raise BtcOidcJwksTransportError(
                            "JWKS endpoint returned duplicate content lengths"
                        )
                    if lengths:
                        raw_length = lengths[0].strip()
                        if not raw_length.isascii() or not raw_length.isdigit():
                            raise BtcOidcJwksTransportError(
                                "JWKS endpoint returned an invalid content length"
                            )
                        if int(raw_length) > self._policy.max_response_bytes:
                            raise BtcOidcJwksTransportError(
                                "JWKS response exceeds configured size limit"
                            )
                    transfer_encodings = response.headers.getall("Transfer-Encoding", [])
                    if lengths and transfer_encodings:
                        raise BtcOidcJwksTransportError(
                            "JWKS response has conflicting framing headers"
                        )
                    if transfer_encodings and (
                        len(transfer_encodings) != 1
                        or transfer_encodings[0].strip().lower() != "chunked"
                    ):
                        raise BtcOidcJwksTransportError(
                            "JWKS endpoint returned unsupported transfer encoding"
                        )

                    body = bytearray()
                    async for chunk in response.content.iter_chunked(8192):
                        if len(body) + len(chunk) > self._policy.max_response_bytes:
                            raise BtcOidcJwksTransportError(
                                "JWKS response exceeds configured size limit"
                            )
                        body.extend(chunk)
                    if not body:
                        raise BtcOidcJwksTransportError("JWKS endpoint returned an empty body")
                    return bytes(body)
        except BtcOidcJwksTransportError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ssl.SSLError) as exc:
            raise BtcOidcJwksTransportError("Trusted JWKS HTTPS request failed") from exc
