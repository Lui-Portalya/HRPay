import os
import uuid
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.cookies import CSRF_COOKIE, CSRF_HEADER
from app.main import create_app
from app.models import Base

PASSWORD = "correct-horse-battery"


class Client(TestClient):
    """TestClient that behaves like the browser app: echoes the CSRF cookie in the header."""

    def request(self, method, url, **kwargs):  # type: ignore[override]
        csrf = self.cookies.get(CSRF_COOKIE)
        if csrf and method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault(CSRF_HEADER, csrf)
            kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


@pytest.fixture
def settings(tmp_path) -> Settings:
    url = os.environ.get("HRPAY_TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/test.db"
    return Settings(
        env="test",
        database_url=url,
        secret_key="test-secret-key-0123456789-abcdefghij",
        expose_links=True,
        storage_dir=str(tmp_path / "files"),
        login_max_attempts=5,
    )


@pytest.fixture
def app(settings):
    application = create_app(settings)
    engine = application.state.engine
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield application
    engine.dispose()


@pytest.fixture
def client(app) -> Iterator[Client]:
    with Client(app) as c:
        yield c


@pytest.fixture
def new_client(app) -> Iterator[Callable[[], Client]]:
    made: list[Client] = []

    def factory() -> Client:
        c = Client(app)
        c.__enter__()
        made.append(c)
        return c

    yield factory
    for c in made:
        c.__exit__(None, None, None)


def signup(c: Client, company: str = "Acme", email: str | None = None, name: str = "Ann Owner"):
    email = email or f"owner-{uuid.uuid4().hex[:8]}@example.com"
    r = c.post(
        "/api/auth/signup",
        json={"company_name": company, "full_name": name, "email": email, "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    return r.json(), email


def invite_and_join(owner: Client, joiner: Client, role: str, email: str | None = None):
    """Owner invites `email` as `role`; `joiner` accepts (creating the account)."""
    email = email or f"{role}-{uuid.uuid4().hex[:8]}@example.com"
    r = owner.post("/api/invitations", json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    token = r.json()["accept_url"].split("token=")[1]
    r = joiner.post(
        "/api/auth/accept-invite",
        json={"token": token, "full_name": f"{role} person", "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return r.json(), email


@pytest.fixture
def make_tenant(new_client):
    """Creates a company with an owner; returns (client, me_json, email)."""

    def _make(name: str = "Acme"):
        c = new_client()
        me, email = signup(c, company=name)
        return c, me, email

    return _make


# ------------------------------------------------------------------ Phase 2 helpers
from app.modules.employees import mx_ids  # noqa: E402

_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def fake_curp(n: int) -> str:
    base = "TEST000101HNEXXX" + _ALNUM[n % 36]
    return base + str(mx_ids.curp_check_digit(base))


def fake_nss(n: int) -> str:
    base = f"{n:010d}"
    return base + str(mx_ids.nss_check_digit(base))


def fake_clabe(n: int) -> str:
    base = f"000000{n:011d}"
    return base + str(mx_ids.clabe_check_digit(base))


_counter = {"n": 0}


def mk_emp(c, **overrides):
    """Creates an employee through the API (as the client's user) and returns the JSON."""
    _counter["n"] += 1
    n = _counter["n"]
    body = {"first_name": f"Test{n}", "last_name": "Employee", "hire_date": "2024-01-15"}
    body.update(overrides)
    r = c.post("/api/employees", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def join_as(owner, new_client, role):
    c = new_client()
    me, email = invite_and_join(owner, c, role)
    return c, me, email
