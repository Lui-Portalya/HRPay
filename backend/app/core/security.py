import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt

from app.core.models_base import utcnow

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

    _ph = PasswordHasher()
    _HAVE_ARGON2 = True
except ImportError:  # offline-target fallback: stdlib scrypt
    _HAVE_ARGON2 = False

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


def hash_password(password: str) -> str:
    if _HAVE_ARGON2:
        return _ph.hash(password)
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, maxmem=2**26)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("scrypt$"):
        _, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.scrypt(
            password.encode(),
            salt=bytes.fromhex(salt_hex),
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            maxmem=2**26,
        )
        return hmac.compare_digest(dk.hex(), dk_hex)
    if not _HAVE_ARGON2:
        return False
    try:
        return _ph.verify(stored, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


_DUMMY_HASH = hash_password("dummy-password-for-timing")


def burn_password_check(password: str) -> None:
    """Spend comparable time when the account does not exist (limits user enumeration)."""
    verify_password(password, _DUMMY_HASH)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(*, secret: str, user_id: str, company_id: str, minutes: int) -> str:
    now = utcnow()
    payload = {
        "sub": user_id,
        "cid": company_id,
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def create_platform_token(*, secret: str, user_id: str, minutes: int) -> str:
    """Platform-console token. Different ``typ`` and no ``cid``: it can never act as a tenant session."""
    now = utcnow()
    payload = {"sub": user_id, "typ": "platform", "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_platform_token(token: str, secret: str) -> dict | None:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != "platform":
        return None
    return payload


def decode_access_token(token: str, secret: str) -> dict | None:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp", "sub", "cid"]})
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != "access":
        return None
    return payload
