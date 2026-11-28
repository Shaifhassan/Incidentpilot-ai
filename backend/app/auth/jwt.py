"""Better Auth JWT verification.

The TypeScript frontend signs users in with Better Auth. Its ``jwt`` plugin issues short-lived access tokens
signed with keys published at ``<better-auth-url>/api/auth/jwks``. We verify signature (JWKS for asymmetric
keys, or an optional HS256 shared secret for local/staging), issuer, audience, expiry and the presence of a
``sub`` (the Better Auth user id).

There is no authentication bypass. Automated tests sign real tokens with a locally generated key and
inject the matching public key through ``key_resolver``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import jwt
from jwt import PyJWKClient

from app.config import Settings
from app.core.errors import AuthenticationError, ServiceUnavailableError

logger = logging.getLogger("incidentpilot.auth")

ASYMMETRIC_ALGORITHMS = ["RS256", "ES256", "EdDSA"]
KeyResolver = Callable[[str], Any]


@dataclass(slots=True)
class Identity:
    subject: str
    email: str | None
    display_name: str | None
    avatar_url: str | None
    provider: str | None
    claims: dict[str, Any] = field(default_factory=dict, repr=False)


def identity_from_claims(claims: dict[str, Any]) -> Identity:
    """Map Better Auth user fields (``sub``, ``email``, ``name``, ``image``) to an identity.

    ``provider`` is optional: Better Auth does not put it in the token by default, but a custom
    ``definePayload`` may add a ``provider`` claim.
    """
    return Identity(
        subject=str(claims["sub"]),
        email=claims.get("email"),
        display_name=claims.get("name"),
        avatar_url=claims.get("image"),
        provider=claims.get("provider"),
        claims=claims,
    )


class TokenVerifier:
    def __init__(self, settings: Settings, key_resolver: KeyResolver | None = None,
                 algorithms: list[str] | None = None) -> None:
        self.settings = settings
        self._key_resolver = key_resolver
        self._algorithms = algorithms
        self._jwks: PyJWKClient | None = None
        if key_resolver is None:
            if settings.auth_jwks_url:
                self._jwks = PyJWKClient(settings.auth_jwks_url, cache_jwk_set=True, lifespan=600, timeout=10)
                self._algorithms = algorithms or ASYMMETRIC_ALGORITHMS
            elif settings.auth_jwt_secret:
                secret = settings.auth_jwt_secret.get_secret_value()
                self._key_resolver = lambda _token: secret
                self._algorithms = algorithms or ["HS256"]

    @property
    def configured(self) -> bool:
        return self._jwks is not None or self._key_resolver is not None

    def _resolve_key(self, token: str) -> Any:
        if self._key_resolver is not None:
            return self._key_resolver(token)
        assert self._jwks is not None
        try:
            return self._jwks.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientConnectionError as exc:
            logger.error("jwks_unavailable")
            raise ServiceUnavailableError("Authentication keys are temporarily unavailable") from exc
        except jwt.PyJWKClientError as exc:
            raise AuthenticationError("Token signing key is not recognised", code="invalid_token") from exc

    def verify_sync(self, token: str) -> Identity:
        if not self.configured:
            raise ServiceUnavailableError("Authentication is not configured", code="auth_not_configured")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Malformed token", code="invalid_token") from exc
        if header.get("alg") not in (self._algorithms or []):
            raise AuthenticationError("Token algorithm is not allowed", code="invalid_token")
        key = self._resolve_key(token)
        options: dict[str, Any] = {"require": ["exp", "sub"]}
        kwargs: dict[str, Any] = {"leeway": self.settings.auth_leeway_seconds}
        if self.settings.auth_audience:
            kwargs["audience"] = self.settings.auth_audience
        else:
            options["verify_aud"] = False
        if self.settings.auth_issuer:
            kwargs["issuer"] = self.settings.auth_issuer
        try:
            claims = jwt.decode(token, key, algorithms=self._algorithms, options=options, **kwargs)
        except jwt.ExpiredSignatureError as exc:
            raise AuthenticationError("Token has expired", code="token_expired") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Invalid authentication token", code="invalid_token") from exc
        return identity_from_claims(claims)

    async def verify(self, token: str) -> Identity:
        if self._jwks is not None:
            # PyJWKClient performs blocking HTTP on cache miss.
            return await asyncio.to_thread(self.verify_sync, token)
        return self.verify_sync(token)
