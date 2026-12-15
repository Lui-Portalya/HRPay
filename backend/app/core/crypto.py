"""Field-level encryption for sensitive HR data + blind indexes for uniqueness checks.

* Values are Fernet-encrypted (AES-128-CBC + HMAC) before they reach the database.
* ``blind_index`` is a keyed HMAC so we can enforce "one CURP per company" without storing the CURP
  in plaintext. Rotating the blind-index key requires re-indexing, so it is configured separately.
* Encrypted columns cannot be sorted/filtered in SQL by design.
"""

import base64
import hashlib
import hmac
from decimal import Decimal

from cryptography.fernet import Fernet, MultiFernet
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from app.core.config import Settings

_state: dict[str, object] = {}


def _derive_fernet_key(secret: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(b"hrpay-enc|" + secret.encode()).digest()).decode()


def configure(settings: Settings) -> None:
    keys = [k.strip() for k in settings.encryption_keys.split(",") if k.strip()]
    if not keys:
        keys = [_derive_fernet_key(settings.secret_key)]
    _state["fernet"] = MultiFernet([Fernet(k.encode()) for k in keys])
    blind = settings.blind_index_key or settings.secret_key
    _state["blind"] = hashlib.sha256(b"hrpay-blind|" + blind.encode()).digest()


def _fernet() -> MultiFernet:
    f = _state.get("fernet")
    if f is None:
        raise RuntimeError("crypto not configured; create_app() calls crypto.configure(settings)")
    return f  # type: ignore[return-value]


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def blind_index(value: str) -> str:
    key = _state["blind"]
    return hmac.new(key, value.strip().upper().encode(), hashlib.sha256).hexdigest()  # type: ignore[arg-type,call-overload]


class EncryptedString(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt(value)

    def process_result_value(self, value, dialect):
        return None if value is None else decrypt(value)


class EncryptedDecimal(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt(str(Decimal(value)))

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(decrypt(value))
