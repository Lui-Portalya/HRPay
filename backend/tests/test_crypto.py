from decimal import Decimal

import pytest
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import text

from app.core import crypto
from app.core.config import Settings
from tests.conftest import fake_clabe, fake_curp, fake_nss, mk_emp, signup


def test_encrypt_roundtrip_and_non_deterministic(app):
    a, b = crypto.encrypt("secret"), crypto.encrypt("secret")
    assert a != b and "secret" not in a
    assert crypto.decrypt(a) == "secret"


def test_sensitive_columns_are_encrypted_at_rest(client, app):
    signup(client)
    curp, nss, clabe = fake_curp(1), fake_nss(1), fake_clabe(1)
    emp = mk_emp(
        client,
        personal={"curp": curp, "nss": nss, "rfc": "TEST000101XXX"},
        payroll={"clabe": clabe, "bank_name": "Test Bank"},
        compensation={"effective_date": "2024-01-15", "daily_salary": "812.50"},
    )
    with app.state.engine.connect() as conn:
        row = conn.execute(text("select curp, rfc, nss, clabe, curp_idx from employees")).one()
        comp = conn.execute(text("select daily_salary from compensation_records")).scalar_one()
    blob = " ".join(str(v) for v in row) + comp
    for secret in (curp, nss, clabe, "TEST000101XXX", "812.50"):
        assert secret not in blob
    # ...but the API returns them to an authorised reader.
    d = client.get(f"/api/employees/{emp['id']}").json()
    assert d["personal"]["curp"] == curp and d["payroll"]["clabe"] == clabe
    assert Decimal(d["payroll"]["current_compensation"]["daily_salary"]) == Decimal("812.50")


def test_blind_index_is_keyed_and_stable(app):
    assert crypto.blind_index("abc") == crypto.blind_index(" ABC ")
    old = crypto.blind_index("abc")
    crypto.configure(Settings(env="test", secret_key="a-different-secret-key-0123456789-xyz"))
    assert crypto.blind_index("abc") != old
    crypto.configure(app.state.settings)


def test_key_rotation_old_ciphertext_still_decrypts(app):
    settings = app.state.settings
    old_key = Fernet.generate_key().decode()
    crypto.configure(Settings(env="test", secret_key=settings.secret_key, encryption_keys=old_key))
    token = crypto.encrypt("rotate-me")
    new_key = Fernet.generate_key().decode()
    crypto.configure(
        Settings(env="test", secret_key=settings.secret_key, encryption_keys=f"{new_key},{old_key}")
    )
    assert crypto.decrypt(token) == "rotate-me"
    crypto.configure(Settings(env="test", secret_key=settings.secret_key, encryption_keys=new_key))
    with pytest.raises(InvalidToken):
        crypto.decrypt(token)
    crypto.configure(settings)
