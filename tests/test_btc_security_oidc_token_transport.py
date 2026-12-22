from __future__ import annotations

import base64
import datetime as dt
import socket
import ssl
from pathlib import Path
from urllib.parse import parse_qs

import aiohttp
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from bot.btc_security_oidc_token_transport import (
    BtcOidcTokenEndpointHttpsTransport,
    BtcOidcTokenEndpointPolicy,
    BtcOidcTokenTransportError,
)


def _certificate(directory: Path, hostname: str) -> tuple[Path, Path]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = directory / "token-ca.pem", directory / "token-key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path


async def _server(cert_path: Path, key_path: Path, *, response: bytes | None = None,
                  status: int = 200, body: bytes = b'{"id_token":"signed"}'):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(str(cert_path), str(key_path))
    seen: list[bytes] = []

    async def handle(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        headers = {}
        for line in head.split(b"\r\n")[1:]:
            if b":" in line:
                key, value = line.split(b":", 1)
                headers[key.strip().lower()] = value.strip()
        length = int(headers.get(b"content-length", b"0"))
        payload = await reader.readexactly(length) if length else b""
        seen.append(head + payload)
        if response is not None:
            writer.write(response)
        else:
            reason = "OK" if status == 200 else "Found"
            location = b"Location: https://attacker.example/token\r\n" if status == 302 else b""
            writer.write(
                f"HTTP/1.1 {status} {reason}\r\n".encode()
                + b"Content-Type: application/json\r\n"
                + f"Content-Length: {len(body)}\r\n".encode()
                + location
                + b"Connection: close\r\n\r\n"
                + body
            )
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await __import__("asyncio").start_server(
        handle, host="127.0.0.1", port=0, ssl=context
    )
    return server, server.sockets[0].getsockname()[1], seen


def _policy(**kwargs):
    values = {
        "token_uri": "https://login.example.test/oauth/token",
        "allowed_hosts": ("login.example.test",),
        "client_authentication_method": "client_secret_basic",
        "max_response_bytes": 4096,
    }
    values.update(kwargs)
    return BtcOidcTokenEndpointPolicy(**values)


def _fields():
    return (
        ("grant_type", "authorization_code"),
        ("code", "one-time-code"),
        ("redirect_uri", "https://portal.example.test/admin/oidc/callback"),
        ("code_verifier", "v" * 64),
    )


def _local_connector(port: int, client_context: ssl.SSLContext):
    original = aiohttp.TCPConnector

    def connector(**kwargs):
        class Resolver(aiohttp.abc.AbstractResolver):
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

        kwargs["resolver"] = Resolver()
        kwargs["ssl"] = client_context
        return original(**kwargs)

    return connector


def test_token_endpoint_policy_rejects_untrusted_or_ambiguous_destinations():
    for kwargs in (
        {"token_uri": "http://login.example.test/token"},
        {"token_uri": "https://attacker.example/token"},
        {"token_uri": "https://login.example.test/token?next=https://attacker.example"},
        {"token_uri": "https://login.example.test:8443/token"},
        {"allowed_hosts": ("login.example.test", "LOGIN.EXAMPLE.TEST")},
        {"allowed_hosts": ("localhost",)},
        {"allowed_hosts": ("127.0.0.1",)},
    ):
        with pytest.raises(ValueError):
            _policy(**kwargs)


def test_token_transport_form_validation_is_bound_to_client_auth_method():
    transport = BtcOidcTokenEndpointHttpsTransport(policy=_policy())
    body = transport._encode_form(_fields(), "Basic " + base64.b64encode(b"client:secret").decode())
    assert b"grant_type=authorization_code" in body
    assert b"code_verifier=" in body

    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(_fields(), None)
    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(_fields() + (("code", "duplicate"),),
                               "Basic " + base64.b64encode(b"client:secret").decode())
    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(
            (("grant_type", "authorization_code"), ("code", "x"),
             ("redirect_uri", "https://portal.example.test/callback"),
             ("code_verifier", "short")),
            "Basic " + base64.b64encode(b"client:secret").decode(),
        )
    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(_fields(), "Basic not-base64!")


def test_private_key_jwt_requires_assertion_in_form_not_authorization_header():
    policy = _policy(client_authentication_method="private_key_jwt")
    transport = BtcOidcTokenEndpointHttpsTransport(policy=policy)
    fields = _fields() + (
        ("client_id", "client"),
        ("client_assertion_type",
         "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"),
        ("client_assertion", "signed-client-assertion"),
    )
    assert b"client_assertion=" in transport._encode_form(fields, None)
    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(fields[:-1], None)


@pytest.mark.asyncio
async def test_real_https_token_transport_posts_bounded_form_with_host_sni_and_basic_auth(
    tmp_path: Path, monkeypatch
):
    cert_path, key_path = _certificate(tmp_path, "login.example.test")
    server, port, seen = await _server(cert_path, key_path)
    client_context = ssl.create_default_context(cafile=str(cert_path))
    monkeypatch.setattr(
        "bot.btc_security_oidc_token_transport.aiohttp.TCPConnector",
        _local_connector(port, client_context),
    )
    policy = _policy()
    auth = "Basic " + base64.b64encode(b"client:secret").decode()
    try:
        transport = BtcOidcTokenEndpointHttpsTransport(policy=policy)
        result = await transport.post_authorization_code(
            token_uri=policy.token_uri, fields=_fields(), authorization_header=auth
        )
        assert result == b'{"id_token":"signed"}'
        assert len(seen) == 1
        request = seen[0]
        assert request.startswith(b"POST /oauth/token HTTP/1.1")
        assert b"Host: login.example.test" in request
        assert b"Authorization: Basic " in request
        form = request.split(b"\r\n\r\n", 1)[1]
        decoded = parse_qs(form.decode())
        assert decoded["code"] == ["one-time-code"]
        assert decoded["code_verifier"] == ["v" * 64]
        assert b"secret" not in request
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_token_transport_rejects_redirect_without_following(tmp_path: Path, monkeypatch):
    cert_path, key_path = _certificate(tmp_path, "login.example.test")
    server, port, seen = await _server(cert_path, key_path, status=302)
    client_context = ssl.create_default_context(cafile=str(cert_path))
    monkeypatch.setattr(
        "bot.btc_security_oidc_token_transport.aiohttp.TCPConnector",
        _local_connector(port, client_context),
    )
    policy = _policy()
    auth = "Basic " + base64.b64encode(b"client:secret").decode()
    try:
        transport = BtcOidcTokenEndpointHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcTokenTransportError, match="non-success status"):
            await transport.post_authorization_code(
                token_uri=policy.token_uri, fields=_fields(), authorization_header=auth
            )
        assert len(seen) == 1
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_token_transport_rejects_oversized_response(tmp_path: Path, monkeypatch):
    cert_path, key_path = _certificate(tmp_path, "login.example.test")
    server, port, _seen = await _server(
        cert_path, key_path, body=b'{"id_token":"' + b"x" * 300 + b'"}'
    )
    client_context = ssl.create_default_context(cafile=str(cert_path))
    monkeypatch.setattr(
        "bot.btc_security_oidc_token_transport.aiohttp.TCPConnector",
        _local_connector(port, client_context),
    )
    policy = _policy(max_response_bytes=128)
    auth = "Basic " + base64.b64encode(b"client:secret").decode()
    try:
        transport = BtcOidcTokenEndpointHttpsTransport(policy=policy)
        with pytest.raises(BtcOidcTokenTransportError, match="size limit"):
            await transport.post_authorization_code(
                token_uri=policy.token_uri, fields=_fields(), authorization_header=auth
            )
    finally:
        server.close()
        await server.wait_closed()


def test_public_client_requires_client_id_and_rejects_client_auth_material():
    policy = _policy(client_authentication_method="none")
    transport = BtcOidcTokenEndpointHttpsTransport(policy=policy)
    fields = _fields() + (("client_id", "public-client"),)
    assert b"client_id=public-client" in transport._encode_form(fields, None)
    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(_fields(), None)
    with pytest.raises(BtcOidcTokenTransportError):
        transport._encode_form(fields, "Basic " + base64.b64encode(b"a:b").decode())
