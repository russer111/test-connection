"""Strict parser for bounded OIDC authorization-code token responses.

Only the verified ID-token candidate and non-secret metadata leave this module.
Access and refresh tokens are never returned or persisted here.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass


class BtcOidcTokenResponseError(ValueError):
    """Raised when a token endpoint response is malformed or violates policy."""


@dataclass(frozen=True, slots=True)
class BtcOidcTokenResponsePolicy:
    expected_scopes: tuple[str, ...] = ("openid",)
    max_response_bytes: int = 65_536
    max_id_token_chars: int = 16_384
    max_access_token_chars: int = 16_384
    max_expires_in_seconds: int = 604_800

    def __post_init__(self) -> None:
        if (
            not isinstance(self.expected_scopes, tuple)
            or not self.expected_scopes
            or any(
                not isinstance(scope, str)
                or not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", scope)
                for scope in self.expected_scopes
            )
            or len(set(self.expected_scopes)) != len(self.expected_scopes)
            or "openid" not in self.expected_scopes
            or "offline_access" in self.expected_scopes
        ):
            raise ValueError("OIDC token response scopes must be a unique immutable allowlist")
        for name, value, minimum, maximum in (
            ("max_response_bytes", self.max_response_bytes, 1, 262_144),
            ("max_id_token_chars", self.max_id_token_chars, 256, 65_536),
            ("max_access_token_chars", self.max_access_token_chars, 1, 65_536),
            ("max_expires_in_seconds", self.max_expires_in_seconds, 1, 2_592_000),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ValueError(f"{name} is outside permitted bounds")


@dataclass(frozen=True, slots=True)
class BtcOidcTokenResponse:
    """Minimal non-secret result needed by the ID-token verification stage."""

    id_token: str
    expires_in_seconds: int | None
    scopes: tuple[str, ...]


def _reject_duplicate_members(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object member")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> object:
    raise ValueError(f"non-standard JSON constant: {value}")


def parse_btc_oidc_token_response(
    body: bytes,
    *,
    policy: BtcOidcTokenResponsePolicy,
) -> BtcOidcTokenResponse:
    """Validate an OIDC token response without returning bearer credentials."""
    if not isinstance(policy, BtcOidcTokenResponsePolicy):
        raise BtcOidcTokenResponseError("OIDC token response policy is invalid")
    if (
        not isinstance(body, bytes)
        or not body
        or len(body) > policy.max_response_bytes
        or body.startswith(b"\xef\xbb\xbf")
    ):
        raise BtcOidcTokenResponseError("OIDC token response is empty or outside size limits")
    try:
        text = body.decode("utf-8", errors="strict")
        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_members,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise BtcOidcTokenResponseError("OIDC token response JSON is malformed") from exc
    if not isinstance(payload, dict):
        raise BtcOidcTokenResponseError("OIDC token response must be a JSON object")

    allowed = {"access_token", "token_type", "id_token", "expires_in", "scope"}
    if set(payload) - allowed or not {"access_token", "token_type", "id_token"}.issubset(payload):
        raise BtcOidcTokenResponseError("OIDC token response has an unsupported shape")

    access_token = payload["access_token"]
    token_type = payload["token_type"]
    id_token = payload["id_token"]
    if (
        not isinstance(access_token, str)
        or not access_token
        or len(access_token) > policy.max_access_token_chars
        or any(ord(char) < 0x21 or ord(char) == 0x7F for char in access_token)
        or not isinstance(token_type, str)
        or token_type.lower() != "bearer"
        or not isinstance(id_token, str)
        or not id_token
        or len(id_token) > policy.max_id_token_chars
        or id_token != id_token.strip()
        or any(ord(char) < 0x21 or ord(char) == 0x7F for char in id_token)
    ):
        raise BtcOidcTokenResponseError("OIDC token response contains invalid token values")

    expires_in = payload.get("expires_in")
    if expires_in is not None and (
        isinstance(expires_in, bool)
        or not isinstance(expires_in, int)
        or not 1 <= expires_in <= policy.max_expires_in_seconds
    ):
        raise BtcOidcTokenResponseError("OIDC token response expiry is invalid")

    response_scope = payload.get("scope")
    if response_scope is None:
        scopes = policy.expected_scopes
    else:
        if (
            not isinstance(response_scope, str)
            or not response_scope
            or len(response_scope) > 1024
            or response_scope != response_scope.strip()
        ):
            raise BtcOidcTokenResponseError("OIDC token response scope is invalid")
        parts = response_scope.split(" ")
        if (
            any(not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", item) for item in parts)
            or len(set(parts)) != len(parts)
            or set(parts) != set(policy.expected_scopes)
        ):
            raise BtcOidcTokenResponseError("OIDC token response scopes differ from configured policy")
        scopes = tuple(parts)
    if "openid" not in scopes or "offline_access" in scopes:
        raise BtcOidcTokenResponseError("OIDC token response scopes violate policy")

    # Deliberately discard access_token; it is not needed for this admin ID-token flow.
    return BtcOidcTokenResponse(
        id_token=id_token,
        expires_in_seconds=expires_in,
        scopes=scopes,
    )
