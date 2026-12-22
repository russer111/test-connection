from __future__ import annotations

import asyncio
import datetime as dt
import socket
import ssl
from pathlib import Path

import aiohttp
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_jwks_transport import (
    BtcOidcJwksHttpsTransport,
    BtcOidcJwksTransportError,
)


def _make_test_certificate(directory: Path, dns_name: str) -> tuple[Path, Path]:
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
    cert_path = directory / "test-ca.pem"
    key_path = directory / "test-key.pem"
    cert_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


async def _start_tls_server(
    cert_path: Path,
    key_path: Path,
    *,
    status: int = 200,
    body: bytes = b'{"keys":[]}',
    raw_response: bytes | None = None,
    delay_seconds: float = 0,
):
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    observed: dict[str, object] = {"sni": [], "requests": []}

    def capture_sni(_ssl_object, server_name, _initial_context):
        observed["sni"].append(server_name)

    server_context.set_servername_callback(capture_sni)

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        request = await reader.readuntil(b"\r\n\r\n")
        observed["requests"].append(request)
        if delay_seconds:
            await asyncio.sleep(delay_seconds)
        if raw_response is not None:
            writer.write(raw_response)
            await writer.drain()
            writer.close()
            await writer.wait_closed()
            return
        reason = "OK" if status == 200 else "Found"
        headers = [
            f"HTTP/1.1 {status} {reason}",
            "Content-Type: application/json",
            f"Content-Length: {len(body)}",
            "Connection: close",
        ]
        if status == 302:
            headers.append("Location: https://attacker.example/redirect")
        writer.write(("\r\n".join(headers) + "\r\n\r\n").encode() + body)
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle, host="127.0.0.1", port=0, ssl=server_context)
    port = server.sockets[0].getsockname()[1]
    return server, port, observed


@pytest.mark.asyncio
async def test_real_https_transport_verifies_certificate_hostname_and_sends_sni(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_test_certificate(tmp_path, "login.example.test")
    server, port, observed = await _start_tls_server(cert_path, key_path)
    client_context = ssl.create_default_context(cafile=str(cert_path))
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        # Test-only loopback override: production resolver policy is independently
        # exercised in test_btc_security_jwks_transport.py.
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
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

        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(policy=policy)
        assert await transport(policy.jwks_uri) == b'{"keys":[]}'
        assert observed["sni"] == ["login.example.test"]
        assert len(observed["requests"]) == 1
        assert b"Host: login.example.test" in observed["requests"][0]
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_real_https_transport_rejects_certificate_hostname_mismatch(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_test_certificate(tmp_path, "attacker.example")
    server, port, _observed = await _start_tls_server(cert_path, key_path)
    client_context = ssl.create_default_context(cafile=str(cert_path))
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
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

        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcJwksTransportError, match="request failed"):
            await transport(policy.jwks_uri)
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_real_https_transport_does_not_follow_redirects(tmp_path: Path, monkeypatch):
    cert_path, key_path = _make_test_certificate(tmp_path, "login.example.test")
    server, port, observed = await _start_tls_server(cert_path, key_path, status=302)
    client_context = ssl.create_default_context(cafile=str(cert_path))
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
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

        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcJwksTransportError, match="non-success status"):
            await transport(policy.jwks_uri)
        assert len(observed["requests"]) == 1
    finally:
        server.close()
        await server.wait_closed()



def _chunked_response(chunks: tuple[bytes, ...]) -> bytes:
    headers = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/json\r\n"
        b"Transfer-Encoding: chunked\r\n"
        b"Connection: close\r\n\r\n"
    )
    body = b"".join(
        f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n"
        for chunk in chunks
    )
    return headers + body + b"0\r\n\r\n"


def _content_length_response(declared_length: int, body: bytes) -> bytes:
    return (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/json\r\n"
        + f"Content-Length: {declared_length}\r\n".encode()
        + b"Connection: close\r\n\r\n"
        + body
    )


@pytest.mark.asyncio
async def test_real_https_transport_enforces_limit_on_chunked_stream(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_test_certificate(tmp_path, "login.example.test")
    oversized_chunks = (b"a" * 40, b"b" * 25)
    server, port, _observed = await _start_tls_server(
        cert_path,
        key_path,
        raw_response=_chunked_response(oversized_chunks),
    )
    client_context = ssl.create_default_context(cafile=str(cert_path))
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
                return [{
                    "hostname": host, "host": "127.0.0.1", "port": port,
                    "family": socket.AF_INET, "proto": socket.IPPROTO_TCP, "flags": 0,
                }]

            async def close(self):
                return None

        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcJwksTransportError, match="size limit"):
            await transport(policy.jwks_uri)
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_real_https_transport_rejects_truncated_content_length(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_test_certificate(tmp_path, "login.example.test")
    server, port, _observed = await _start_tls_server(
        cert_path,
        key_path,
        raw_response=_content_length_response(32, b'{"keys":'),
    )
    client_context = ssl.create_default_context(cafile=str(cert_path))
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
                return [{
                    "hostname": host, "host": "127.0.0.1", "port": port,
                    "family": socket.AF_INET, "proto": socket.IPPROTO_TCP, "flags": 0,
                }]

            async def close(self):
                return None

        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcJwksTransportError, match="request failed"):
            await transport(policy.jwks_uri)
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_real_https_transport_rejects_untrusted_certificate(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_test_certificate(tmp_path, "login.example.test")
    server, port, _observed = await _start_tls_server(cert_path, key_path)
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
                return [{
                    "hostname": host, "host": "127.0.0.1", "port": port,
                    "family": socket.AF_INET, "proto": socket.IPPROTO_TCP, "flags": 0,
                }]

            async def close(self):
                return None

        kwargs["resolver"] = LocalResolver()
        # Deliberately use the platform trust store without trusting our test CA.
        kwargs["ssl"] = ssl.create_default_context()
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcJwksTransportError, match="request failed"):
            await transport(policy.jwks_uri)
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_real_https_transport_enforces_socket_read_timeout(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _make_test_certificate(tmp_path, "login.example.test")
    server, port, _observed = await _start_tls_server(
        cert_path,
        key_path,
        delay_seconds=0.15,
    )
    client_context = ssl.create_default_context(cafile=str(cert_path))
    captured_connector = aiohttp.TCPConnector

    def local_connector(**kwargs):
        class LocalResolver(aiohttp.abc.AbstractResolver):
            async def resolve(self, host, requested_port=0, family=socket.AF_UNSPEC):
                return [{
                    "hostname": host, "host": "127.0.0.1", "port": port,
                    "family": socket.AF_INET, "proto": socket.IPPROTO_TCP, "flags": 0,
                }]

            async def close(self):
                return None

        kwargs["resolver"] = LocalResolver()
        kwargs["ssl"] = client_context
        return captured_connector(**kwargs)

    monkeypatch.setattr("bot.btc_security_jwks_transport.aiohttp.TCPConnector", local_connector)
    policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=64,
    )
    try:
        transport = BtcOidcJwksHttpsTransport(
            policy=policy,
            timeout_total_seconds=1,
            timeout_connect_seconds=1,
            timeout_sock_connect_seconds=1,
            timeout_sock_read_seconds=0.03,
        )
        with pytest.raises(BtcOidcJwksTransportError, match="request failed"):
            await transport(policy.jwks_uri)
    finally:
        server.close()
        await server.wait_closed()
