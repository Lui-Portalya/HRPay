import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    verify_password,
)


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_password_hash_roundtrip():
    h = hash_password("s3cret-pass-word")
    assert h != "s3cret-pass-word"
    assert verify_password("s3cret-pass-word", h)
    assert not verify_password("wrong", h)


def test_scrypt_fallback_format_verifies():
    import hashlib
    import secrets

    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(b"pw-pw-pw-pw", salt=salt, n=2**14, r=8, p=1, maxmem=2**26)
    assert verify_password("pw-pw-pw-pw", f"scrypt${salt.hex()}${dk.hex()}")


def test_jwt_roundtrip_and_tamper():
    t = create_access_token(secret="k" * 40, user_id="u", company_id="c", minutes=5)
    assert decode_access_token(t, "k" * 40)["cid"] == "c"
    assert decode_access_token(t, "x" * 40) is None
    assert decode_access_token(t + "x", "k" * 40) is None


def test_expired_jwt_rejected():
    t = create_access_token(secret="k" * 40, user_id="u", company_id="c", minutes=-1)
    assert decode_access_token(t, "k" * 40) is None


def test_token_hash_is_stable_and_hex():
    assert hash_token("a") == hash_token("a") and len(hash_token("a")) == 64


def test_production_settings_guard():
    with pytest.raises(ValueError):
        Settings(env="production")
    with pytest.raises(ValueError):  # encryption keys are mandatory in production
        Settings(env="production", secret_key="s" * 40, cookie_secure=True)
    Settings(env="production", secret_key="s" * 40, cookie_secure=True, encryption_keys="k" * 43 + "=")


def test_validation_error_shape(client):
    r = client.post("/api/auth/signup", json={"email": "nope"})
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "validation_error" and body["details"]
