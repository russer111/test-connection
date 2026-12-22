from __future__ import annotations

import pytest

from bot.btc_security_oidc_http_config import BtcOidcHttpDeploymentPolicy


ORIGIN = "https://portal.example.test"


def test_oidc_http_policy_is_disabled_and_unconfigured_by_default():
    policy = BtcOidcHttpDeploymentPolicy()
    assert policy.enabled is False
    assert policy.public_origin is None
    assert policy.callback_uri is None
    assert policy.accepts_origin(ORIGIN) is False


def test_oidc_http_policy_builds_callback_only_from_canonical_injected_origin():
    policy = BtcOidcHttpDeploymentPolicy(
        public_origin=ORIGIN,
        allowed_origins=(ORIGIN,),
        trusted_proxy_networks=("10.10.0.2/32",),
    )
    assert policy.callback_uri == ORIGIN + "/v1/admin/auth/oidc/callback"
    assert policy.accepts_origin(ORIGIN)
    assert not policy.accepts_origin("https://portal.example.test/")
    assert not policy.accepts_origin("https://evil.example.test")
    assert not policy.accepts_origin(None)
    assert not policy.accepts_origin("null")


@pytest.mark.parametrize(
    "origin",
    [
        "http://portal.example.test",
        "https://portal.example.test:8443",
        "https://user@portal.example.test",
        "https://portal.example.test/path",
        "https://portal.example.test?next=https://evil.example",
        "https://portal.example.test#fragment",
        "https://portal.example.test.",
        " https://portal.example.test",
    ],
)
def test_oidc_http_policy_rejects_noncanonical_or_unsafe_origins(origin):
    with pytest.raises(ValueError):
        BtcOidcHttpDeploymentPolicy(
            public_origin=origin,
            allowed_origins=(origin,),
            trusted_proxy_networks=("10.10.0.2/32",),
        )


def test_oidc_http_enablement_requires_explicit_proxy_and_origin_policy():
    with pytest.raises(ValueError, match="public origin"):
        BtcOidcHttpDeploymentPolicy(enabled=True)
    with pytest.raises(ValueError, match="Origin allowlist"):
        BtcOidcHttpDeploymentPolicy(
            enabled=True,
            public_origin=ORIGIN,
            trusted_proxy_networks=("10.10.0.2/32",),
        )
    with pytest.raises(ValueError, match="trusted proxy"):
        BtcOidcHttpDeploymentPolicy(
            enabled=True,
            public_origin=ORIGIN,
            allowed_origins=(ORIGIN,),
        )


def test_oidc_http_policy_rejects_invalid_proxy_networks_and_mutable_lists():
    with pytest.raises(ValueError, match="strict IP/CIDR"):
        BtcOidcHttpDeploymentPolicy(
            public_origin=ORIGIN,
            allowed_origins=(ORIGIN,),
            trusted_proxy_networks=("10.10.0.3/24",),
        )
    with pytest.raises(ValueError, match="immutable tuples"):
        BtcOidcHttpDeploymentPolicy(
            public_origin=ORIGIN,
            allowed_origins=[ORIGIN],
            trusted_proxy_networks=("10.10.0.2/32",),
        )


def test_oidc_http_policy_does_not_accept_an_origin_outside_exact_allowlist():
    policy = BtcOidcHttpDeploymentPolicy(
        public_origin=ORIGIN,
        allowed_origins=(ORIGIN,),
        trusted_proxy_networks=("10.10.0.2/32",),
    )
    assert not policy.accepts_origin("https://portal.example.test:443")
    assert not policy.accepts_origin("https://portal.example.test.evil.test")



@pytest.mark.parametrize("network", ["0.0.0.0/0", "::/0"])
def test_oidc_http_policy_rejects_default_route_as_trusted_proxy(network):
    with pytest.raises(ValueError, match="default route"):
        BtcOidcHttpDeploymentPolicy(
            public_origin=ORIGIN,
            allowed_origins=(ORIGIN,),
            trusted_proxy_networks=(network,),
        )


@pytest.mark.parametrize(
    "origins, proxies",
    [
        ((ORIGIN, ["https://other.example.test"]), ("10.10.0.2/32",)),
        ((ORIGIN,), ("10.10.0.2/32", ["10.10.0.3/32"])),
        ((ORIGIN, 7), ("10.10.0.2/32",)),
        ((ORIGIN,), ("10.10.0.2/32", 7)),
    ],
)
def test_oidc_http_policy_rejects_non_string_allowlist_entries(origins, proxies):
    with pytest.raises(ValueError):
        BtcOidcHttpDeploymentPolicy(
            public_origin=ORIGIN,
            allowed_origins=origins,
            trusted_proxy_networks=proxies,
        )
