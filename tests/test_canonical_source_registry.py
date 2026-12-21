from datetime import UTC, datetime

import pytest

from bot.canonical_source_registry import (
    CanonicalRootAlias,
    CanonicalRootRegistry,
    SourceVersionRootBinding,
    UnknownOrUnreviewedRootError,
)


REVIEWED_AT = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def _registry(*, alias_status="approved"):
    alias = CanonicalRootAlias(
        alias_id="alias-binance-domain-v1",
        provider_id="binance-adapter",
        declared_root="binance.com",
        canonical_root="exchange:binance",
        status=alias_status,
        reviewer="source-review",
        reviewed_at=REVIEWED_AT if alias_status == "approved" else None,
        evidence_refs=("review:binance-domain-ownership",) if alias_status == "approved" else (),
    )
    return CanonicalRootRegistry(
        registry_version=1,
        canonical_roots=("exchange:binance", "exchange:coinbase"),
        aliases=(alias,),
        bindings=(
            SourceVersionRootBinding(
                source_id="binance-spot",
                source_version=1,
                provider_id="binance-adapter",
                declared_root="binance.com",
                canonical_root="exchange:binance",
                alias_id=alias.alias_id,
            ),
            SourceVersionRootBinding(
                source_id="coinbase-spot",
                source_version=2,
                provider_id="coinbase-adapter",
                declared_root="exchange:coinbase",
                canonical_root="exchange:coinbase",
            ),
            SourceVersionRootBinding(
                source_id="binance-typed-l2",
                source_version=1,
                provider_id="binance-l2-adapter",
                declared_root="exchange:binance",
                canonical_root="exchange:binance",
            ),
        ),
    )


def test_reviewed_alias_resolves_only_for_exact_provider_and_source_version():
    result = _registry().resolve(
        source_id="binance-spot",
        source_version=1,
        provider_id="binance-adapter",
        declared_roots=("binance.com",),
    )
    assert result.canonical_roots == ("exchange:binance",)
    assert result.registry_version == 1
    assert len(result.registry_sha256) == 64


def test_same_alias_cannot_be_reused_by_another_provider_or_source_version():
    registry = _registry()
    for source_id, version, provider in (
        ("binance-spot", 1, "other-adapter"),
        ("binance-spot", 2, "binance-adapter"),
        ("other-source", 1, "binance-adapter"),
    ):
        with pytest.raises(UnknownOrUnreviewedRootError):
            registry.resolve(
                source_id=source_id,
                source_version=version,
                provider_id=provider,
                declared_roots=("binance.com",),
            )


def test_pending_alias_is_not_resolvable():
    with pytest.raises(UnknownOrUnreviewedRootError, match="not approved"):
        _registry(alias_status="pending").resolve(
            source_id="binance-spot",
            source_version=1,
            provider_id="binance-adapter",
            declared_roots=("binance.com",),
        )


def test_unknown_roots_never_pass_through_even_if_namespaced():
    with pytest.raises(UnknownOrUnreviewedRootError, match="no exact registry binding"):
        _registry().resolve(
            source_id="binance-spot",
            source_version=1,
            provider_id="binance-adapter",
            declared_roots=("exchange:unreviewed",),
        )


def test_alias_and_canonical_spelling_resolve_to_the_same_root():
    registry = _registry()
    alias = registry.resolve(
        source_id="binance-spot",
        source_version=1,
        provider_id="binance-adapter",
        declared_roots=("binance.com",),
    )
    direct = registry.resolve(
        source_id="binance-typed-l2",
        source_version=1,
        provider_id="binance-l2-adapter",
        declared_roots=("exchange:binance",),
    )
    assert alias.canonical_roots == ("exchange:binance",)
    assert direct.canonical_roots == ("exchange:binance",)
    assert set(alias.canonical_roots) & set(direct.canonical_roots) == {"exchange:binance"}


def test_multiple_declared_aliases_resolving_to_one_root_are_deduplicated():
    first = CanonicalRootAlias(
        alias_id="alias-a",
        provider_id="multi-feed",
        declared_root="binance.com",
        canonical_root="exchange:binance",
        status="approved",
        reviewer="reviewer",
        reviewed_at=REVIEWED_AT,
        evidence_refs=("review:a",),
    )
    second = CanonicalRootAlias(
        alias_id="alias-b",
        provider_id="multi-feed",
        declared_root="binance.net",
        canonical_root="exchange:binance",
        status="approved",
        reviewer="reviewer",
        reviewed_at=REVIEWED_AT,
        evidence_refs=("review:b",),
    )
    registry = CanonicalRootRegistry(
        registry_version=2,
        canonical_roots=("exchange:binance",),
        aliases=(first, second),
        bindings=(
            SourceVersionRootBinding("multi-source", 1, "multi-feed", "binance.com", "exchange:binance", "alias-a"),
            SourceVersionRootBinding("multi-source", 1, "multi-feed", "binance.net", "exchange:binance", "alias-b"),
        ),
    )
    result = registry.resolve(
        source_id="multi-source",
        source_version=1,
        provider_id="multi-feed",
        declared_roots=("binance.com", "binance.net"),
    )
    assert result.canonical_roots == ("exchange:binance",)


def test_registry_rejects_duplicate_alias_keys_and_invalid_targets():
    alias = CanonicalRootAlias(
        alias_id="alias-a", provider_id="p", declared_root="old.example",
        canonical_root="exchange:binance", status="approved", reviewer="r",
        reviewed_at=REVIEWED_AT, evidence_refs=("review:a",),
    )
    duplicate = CanonicalRootAlias(
        alias_id="alias-b", provider_id="p", declared_root="old.example",
        canonical_root="exchange:binance", status="approved", reviewer="r",
        reviewed_at=REVIEWED_AT, evidence_refs=("review:b",),
    )
    with pytest.raises(ValueError, match="provider-scoped alias"):
        CanonicalRootRegistry(1, ("exchange:binance",), (alias, duplicate), ())
    with pytest.raises(ValueError, match="not a registered canonical root"):
        CanonicalRootRegistry(1, ("exchange:other",), (alias,), ())
    shadow = CanonicalRootAlias(
        alias_id="alias-shadow", provider_id="p", declared_root="exchange:coinbase",
        canonical_root="exchange:binance", status="approved", reviewer="r",
        reviewed_at=REVIEWED_AT, evidence_refs=("review:shadow",),
    )
    with pytest.raises(ValueError, match="cannot shadow a canonical root"):
        CanonicalRootRegistry(
            1, ("exchange:binance", "exchange:coinbase"), (shadow,), ()
        )


def test_registry_digest_is_deterministic_and_changes_with_reviewed_content():
    first = _registry()
    second = _registry()
    assert first.sha256 == second.sha256
    changed = CanonicalRootAlias(
        alias_id="alias-binance-domain-v1",
        provider_id="binance-adapter",
        declared_root="binance.com",
        canonical_root="exchange:binance",
        status="approved",
        reviewer="different-reviewer",
        reviewed_at=REVIEWED_AT,
        evidence_refs=("review:binance-domain-ownership",),
    )
    changed_registry = CanonicalRootRegistry(
        1, first.canonical_roots, (changed,), first.bindings
    )
    assert changed_registry.sha256 != first.sha256


@pytest.mark.parametrize("declared_roots", [(), ("",), ("exchange:binance", "exchange:binance")])
def test_malformed_declared_roots_fail_closed(declared_roots):
    with pytest.raises(UnknownOrUnreviewedRootError):
        _registry().resolve(
            source_id="binance-spot",
            source_version=1,
            provider_id="binance-adapter",
            declared_roots=declared_roots,
        )


def test_binding_rejects_unreviewed_alias_target_mismatch():
    with pytest.raises(ValueError, match="does not exactly match"):
        CanonicalRootRegistry(
            1,
            ("exchange:binance", "exchange:coinbase"),
            _registry().aliases,
            (
                SourceVersionRootBinding(
                    "binance-spot", 1, "binance-adapter", "binance.com",
                    "exchange:coinbase", "alias-binance-domain-v1",
                ),
            ),
        )
