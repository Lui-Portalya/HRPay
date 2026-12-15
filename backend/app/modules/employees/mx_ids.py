"""Format + check-digit validators for Mexican identifiers. Pure functions, no I/O.

CURP and NSS/CLABE check digits are verified; RFC is format-only (the SAT homoclave check digit
is not validated here). Authoritative verification against RENAPO/SAT/IMSS is out of scope.
"""

import re

_CURP_DICT = "0123456789ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"
_CURP_RE = re.compile(
    r"^[A-Z][AEIOUX][A-Z]{2}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])[HMX]"
    r"(AS|BC|BS|CC|CL|CM|CS|CH|DF|DG|GT|GR|HG|JC|MC|MN|MS|NT|NL|OC|PL|QT|QR|SP|SL|SR|TC|TS|TL|VZ|YN|ZS|NE)"
    r"[B-DF-HJ-NP-TV-Z]{3}[0-9A-Z]\d$"
)
_RFC_RE = re.compile(r"^[A-ZÑ&]{3,4}\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])[A-Z0-9]{3}$")


def curp_check_digit(first17: str) -> int:
    total = sum(_CURP_DICT.index(c) * (18 - i) for i, c in enumerate(first17))
    return (10 - total % 10) % 10


def is_valid_curp(value: str) -> bool:
    v = value.upper()
    if not _CURP_RE.match(v):
        return False
    try:
        return curp_check_digit(v[:17]) == int(v[17])
    except ValueError:
        return False


def is_valid_rfc(value: str) -> bool:
    return bool(_RFC_RE.match(value.upper()))


def nss_check_digit(first10: str) -> int:
    total = 0
    for i, ch in enumerate(first10):
        prod = int(ch) * (1 if i % 2 == 0 else 2)
        total += prod - 9 if prod > 9 else prod
    return (10 - total % 10) % 10


def is_valid_nss(value: str) -> bool:
    return bool(re.fullmatch(r"\d{11}", value)) and nss_check_digit(value[:10]) == int(value[10])


def clabe_check_digit(first17: str) -> int:
    weights = (3, 7, 1)
    total = sum((int(d) * weights[i % 3]) % 10 for i, d in enumerate(first17))
    return (10 - total % 10) % 10


def is_valid_clabe(value: str) -> bool:
    return bool(re.fullmatch(r"\d{18}", value)) and clabe_check_digit(value[:17]) == int(value[17])
