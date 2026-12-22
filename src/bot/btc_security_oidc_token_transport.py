"""Pinned, bounded HTTPS POST transport for an OIDC token endpoint.

The endpoint and allowed host are immutable operator configuration. The
transport never performs discovery, follows redirects, reads environment
proxies, retries a consumed authorization code, or logs request/response data.
It returns bounded response bytes; strict JSON/token-response parsing belongs
to the code-exchange adapter.
"""
from __future__ import annotations

import asyncio
import base64
import ipaddress
import math
import re
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

import aiohttp

from bot.btc_security_jwks_transport import BtcOidcPinnedResolver


_DNS_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_BASIC_VALUE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
_ALLOWED_FORM_FIELDS = frozenset(
    {
        "grant_type",
        "code",
        "redirect_uri",
        "code_verifier",
        "client_id",
        "client_assertion_type",
        "client_assertion",
    }
)
_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"


class BtcOidcTokenTransportError(RuntimeError):
    """Raised when a configured OIDC token endpoint cannot be used safely."""


@dataclass(frozen=True, slots=True)
class BtcOidcTokenEndpointPolicy:
    token_uri: str
    allowed_hosts: tuple[str, ...]
    client_authentication_method: str = "none"
    max_request_bytes: int = 16_384
    max_response_bytes: int = 65_536
    timeout_total_seconds: float = 10.0
    timeout_connect_seconds: float = 3.0
    timeout_sock_connect_seconds: float = 3.0
    timeout_sock_read_seconds: float = 5.0
    timeout_dns_seconds: float = 3.0

    def __post_init__(self) -> None:
        if not isinstance(self.allowed_hosts, tuple) or not self.allowed_hosts:
            raise ValueError("OIDC token endpoint host allowlist must be a non-empty tuple")
        normalized: list[str] = []
        for host in self.allowed_hosts:
            if (
                not isinstance(host, str)
                or not host
                or not host.isascii()
                or host != host.strip()
                or len(host) > 253
                or host.endswith(".")
            ):
                raise ValueError("OIDC token endpoint allowlist contains an invalid hostname")
            value = host.lower()
            try:
                ipaddress.ip_address(value)
            except ValueError:
                pass
            else:
                raise ValueError("OIDC token endpoint allowlist must contain DNS names, not IP literals")
            labels = value.split(".")
            if (
                len(labels) < 2
                or any(not _DNS_LABEL.fullmatch(label) for label in labels)
                or value == "localhost"
                or value.endswith(".localhost")
            ):
                raise ValueError("OIDC token endpoint allowlist contains an invalid hostname")
            normalized.append(value)
        if len(set(normalized)) != len(normalized):
            raise ValueError("OIDC token endpoint host allowlist contains duplicates")
        try:
            parsed = urlsplit(self.token_uri)
            port = parsed.port
        except (TypeError, ValueError) as exc:
            raise ValueError("OIDC token endpoint URI is malformed") from exc
        if (
            not isinstance(self.token_uri, str)
            or not self.token_uri
            or len(self.token_uri) > 2048
            or parsed.scheme != "https"
            or not parsed.hostname
            or parsed.hostname.lower() not in set(normalized)
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or port not in (None, 443)
            or parsed.path in ("", "/")
            or "*" in parsed.path
        ):
            raise ValueError("OIDC token endpoint must be a fixed allowlisted HTTPS URL")
        if not isinstance(self.client_authentication_method, str) or self.client_authentication_method not in {
            "none",
            "client_secret_basic",
            "private_key_jwt",
        }:
            raise ValueError("OIDC token endpoint client authentication method is unsupported")
        for name, value, maximum in (
            ("max_request_bytes", self.max_request_bytes, 65_536),
            ("max_response_bytes", self.max_response_bytes, 262_144),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
                raise ValueError(f"{name} is outside the permitted bounds")
        for name, value in (
            ("timeout_total_seconds", self.timeout_total_seconds),
            ("timeout_connect_seconds", self.timeout_connect_seconds),
            ("timeout_sock_connect_seconds", self.timeout_sock_connect_seconds),
            ("timeout_sock_read_seconds", self.timeout_sock_read_seconds),
            ("timeout_dns_seconds", self.timeout_dns_seconds),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0.1 <= value <= 30
            ):
                raise ValueError(f"{name} must be between 0.1 and 30 seconds")


class BtcOidcTokenEndpointHttpsTransport:
    """POST one bounded authorization-code form to the exact configured URI."""

    def __init__(self, *, policy: BtcOidcTokenEndpointPolicy) -> None:
        if not isinstance(policy, BtcOidcTokenEndpointPolicy):
            raise ValueError("a validated OIDC token endpoint policy is required")
        self._policy = policy
        self._uri = policy.token_uri
        self._hostname = urlsplit(policy.token_uri).hostname
        self._timeout = aiohttp.ClientTimeout(
            total=policy.timeout_total_seconds,
            connect=policy.timeout_connect_seconds,
            sock_connect=policy.timeout_sock_connect_seconds,
            sock_read=policy.timeout_sock_read_seconds,
        )

    @property
    def policy(self) -> BtcOidcTokenEndpointPolicy:
        """Return the immutable policy bound to this transport instance."""
        return self._policy

    def _encode_form(
        self,
        fields: tuple[tuple[str, str], ...],
        authorization_header: str | None,
    ) -> bytes:
        if not isinstance(fields, tuple) or not fields:
            raise BtcOidcTokenTransportError("OIDC token request form is invalid")
        values: dict[str, str] = {}
        for pair in fields:
            if (
                not isinstance(pair, tuple)
                or len(pair) != 2
                or not isinstance(pair[0], str)
                or pair[0] not in _ALLOWED_FORM_FIELDS
                or not isinstance(pair[1], str)
                or not pair[1]
                or len(pair[1]) > 8192
                or any(ord(char) < 0x20 or ord(char) == 0x7F for char in pair[1])
                or pair[0] in values
            ):
                raise BtcOidcTokenTransportError("OIDC token request form is invalid")
            try:
                pair[1].encode("utf-8", errors="strict")
            except UnicodeEncodeError as exc:
                raise BtcOidcTokenTransportError("OIDC token request form is invalid") from exc
            values[pair[0]] = pair[1]
        if (
            values.get("grant_type") != "authorization_code"
            or "code" not in values
            or "redirect_uri" not in values
            or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", values.get("code_verifier", ""))
        ):
            raise BtcOidcTokenTransportError("OIDC authorization-code request is incomplete")
        redirect = values["redirect_uri"]
        try:
            parsed_redirect = urlsplit(redirect)
            redirect_port = parsed_redirect.port
        except ValueError as exc:
            raise BtcOidcTokenTransportError("OIDC redirect URI is invalid") from exc
        if (
            parsed_redirect.scheme != "https"
            or not parsed_redirect.hostname
            or parsed_redirect.username is not None
            or parsed_redirect.password is not None
            or parsed_redirect.fragment
            or redirect_port not in (None, 443)
        ):
            raise BtcOidcTokenTransportError("OIDC redirect URI is invalid")

        method = self._policy.client_authentication_method
        has_assertion = "client_assertion" in values or "client_assertion_type" in values
        if method == "none":
            if (
                authorization_header is not None
                or has_assertion
                or "client_id" not in values
            ):
                raise BtcOidcTokenTransportError("OIDC public-client authentication fields are invalid")
        elif method == "client_secret_basic":
            if (
                not isinstance(authorization_header, str)
                or not authorization_header.startswith("Basic ")
                or not _BASIC_VALUE.fullmatch(authorization_header[6:])
                or len(authorization_header) > 8192
                or "client_id" in values
                or has_assertion
            ):
                raise BtcOidcTokenTransportError("OIDC client authentication header is invalid")
            try:
                decoded = base64.b64decode(authorization_header[6:], validate=True)
            except ValueError as exc:
                raise BtcOidcTokenTransportError("OIDC client authentication header is invalid") from exc
            if b":" not in decoded or any(byte < 0x20 or byte == 0x7F for byte in decoded):
                raise BtcOidcTokenTransportError("OIDC client authentication header is invalid")
        else:
            if (
                authorization_header is not None
                or "client_id" not in values
                or values.get("client_assertion_type") != _ASSERTION_TYPE
                or "client_assertion" not in values
            ):
                raise BtcOidcTokenTransportError("OIDC private-key client assertion is invalid")

        encoded = urlencode(tuple(values.items()), encoding="utf-8", errors="strict").encode("ascii")
        if len(encoded) > self._policy.max_request_bytes:
            raise BtcOidcTokenTransportError("OIDC token request exceeds configured size limit")
        return encoded

    async def post_authorization_code(
        self,
        *,
        token_uri: str,
        fields: tuple[tuple[str, str], ...],
        authorization_header: str | None = None,
    ) -> bytes:
        if not isinstance(token_uri, str) or token_uri != self._uri:
            raise BtcOidcTokenTransportError("OIDC token destination does not match policy")
        try:
            BtcOidcTokenEndpointPolicy(
                token_uri=self._policy.token_uri,
                allowed_hosts=self._policy.allowed_hosts,
                client_authentication_method=self._policy.client_authentication_method,
                max_request_bytes=self._policy.max_request_bytes,
                max_response_bytes=self._policy.max_response_bytes,
                timeout_total_seconds=self._policy.timeout_total_seconds,
                timeout_connect_seconds=self._policy.timeout_connect_seconds,
                timeout_sock_connect_seconds=self._policy.timeout_sock_connect_seconds,
                timeout_sock_read_seconds=self._policy.timeout_sock_read_seconds,
                timeout_dns_seconds=self._policy.timeout_dns_seconds,
            )
        except (TypeError, ValueError) as exc:
            raise BtcOidcTokenTransportError("Configured OIDC token endpoint policy is invalid") from exc
        body = self._encode_form(fields, authorization_header)
        resolver = BtcOidcPinnedResolver(
            hostname=self._hostname,
            dns_timeout_seconds=self._policy.timeout_dns_seconds,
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
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "identity",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        if authorization_header is not None:
            headers["Authorization"] = authorization_header
        try:
            async with aiohttp.ClientSession(
                connector=connector,
                timeout=self._timeout,
                trust_env=False,
                auto_decompress=False,
                cookie_jar=aiohttp.DummyCookieJar(),
                headers=headers,
            ) as session:
                async with session.post(
                    self._uri,
                    data=body,
                    allow_redirects=False,
                    proxy=None,
                ) as response:
                    if response.status != 200:
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned a non-success status"
                        )
                    content_types = response.headers.getall("Content-Type", [])
                    if len(content_types) != 1:
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned an invalid content type"
                        )
                    content_type = content_types[0].split(";", 1)[0].strip().lower()
                    if content_type != "application/json":
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned an unsupported content type"
                        )
                    encodings = response.headers.getall("Content-Encoding", [])
                    if encodings and (
                        len(encodings) != 1 or encodings[0].strip().lower() != "identity"
                    ):
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned an unsupported content encoding"
                        )
                    lengths = response.headers.getall("Content-Length", [])
                    if len(lengths) > 1:
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned duplicate content lengths"
                        )
                    if lengths:
                        raw_length = lengths[0].strip()
                        if not raw_length.isascii() or not raw_length.isdigit():
                            raise BtcOidcTokenTransportError(
                                "OIDC token endpoint returned an invalid content length"
                            )
                        if int(raw_length) > self._policy.max_response_bytes:
                            raise BtcOidcTokenTransportError(
                                "OIDC token response exceeds configured size limit"
                            )
                    transfer_encodings = response.headers.getall("Transfer-Encoding", [])
                    if lengths and transfer_encodings:
                        raise BtcOidcTokenTransportError(
                            "OIDC token response has conflicting framing headers"
                        )
                    if transfer_encodings and (
                        len(transfer_encodings) != 1
                        or transfer_encodings[0].strip().lower() != "chunked"
                    ):
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned unsupported transfer encoding"
                        )
                    result = bytearray()
                    async for chunk in response.content.iter_chunked(4096):
                        if len(result) + len(chunk) > self._policy.max_response_bytes:
                            raise BtcOidcTokenTransportError(
                                "OIDC token response exceeds configured size limit"
                            )
                        result.extend(chunk)
                    if not result:
                        raise BtcOidcTokenTransportError(
                            "OIDC token endpoint returned an empty response"
                        )
                    return bytes(result)
        except BtcOidcTokenTransportError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ssl.SSLError) as exc:
            raise BtcOidcTokenTransportError("Trusted OIDC token HTTPS request failed") from exc
