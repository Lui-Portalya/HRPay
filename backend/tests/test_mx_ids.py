import pytest

from app.modules.employees import mx_ids
from tests.conftest import fake_clabe, fake_curp, fake_nss


def test_known_public_samples():
    assert mx_ids.is_valid_curp("HEGG560427MVZRRL04")  # RENAPO documentation example
    assert mx_ids.is_valid_clabe("002010077777777771")  # widely used sample CLABE


@pytest.mark.parametrize("n", range(0, 36, 5))
def test_generated_fakes_validate(n):
    assert mx_ids.is_valid_curp(fake_curp(n))
    assert mx_ids.is_valid_nss(fake_nss(n))
    assert mx_ids.is_valid_clabe(fake_clabe(n))


@pytest.mark.parametrize(
    "bad", ["", "HEGG560427MVZRRL05", "hegg560427mvzrrl0", "HEGG561327MVZRRL04", "TEST000101HXXXXX00"]
)
def test_bad_curps(bad):
    assert not mx_ids.is_valid_curp(bad)


def test_curp_is_case_insensitive():
    assert mx_ids.is_valid_curp("hegg560427mvzrrl04")


def test_rfc_formats():
    assert mx_ids.is_valid_rfc("TEST000101XXX")  # persona fisica
    assert mx_ids.is_valid_rfc("TES000101XXX")  # persona moral
    assert not mx_ids.is_valid_rfc("TEST001301XXX")  # month 13
    assert not mx_ids.is_valid_rfc("12345")


def test_nss_check_digit_detects_typos():
    good = fake_nss(7)
    bad = good[:-1] + str((int(good[-1]) + 1) % 10)
    assert not mx_ids.is_valid_nss(bad)
    assert not mx_ids.is_valid_nss("123")
    assert not mx_ids.is_valid_nss("1234567890a")


def test_clabe_detects_typos():
    good = fake_clabe(3)
    assert not mx_ids.is_valid_clabe(good[:-1] + str((int(good[-1]) + 1) % 10))
    assert not mx_ids.is_valid_clabe(good[:-2])
