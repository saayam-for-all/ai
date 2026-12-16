"""Checks the Cognito ID token the web app sends with each request (#273).

The navbar search, and Generate Answer when someone asks about a request that
isn't theirs, take the caller's role from their login, so they have to know the
login is real. They do not trust `requestContext`, because not every way in
guarantees that API Gateway wrote it. Instead the ID token in the Authorization
header is checked against the user pool's public keys, the same check API
Gateway's Cognito authorizer makes. A forged token gets nothing; a real one
gets only its own role.

Set on the function:

- SAAYAM_COGNITO_USER_POOL_ID: the user pool the web app signs in to.
- SAAYAM_COGNITO_CLIENT_IDS: the web app's app client IDs, comma-separated.

The pool's public keys are fetched the first time they are needed and kept for
the life of the container. A token signed with a key not seen yet causes one more
fetch, at most every 5 minutes.
"""
from __future__ import annotations

import base64
import binascii
import http.client
import json
import logging
import os
import re
import threading
import time
from typing import Any, Callable, Iterable, Mapping, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

logger = logging.getLogger(__name__)

POOL_ID_ENV = "SAAYAM_COGNITO_USER_POOL_ID"
CLIENT_IDS_ENV = "SAAYAM_COGNITO_CLIENT_IDS"

# Cognito user pool IDs are "<region>_<id>"; the region names the host that
# publishes the pool's keys.
_POOL_ID = re.compile(r"^(?P<region>[a-z]{2}(?:-[a-z]+)+-\d+)_[A-Za-z0-9]+$")
_BEARER = re.compile(r"^bearer(?:\s+|$)", re.IGNORECASE)
ISSUER = "https://cognito-idp.{region}.amazonaws.com/{pool_id}"
KEYS_HOST = "cognito-idp.{region}.amazonaws.com"
KEYS_PATH = "/{pool_id}/.well-known/jwks.json"

LEEWAY_SECONDS = 30
MAX_TOKEN_LENGTH = 16_384
MAX_KEYS_BYTES = 65_536
FETCH_TIMEOUT_SECONDS = 2
REFRESH_SECONDS = 300   # how often an unknown key may cause a new fetch
RETRY_SECONDS = 30      # how long a failed fetch waits before the next


class TokenError(Exception):
    """The token is malformed, forged, expired or for another app: answer 401."""


class KeysUnavailable(Exception):
    """The pool's public keys could not be fetched: answer 503."""


def bearer_token(event: Any) -> Optional[str]:
    """The token in the Authorization header, with or without "Bearer "."""
    if not isinstance(event, Mapping):
        return None
    headers = event.get("headers")
    if not isinstance(headers, Mapping):
        return None
    for name, value in headers.items():
        if str(name).lower() == "authorization" and isinstance(value, str):
            return _BEARER.sub("", value.strip(), count=1).strip() or None
    return None


def _b64url(part: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    except (binascii.Error, ValueError):
        raise TokenError("malformed") from None


def _json_part(part: str) -> dict:
    try:
        value = json.loads(_b64url(part))
    except (UnicodeDecodeError, ValueError):
        raise TokenError("malformed") from None
    if not isinstance(value, dict):
        raise TokenError("malformed")
    return value


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _fetch_keys(host: str, path: str) -> Any:
    """The pool's published keys, over HTTPS with the certificate checked."""
    conn = http.client.HTTPSConnection(host, timeout=FETCH_TIMEOUT_SECONDS)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        response = conn.getresponse()
        body = response.read(MAX_KEYS_BYTES + 1)
        if response.status != 200 or len(body) > MAX_KEYS_BYTES:
            raise KeysUnavailable(f"status={response.status}")
        return json.loads(body)
    finally:
        conn.close()


class CognitoVerifier:
    """Verifies ID tokens from one user pool for the given app clients."""

    def __init__(self, pool_id: str, client_ids: Iterable[str],
                 fetch: Optional[Callable[[str, str], Any]] = None,
                 clock: Callable[[], float] = time.time):
        match = _POOL_ID.match(pool_id or "")
        if not match:
            raise ValueError("not a Cognito user pool ID")
        self._client_ids = frozenset(c.strip() for c in client_ids if c and c.strip())
        if not self._client_ids:
            raise ValueError("no app client IDs")
        region = match.group("region")
        self.issuer = ISSUER.format(region=region, pool_id=pool_id)
        self._host = KEYS_HOST.format(region=region)
        self._path = KEYS_PATH.format(pool_id=pool_id)
        self._fetch = fetch or _fetch_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._keys: dict = {}
        self._fetched_at: Optional[float] = None
        self._failed_at: Optional[float] = None

    def _load_keys(self, now: float) -> None:
        """Fetch the pool's keys; the caller holds the lock."""
        if self._failed_at is not None and now - self._failed_at < RETRY_SECONDS:
            raise KeysUnavailable("waiting before the next fetch")
        try:
            keys = {}
            for jwk in self._fetch(self._host, self._path)["keys"]:
                if (jwk.get("kty") == "RSA" and jwk.get("alg", "RS256") == "RS256"
                        and jwk.get("use", "sig") == "sig" and isinstance(jwk.get("kid"), str)):
                    e = int.from_bytes(_b64url(jwk["e"]), "big")
                    n = int.from_bytes(_b64url(jwk["n"]), "big")
                    keys[jwk["kid"]] = rsa.RSAPublicNumbers(e, n).public_key()
        except Exception as error:
            self._failed_at = now
            logger.warning("sign-in keys unavailable: error=%s", type(error).__name__)
            raise KeysUnavailable(type(error).__name__) from None
        self._keys, self._fetched_at, self._failed_at = keys, now, None

    def _key(self, kid: str, now: float, *, allow_fetch: bool = True):
        with self._lock:
            if allow_fetch and kid not in self._keys and (
                    self._fetched_at is None or now - self._fetched_at >= REFRESH_SECONDS):
                self._load_keys(now)
            key = self._keys.get(kid)
        if key is None:
            raise TokenError("unknown signing key")
        return key

    def verify(self, token: Any, *, allow_fetch: bool = True) -> dict:
        """The token's claims, if it is a current ID token from this pool for
        one of these app clients. Raises TokenError or KeysUnavailable."""
        if not isinstance(token, str) or not token.isascii() or len(token) > MAX_TOKEN_LENGTH:
            raise TokenError("malformed")
        parts = token.split(".")
        if len(parts) != 3 or not all(parts):
            raise TokenError("malformed")
        header = _json_part(parts[0])
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            raise TokenError("unsupported algorithm")
        signature = _b64url(parts[2])
        now = self._clock()
        key = self._key(header["kid"], now, allow_fetch=allow_fetch)
        try:
            key.verify(signature, f"{parts[0]}.{parts[1]}".encode("ascii"),
                       padding.PKCS1v15(), hashes.SHA256())
        except InvalidSignature:
            raise TokenError("bad signature") from None

        claims = _json_part(parts[1])
        audience = claims.get("aud")
        expires = _number(claims.get("exp"))
        issued = _number(claims.get("iat"))
        if claims.get("iss") != self.issuer:
            raise TokenError("another issuer")
        if claims.get("token_use") != "id":
            raise TokenError("not an ID token")
        if not isinstance(audience, str) or audience not in self._client_ids:
            raise TokenError("another app")
        if expires is None or expires + LEEWAY_SECONDS < now:
            raise TokenError("expired")
        if issued is not None and issued - LEEWAY_SECONDS > now:
            raise TokenError("issued in the future")
        return claims


def verifier_from_env(environ: Mapping[str, str] = os.environ) -> Optional[CognitoVerifier]:
    """The verifier for the function's settings, or None when they are not set."""
    pool_id = (environ.get(POOL_ID_ENV) or "").strip()
    if not pool_id:
        return None
    try:
        return CognitoVerifier(pool_id, (environ.get(CLIENT_IDS_ENV) or "").split(","))
    except ValueError as error:
        logger.error("sign-in settings are not valid: %s", error)
        return None
