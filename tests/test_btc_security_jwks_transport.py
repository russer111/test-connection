from __future__ import annotations

import asyncio
import socket

import aiohttp
import pytest
from multidict import CIMultiDict

from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_jwks_transport import (
    BtcOidcJwksHttpsTransport,
    BtcOidcJwksTransportError,
    BtcOidcPinnedResolver,
)


def policy(max_response_bytes=64):
    return BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        max_response_bytes=max_response_bytes,
    )


def answer(ip: str, family: int | None = None):
    family = family or (socket.AF_INET6 if ":" in ip else socket.AF_INET)
    sockaddr = (ip, 443, 0, 0) if family == socket.AF_INET6 else (ip, 443)
    return (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr)


@pytest.mark.asyncio
async def test_pinned_resolver_returns_only_validated_numeric_addresses():
    async def lookup(host, port):
        assert (host, port) == ("login.example.test", 443)
        return [answer("93.184.216.34"), answer("2606:4700:4700::1111")]

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=lookup,
    )
    results = await resolver.resolve("LOGIN.EXAMPLE.TEST", 443)

    assert [item["host"] for item in results] == [
        "93.184.216.34",
        "2606:4700:4700::1111",
    ]
    assert all(item["hostname"] == "login.example.test" for item in results)
    assert all(item["port"] == 443 for item in results)


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_pinned_resolver_honors_requested_address_family():
    async def lookup(_host, _port):
        return [answer("93.184.216.34"), answer("2606:4700:4700::1111")]

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=lookup,
    )

    ipv4 = await resolver.resolve("login.example.test", 443, family=socket.AF_INET)
    ipv6 = await resolver.resolve("login.example.test", 443, family=socket.AF_INET6)

    assert [item["family"] for item in ipv4] == [socket.AF_INET]
    assert [item["host"] for item in ipv4] == ["93.184.216.34"]
    assert [item["family"] for item in ipv6] == [socket.AF_INET6]
    assert [item["host"] for item in ipv6] == ["2606:4700:4700::1111"]


@pytest.mark.asyncio
async def test_pinned_resolver_rejects_unsupported_or_unavailable_address_family():
    async def lookup(_host, _port):
        return [answer("93.184.216.34")]

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=lookup,
    )

    with pytest.raises(OSError, match="unsupported address family"):
        await resolver.resolve("login.example.test", 443, family=socket.AF_UNIX)
    with pytest.raises(OSError, match="no usable addresses for requested family"):
        await resolver.resolve("login.example.test", 443, family=socket.AF_INET6)


@pytest.mark.asyncio
async def test_pinned_resolver_enforces_independent_dns_timeout():
    async def stalled_lookup(_host, _port):
        await asyncio.sleep(1)
        return [answer("93.184.216.34")]

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=stalled_lookup,
        dns_timeout_seconds=0.01,
    )
    with pytest.raises(OSError, match="DNS resolution timed out"):
        await resolver.resolve("login.example.test", 443)


@pytest.mark.asyncio
async def test_pinned_resolver_revalidates_dns_answers_on_each_resolution():
    answers = [[answer("93.184.216.34")], [answer("1.1.1.1")]]
    calls = 0

    async def changing_lookup(_host, _port):
        nonlocal calls
        result = answers[calls]
        calls += 1
        return result

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=changing_lookup,
    )
    first = await resolver.resolve("login.example.test", 443)
    second = await resolver.resolve("login.example.test", 443)

    assert first[0]["host"] == "93.184.216.34"
    assert second[0]["host"] == "1.1.1.1"
    assert calls == 2


@pytest.mark.parametrize(
    "answers",
    [
        [],
        [answer("127.0.0.1")],
        [answer("10.0.0.1")],
        [answer("169.254.169.254")],
        [answer("224.0.0.1")],
        [answer("192.0.0.9")],
        [answer("192.88.99.1")],
        [answer("2001:20::1")],
        [answer("0.0.0.0")],
        [answer("::1")],
        [answer("fe80::1")],
        [answer("::ffff:127.0.0.1")],
        [(socket.AF_INET6, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("2606:4700:4700::1111", 443, 0, 7))],
        [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_UDP, "", ("93.184.216.34", 443))],
        [answer("93.184.216.34"), answer("10.0.0.1")],
    ],
)
async def test_pinned_resolver_rejects_empty_or_any_non_public_dns_answer(answers):
    async def lookup(_host, _port):
        return answers

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=lookup,
    )
    with pytest.raises(OSError):
        await resolver.resolve("login.example.test", 443)


@pytest.mark.asyncio
async def test_pinned_resolver_rejects_unexpected_host_port_and_excess_answers():
    async def lookup(_host, _port):
        return [answer("93.184.216.34")] * 17

    resolver = BtcOidcPinnedResolver(
        hostname="login.example.test",
        getaddrinfo=lookup,
    )
    with pytest.raises(OSError, match="unexpected hostname"):
        await resolver.resolve("attacker.example", 443)
    with pytest.raises(OSError, match="unexpected port"):
        await resolver.resolve("login.example.test", 80)
    with pytest.raises(OSError, match="exceeds"):
        await resolver.resolve("login.example.test", 443)


class FakeContent:
    def __init__(self, chunks):
        self.chunks = chunks

    async def iter_chunked(self, _size):
        for chunk in self.chunks:
            yield chunk


class FakeResponse:
    def __init__(self, *, status=200, headers=None, chunks=(b'{"keys":[]}',)):
        self.status = status
        self.headers = CIMultiDict(headers or {"Content-Type": "application/json"})
        self.content = FakeContent(chunks)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class FakeSession:
    def __init__(self, response, capture):
        self.response = response
        self.capture = capture

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    def get(self, uri, **kwargs):
        self.capture["request"] = (uri, kwargs)
        return self.response


@pytest.mark.asyncio
async def test_transport_uses_exact_uri_no_proxy_no_redirects_and_identity_encoding(monkeypatch):
    captured = {}
    response = FakeResponse(chunks=(b'{"keys":', b'[]}',))

    def session_factory(**kwargs):
        captured["session"] = kwargs
        return FakeSession(response, captured)

    monkeypatch.setattr(aiohttp, "TCPConnector", lambda **kwargs: captured.setdefault("connector", kwargs))
    monkeypatch.setattr(aiohttp, "ClientSession", session_factory)

    transport = BtcOidcJwksHttpsTransport(policy=policy())
    body = await transport("https://login.example.test/.well-known/jwks.json")

    assert body == b'{"keys":[]}'
    session = captured["session"]
    assert session["trust_env"] is False
    assert session["auto_decompress"] is False
    assert isinstance(session["cookie_jar"], aiohttp.DummyCookieJar)
    assert session["headers"]["Accept-Encoding"] == "identity"
    connector = captured["connector"]
    assert connector["use_dns_cache"] is False
    assert connector["force_close"] is True
    assert connector["ssl"] is True
    assert captured["request"] == (
        "https://login.example.test/.well-known/jwks.json",
        {"allow_redirects": False, "proxy": None},
    )


@pytest.mark.asyncio
async def test_transport_rejects_caller_controlled_destination():
    transport = BtcOidcJwksHttpsTransport(policy=policy())
    with pytest.raises(BtcOidcJwksTransportError, match="does not match"):
        await transport("https://attacker.example/jwks")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(status=302),
        FakeResponse(headers={"Content-Type": "text/html"}),
        FakeResponse(headers={"Content-Type": "application/json", "Content-Encoding": "gzip"}),
        FakeResponse(headers={"Content-Type": "application/json", "Content-Length": "65"}),
        FakeResponse(headers={"Content-Type": "application/json", "Content-Length": "-1"}),
        FakeResponse(
            headers={"Content-Type": "application/json", "Transfer-Encoding": "gzip"}
        ),
        FakeResponse(
            headers={
                "Content-Type": "application/json",
                "Content-Length": "5",
                "Transfer-Encoding": "chunked",
            }
        ),
        FakeResponse(headers={"Content-Type": "application/json"}, chunks=()),
    ],
)
async def test_transport_rejects_bad_http_responses(monkeypatch, response):
    captured = {}

    def session_factory(**kwargs):
        return FakeSession(response, captured)

    monkeypatch.setattr(aiohttp, "TCPConnector", lambda **kwargs: object())
    monkeypatch.setattr(aiohttp, "ClientSession", session_factory)
    transport = BtcOidcJwksHttpsTransport(policy=policy())
    with pytest.raises(BtcOidcJwksTransportError):
        await transport("https://login.example.test/.well-known/jwks.json")


@pytest.mark.asyncio
async def test_transport_enforces_streamed_body_limit(monkeypatch):
    captured = {}
    response = FakeResponse(chunks=(b"x" * 40, b"y" * 25))

    def session_factory(**kwargs):
        return FakeSession(response, captured)

    monkeypatch.setattr(aiohttp, "TCPConnector", lambda **kwargs: object())
    monkeypatch.setattr(aiohttp, "ClientSession", session_factory)
    transport = BtcOidcJwksHttpsTransport(policy=policy(max_response_bytes=64))
    with pytest.raises(BtcOidcJwksTransportError, match="size limit"):
        await transport("https://login.example.test/.well-known/jwks.json")



@pytest.mark.parametrize(
    "timeout",
    [float("nan"), float("inf"), float("-inf"), 0, -1, 31],
)
def test_transport_rejects_non_finite_or_unbounded_timeouts(timeout):
    with pytest.raises(ValueError, match="timeouts"):
        BtcOidcJwksHttpsTransport(
            policy=policy(),
            timeout_total_seconds=timeout,
        )
