from app.core.cookies import ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE
from app.core.security import create_access_token
from tests.conftest import PASSWORD, signup


def test_signup_sets_cookies_and_owner_role(client):
    me, email = signup(client)
    assert me["role"] == "owner"
    assert me["user"]["email"] == email
    assert "users:manage" in me["permissions"]
    for name in (ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE):
        assert client.cookies.get(name)
    assert client.get("/api/auth/me").json()["company"]["name"] == "Acme"


def test_signup_duplicate_email(client, new_client):
    _, email = signup(client)
    r = new_client().post(
        "/api/auth/signup",
        json={
            "company_name": "Other",
            "full_name": "x",
            "email": email.upper(),
            "password": PASSWORD,
        },
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


def test_weak_password_rejected(client):
    r = client.post(
        "/api/auth/signup",
        json={"company_name": "Acme", "full_name": "x", "email": "a@b.com", "password": "short"},
    )
    assert r.status_code == 422


def test_login_and_logout(client, new_client):
    _, email = signup(client)
    c2 = new_client()
    assert c2.get("/api/auth/me").status_code == 401
    r = c2.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200
    assert c2.get("/api/auth/me").status_code == 200
    assert c2.post("/api/auth/logout").status_code == 204
    assert c2.get("/api/auth/me").status_code == 401


def test_login_wrong_password_and_unknown_user_same_error(client, new_client):
    _, email = signup(client)
    c2 = new_client()
    a = c2.post("/api/auth/login", json={"email": email, "password": "wrong-password"})
    b = c2.post("/api/auth/login", json={"email": "ghost@example.com", "password": "wrong-password"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_login_throttle(client, new_client):
    _, email = signup(client)
    c2 = new_client()
    for _ in range(5):
        assert c2.post("/api/auth/login", json={"email": email, "password": "bad-bad-bad"}).status_code == 401
    r = c2.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 429


def test_refresh_rotates_and_detects_reuse(client, new_client):
    _, email = signup(client)
    c2 = new_client()
    c2.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    old_refresh = c2.cookies.get(REFRESH_COOKIE)
    assert c2.post("/api/auth/refresh").status_code == 200
    new_refresh = c2.cookies.get(REFRESH_COOKIE)
    assert new_refresh != old_refresh
    # Replay the stolen (already rotated) token -> whole family revoked.
    c2.cookies.set(REFRESH_COOKIE, old_refresh, path="/api/auth")
    assert c2.post("/api/auth/refresh").status_code == 401
    c2.cookies.set(REFRESH_COOKIE, new_refresh, path="/api/auth")
    assert c2.post("/api/auth/refresh").status_code == 401


def test_refresh_requires_csrf(client):
    signup(client)
    client.headers.pop("X-CSRF-Token", None)
    csrf = client.cookies.get(CSRF_COOKIE)
    r = super(type(client), client).request("POST", "/api/auth/refresh")  # bypass auto header
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    assert csrf


def test_cookie_auth_unsafe_method_requires_csrf(client):
    signup(client)
    r = super(type(client), client).request("PATCH", "/api/company", json={"name": "Hax"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    assert client.patch("/api/company", json={"name": "Renamed Co"}).status_code == 200


def test_bearer_token_works_without_csrf(app, client, new_client, settings):
    me, _ = signup(client)
    token = create_access_token(
        secret=settings.secret_key,
        user_id=me["user"]["id"],
        company_id=me["company"]["id"],
        minutes=5,
    )
    c2 = new_client()
    r = c2.patch("/api/company", json={"name": "Via Bearer"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200 and r.json()["name"] == "Via Bearer"


def test_garbage_token_is_401(client):
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_password_reset_flow(client, new_client):
    _, email = signup(client)
    c2 = new_client()
    r = c2.post("/api/auth/password-reset/request", json={"email": email})
    token = r.json()["reset_url"].split("token=")[1]
    # Unknown email looks identical (no enumeration).
    r2 = c2.post("/api/auth/password-reset/request", json={"email": "ghost@example.com"})
    assert r2.status_code == 200 and r2.json()["reset_url"] is None
    assert (
        c2.post(
            "/api/auth/password-reset/confirm",
            json={"token": token, "password": "brand-new-password"},
        ).status_code
        == 204
    )
    assert c2.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    assert (
        c2.post("/api/auth/login", json={"email": email, "password": "brand-new-password"}).status_code == 200
    )
    # Token is single-use and old sessions are dead.
    assert (
        c2.post(
            "/api/auth/password-reset/confirm",
            json={"token": token, "password": "another-new-password"},
        ).status_code
        == 400
    )
    assert client.get("/api/auth/me").status_code == 200  # access JWT still valid until expiry
    assert client.post("/api/auth/refresh").status_code == 401  # but refresh was revoked


def test_switch_company(client, new_client):
    me, email = signup(client, company="First Co")
    # Same person gets invited to a second company.
    other = new_client()
    other_me, _ = signup(other, company="Second Co")
    r = other.post("/api/invitations", json={"email": email, "role": "manager"})
    token = r.json()["accept_url"].split("token=")[1]
    r = client.post("/api/auth/accept-invite", json={"token": token, "password": PASSWORD})
    assert r.status_code == 200 and r.json()["company"]["name"] == "Second Co"
    assert {m["company_name"] for m in r.json()["memberships"]} == {"First Co", "Second Co"}
    r = client.post("/api/auth/switch-company", json={"company_id": me["company"]["id"]})
    assert r.status_code == 200 and r.json()["company"]["name"] == "First Co"
    assert r.json()["role"] == "owner"
    r = client.post("/api/auth/switch-company", json={"company_id": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 403
