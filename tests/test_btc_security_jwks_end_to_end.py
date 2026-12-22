from __future__ import annotations

import asyncio
import datetime as dt
import json
import socket
import ssl
from pathlib import Path

import aiohttp
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from bot.btc_security_jwks import BtcOidcJwksError, BtcOidcJwksPolicy
from bot.btc_security_jwks_cache import BtcOidcJwksCache, BtcOidcJwksCachePolicy


class _Clock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


def _jwks_body(kid: str) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(
        private_key.public_key(), as_dict=True
    )
    public_jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return json.dumps({"keys": [public_jwk]}).encode()


def _make_certificate(directory: Path) -> tuple[Path, Path]:
    dns_name = "login.example.test"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, dns_name)])
    now = dt.datetime.now(dt.timezone.utc)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName(dns_name)]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path = directory / "jwks-test-ca.pem"
    key_path = directory / "jwks-test-key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


async def _start_server(
    cert_path: Path, key_path: Path, responses: list[tuple[int, bytes]]
):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    observed: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        request = await reader.readuntil(b"\r\n\r\n")
        observed.append(request)
        status, body = responses.pop(0)
        reason = "OK" if status == 200 else "Unavailable"
        headers = [
            f"HTTP/1.1 {status} {reason}",
            "Content-Type: application/json",
            f"Content-Length: {len(body)}",
            "Connection: close",
        ]
        writer.write(("\r\n".join(headers) + "\r\n\r\n").encode() + body)
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(
        handle, host="127.0.0.1", port=0, ssl=context
    )
    return server, server.sockets[0].getsockname()[1], observed


def _install_test_only_loopback_connector(monkeypatch, *, port: int, ca_path: Path):
    original_connector = aiohttp.TCPConnector
    client_context = ssl.create_default_context(cafile=str(ca_path))

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(
                self, host: str, requested_port: int = 0,
                family: int = socket.AF_UNSPEC,
            ):
                assert host == "login.example.test"
                assert requested_port == 443
                return [{
                    "hostname": host,
                    "host": "127.0.0.1",
                    "port": port,
                    "family": socket.AF_INET,
                    "proto": socket.IPPROTO_TCP,
                    "flags": 0,
                }]

            async def close(self):
                return None

        # This override exists only in this test: the production resolver and
        # its public-address checks remain unchanged and are tested separately.
        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return original_connector(**kwargs)

    monkeypatch.setattr(
        "bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector
    )


@pytest.mark.asyncio
async def test_real_https_transport_cache_rotation_and_expired_key_failure(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_certificate(tmp_path)
    key_a = _jwks_body("key-a")
    key_b = _jwks_body("key-b")
    server, port, requests = await _start_server(
        cert_path,
        key_path,
        [(200, key_a), (200, key_b), (503, b'{"error":"unavailable"}')],
    )
    _install_test_only_loopback_connector(
        monkeypatch, port=port, ca_path=cert_path
    )
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        allowed_algorithms=("RS256",),
    )
    clock = _Clock()
    cache = BtcOidcJwksCache.from_https(
        jwks_policy=policy,
        cache_policy=BtcOidcJwksCachePolicy(
            ttl_seconds=5,
            unknown_kid_refresh_interval_seconds=1,
        ),
        monotonic_clock=clock,
    )

    try:
        first_key = await cache.get_signing_key("key-a")
        assert first_key is not None
        clock.advance(1)
        rotated_key = await cache.get_signing_key("key-b")
        assert rotated_key is not None
        assert len(requests) == 2
        assert all(b"Host: login.example.test" in request for request in requests)

        clock.advance(5)
        with pytest.raises(BtcOidcJwksError, match="refresh failed"):
            await cache.get_signing_key("key-b")
        assert len(requests) == 3
    finally:
        server.close()
        await server.wait_closed()
