import pytest

from tests.conftest import fake_clabe, fake_curp, fake_nss, join_as, mk_emp, signup


def test_create_minimal_assigns_number_and_defaults(client):
    signup(client)
    e = mk_emp(client)
    assert e["employee_number"] == "E0001" and e["status"] == "active" and e["employment_type"] == "full_time"
    assert mk_emp(client)["employee_number"] == "E0002"
    assert mk_emp(client, employee_number="X-77")["employee_number"] == "X-77"


def test_create_full_record_with_mexico_fields(client):
    signup(client)
    dept = client.post("/api/departments", json={"name": "People"}).json()
    e = mk_emp(
        client,
        department_id=dept["id"],
        contract_type="indefinite",
        work_schedule="day",
        work_email="Test.Person@Company1.example.com",
        personal={
            "curp": fake_curp(1),
            "rfc": "TEST000101XXX",
            "nss": fake_nss(1),
            "phone": "555-0100",
            "birth_date": "1990-05-17",
            "state": "CDMX",
            "country": "MX",
        },
        payroll={
            "clabe": fake_clabe(1),
            "bank_name": "Test Bank",
            "pay_frequency": "biweekly",
            "infonavit_discount_type": "percentage",
            "infonavit_discount_value": "20",
        },
        compensation={"effective_date": "2024-01-15", "daily_salary": "500.00", "sbc_daily": "523.97"},
    )
    assert e["work_email"] == "test.person@company1.example.com"
    assert e["department"]["name"] == "People"
    assert e["personal"]["curp"] == fake_curp(1) and e["personal"]["nss"] == fake_nss(1)
    assert e["payroll"]["pay_frequency"] == "biweekly"
    assert e["payroll"]["current_compensation"]["daily_salary"] == "500.00"
    assert e["payroll"]["current_compensation"]["sbc_daily"] == "523.97"


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("personal", "curp", "NOTACURP"),
        ("personal", "curp", "HEGG560427MVZRRL05"),
        ("personal", "rfc", "123"),
        ("personal", "nss", "12345678901"),
        ("payroll", "clabe", "002010077777777770"),
    ],
)
def test_invalid_mexican_identifiers_rejected(client, section, field, value):
    signup(client)
    r = client.post(
        "/api/employees",
        json={"first_name": "A", "last_name": "B", "hire_date": "2024-01-01", section: {field: value}},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_required_fields_and_dates(client):
    signup(client)
    assert client.post("/api/employees", json={"first_name": "A"}).status_code == 422
    assert (
        client.post(
            "/api/employees", json={"first_name": "A", "last_name": "B", "hire_date": "not-a-date"}
        ).status_code
        == 422
    )


def test_unique_identifiers_per_company(client, make_tenant):
    signup(client)
    mk_emp(
        client,
        work_email="a@x.example.com",
        employee_number="N1",
        personal={"curp": fake_curp(2), "nss": fake_nss(2)},
    )

    def attempt(**kw):
        return client.post(
            "/api/employees", json={"first_name": "B", "last_name": "B", "hire_date": "2024-01-01", **kw}
        )

    for kw in (
        {"work_email": "A@X.example.com"},
        {"employee_number": "N1"},
        {"personal": {"curp": fake_curp(2)}},
        {"personal": {"nss": fake_nss(2)}},
    ):
        r = attempt(**kw)
        assert r.status_code == 409 and r.json()["error"]["code"] == "duplicate_identifier", kw
    # The same CURP in another company is fine.
    other, _, _ = make_tenant("Other")
    assert (
        other.post(
            "/api/employees",
            json={
                "first_name": "B",
                "last_name": "B",
                "hire_date": "2024-01-01",
                "personal": {"curp": fake_curp(2)},
            },
        ).status_code
        == 201
    )


def test_update_records_history_without_leaking_secrets(client):
    signup(client)
    dept = client.post("/api/departments", json={"name": "Ops"}).json()
    e = mk_emp(client)
    r = client.patch(
        f"/api/employees/{e['id']}",
        json={"last_name": "Renamed", "department_id": dept["id"], "personal": {"curp": fake_curp(3)}},
    )
    assert r.status_code == 200 and r.json()["last_name"] == "Renamed"
    hist = client.get(f"/api/employees/{e['id']}/history").json()
    latest = hist[0]["changes"]
    assert latest["last_name"] == ["Employee", "Renamed"]
    assert latest["department"] == [None, "Ops"]
    assert latest["curp"] == "changed"
    assert fake_curp(3) not in str(hist)
    assert hist[-1]["changes"] == {"event": "created"}
    assert hist[0]["changed_by_email"]


def test_noop_update_creates_no_history(client):
    signup(client)
    e = mk_emp(client)
    client.patch(f"/api/employees/{e['id']}", json={"first_name": e["first_name"]})
    assert len(client.get(f"/api/employees/{e['id']}/history").json()) == 1


def test_required_field_cannot_be_nulled(client):
    signup(client)
    e = mk_emp(client)
    assert client.patch(f"/api/employees/{e['id']}", json={"first_name": None}).status_code == 422
    assert client.patch(f"/api/employees/{e['id']}", json={"hire_date": None}).status_code == 422


def test_termination_and_reactivation(client):
    signup(client)
    e = mk_emp(client)
    r = client.patch(
        f"/api/employees/{e['id']}", json={"status": "terminated", "termination_reason": "Resigned"}
    ).json()
    assert r["status"] == "terminated" and r["termination_date"] and r["termination_reason"] == "Resigned"
    r = client.patch(f"/api/employees/{e['id']}", json={"status": "active"}).json()
    assert r["termination_date"] is None and r["termination_reason"] is None


def test_manager_rules(client):
    signup(client)
    a, b, c = mk_emp(client), mk_emp(client), mk_emp(client)
    assert client.patch(f"/api/employees/{b['id']}", json={"manager_id": a["id"]}).status_code == 200
    assert client.patch(f"/api/employees/{c['id']}", json={"manager_id": b["id"]}).status_code == 200
    for target, mgr in ((a, c), (a, a), (b, c)):
        r = client.patch(f"/api/employees/{target['id']}", json={"manager_id": mgr["id"]})
        assert r.status_code == 400 and r.json()["error"]["code"] == "manager_cycle", (
            target["id"],
            mgr["id"],
        )
    assert client.get(f"/api/employees/{c['id']}").json()["manager"]["id"] == b["id"]


def test_directory_search_filter_and_paging(client):
    signup(client)
    d1 = client.post("/api/departments", json={"name": "D1"}).json()
    mk_emp(
        client, first_name="Alice", last_name="Zed", work_email="alice@x.example.com", department_id=d1["id"]
    )
    mk_emp(client, first_name="Bob", last_name="Young")
    mk_emp(client, first_name="Carol", last_name="Xavier", status="on_leave")
    names = lambda r: [i["last_name"] for i in r.json()["items"]]  # noqa: E731
    assert names(client.get("/api/employees")) == ["Xavier", "Young", "Zed"]  # sorted by last name
    assert names(client.get("/api/employees", params={"q": "alice"})) == ["Zed"]
    assert names(client.get("/api/employees", params={"q": "ALICE zed"})) == ["Zed"]
    assert names(client.get("/api/employees", params={"q": "x.example.com"})) == ["Zed"]
    assert names(client.get("/api/employees", params={"department_id": d1["id"]})) == ["Zed"]
    assert names(client.get("/api/employees", params={"status": "on_leave"})) == ["Xavier"]
    page = client.get("/api/employees", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 3 and len(page["items"]) == 1


def test_list_never_exposes_sensitive_fields(client):
    signup(client)
    mk_emp(client, personal={"curp": fake_curp(4)}, payroll={"clabe": fake_clabe(4)})
    item = client.get("/api/employees").json()["items"][0]
    assert not {"personal", "payroll", "curp", "clabe", "personal_email", "phone"} & set(item)


# ------------------------------------------------------------------ section-level access
def test_detail_sections_depend_on_role(client, new_client):
    signup(client)
    e = mk_emp(
        client,
        personal={"curp": fake_curp(5)},
        payroll={"clabe": fake_clabe(5)},
        compensation={"effective_date": "2024-01-01", "daily_salary": "400"},
    )
    expect = {  # role -> (sees personal, sees payroll)
        "hr_admin": (True, True),
        "payroll": (True, True),
        "manager": (False, False),
        "employee": (False, False),
        "auditor": (False, False),
    }
    for role, (personal, payroll) in expect.items():
        c, _, _ = join_as(client, new_client, role)
        d = c.get(f"/api/employees/{e['id']}").json()
        assert (d["personal"] is not None, d["payroll"] is not None) == (personal, payroll), role
        assert d["access"]["personal"] == personal and d["access"]["payroll"] == payroll
        assert "curp" not in str(d) or personal


def test_write_permissions(client, new_client):
    signup(client)
    e = mk_emp(client)
    body = {"first_name": "X", "last_name": "Y", "hire_date": "2024-01-01"}
    for role in ("manager", "employee", "payroll", "auditor"):
        c, _, _ = join_as(client, new_client, role)
        assert c.post("/api/employees", json=body).status_code == 403, role
        assert c.patch(f"/api/employees/{e['id']}", json={"last_name": "Z"}).status_code == 403, role
        assert c.get(f"/api/employees/{e['id']}/history").status_code == 403, role
    hr, _, _ = join_as(client, new_client, "hr_admin")
    assert hr.post("/api/employees", json=body).status_code == 201


def test_payroll_role_can_manage_compensation_only(client, new_client):
    signup(client)
    e = mk_emp(client)
    pay, _, _ = join_as(client, new_client, "payroll")
    r = pay.post(
        f"/api/employees/{e['id']}/compensation", json={"effective_date": "2024-02-01", "daily_salary": "600"}
    )
    assert r.status_code == 201
    assert pay.get(f"/api/employees/{e['id']}/compensation").status_code == 200
    emp_c, _, _ = join_as(client, new_client, "employee")
    assert (
        emp_c.post(
            f"/api/employees/{e['id']}/compensation",
            json={"effective_date": "2024-02-01", "daily_salary": "1"},
        ).status_code
        == 403
    )
    assert emp_c.get(f"/api/employees/{e['id']}/compensation").status_code == 403


def test_self_service_sees_own_full_record_only(client, new_client):
    signup(client)
    emp_client, me, email = join_as(client, new_client, "employee")
    mine = mk_emp(
        client,
        work_email=email,
        personal={"curp": fake_curp(6)},
        payroll={"clabe": fake_clabe(6)},
        compensation={"effective_date": "2024-01-01", "daily_salary": "300"},
    )
    other = mk_emp(client, personal={"curp": fake_curp(7)})
    assert me["employee_id"] is None  # token issued before the record existed
    assert emp_client.get("/api/auth/me").json()["employee_id"] == mine["id"]  # auto-linked by work email
    own = emp_client.get("/api/employees/me").json()
    assert (
        own["personal"]["curp"] == fake_curp(6)
        and own["payroll"]["current_compensation"]["daily_salary"] == "300.00"
    )
    assert own["access"]["is_self"] and not own["access"]["manage"]
    theirs = emp_client.get(f"/api/employees/{other['id']}").json()
    assert theirs["personal"] is None and theirs["payroll"] is None
    assert emp_client.get(f"/api/employees/{other['id']}/compensation").status_code == 403
    assert emp_client.get(f"/api/employees/{mine['id']}/compensation").status_code == 200
    assert emp_client.patch(f"/api/employees/{mine['id']}", json={"first_name": "Hax"}).status_code == 403


def test_link_and_unlink_user(client, new_client):
    signup(client)
    emp_client, _, _ = join_as(client, new_client, "employee")
    e = mk_emp(client)
    member_user = next(
        m["user_id"] for m in client.get("/api/users").json()["items"] if m["role"] == "employee"
    )
    assert emp_client.get("/api/employees/me").status_code == 404
    assert (
        client.post(f"/api/employees/{e['id']}/link-user", json={"user_id": member_user}).status_code == 200
    )
    assert emp_client.get("/api/employees/me").status_code == 200
    e2 = mk_emp(client)
    r = client.post(f"/api/employees/{e2['id']}/link-user", json={"user_id": member_user})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_linked"
    assert client.post(f"/api/employees/{e['id']}/link-user", json={"user_id": None}).status_code == 200
    assert emp_client.get("/api/employees/me").status_code == 404
    r = client.post(
        f"/api/employees/{e['id']}/link-user", json={"user_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert r.status_code == 422


def test_compensation_history_and_current(client):
    signup(client)
    e = mk_emp(client)
    for date, salary in (("2023-01-01", "300"), ("2024-01-01", "350"), ("2999-01-01", "9999")):
        assert (
            client.post(
                f"/api/employees/{e['id']}/compensation",
                json={"effective_date": date, "daily_salary": salary},
            ).status_code
            == 201
        )
    hist = client.get(f"/api/employees/{e['id']}/compensation").json()
    assert [h["daily_salary"] for h in hist] == ["9999.00", "350.00", "300.00"]
    cur = client.get(f"/api/employees/{e['id']}").json()["payroll"]["current_compensation"]
    assert cur["daily_salary"] == "350.00"  # future-dated raise is not current yet
    assert (
        client.post(
            f"/api/employees/{e['id']}/compensation",
            json={"effective_date": "2024-01-01", "daily_salary": "0"},
        ).status_code
        == 422
    )


def test_emergency_contacts(client, new_client):
    signup(client)
    e = mk_emp(client)
    r = client.put(
        f"/api/employees/{e['id']}/emergency-contacts",
        json={"contacts": [{"name": "Test Contact", "relationship": "Sibling", "phone": "555-0101"}]},
    )
    assert r.status_code == 200 and r.json()[0]["relationship"] == "Sibling"
    assert (
        client.get(f"/api/employees/{e['id']}").json()["personal"]["emergency_contacts"][0]["name"]
        == "Test Contact"
    )
    client.put(f"/api/employees/{e['id']}/emergency-contacts", json={"contacts": []})
    assert client.get(f"/api/employees/{e['id']}").json()["personal"]["emergency_contacts"] == []
    emp_c, _, _ = join_as(client, new_client, "employee")
    assert emp_c.put(f"/api/employees/{e['id']}/emergency-contacts", json={"contacts": []}).status_code == 403


def test_audit_log_never_contains_salary_or_ids(client):
    signup(client)
    mk_emp(
        client,
        personal={"curp": fake_curp(8)},
        compensation={"effective_date": "2024-01-01", "daily_salary": "777.77"},
    )
    blob = str(client.get("/api/audit-logs", params={"limit": 200}).json())
    assert "777.77" not in blob and fake_curp(8) not in blob
    assert "employee.created" in blob and "compensation.added" in blob


# ------------------------------------------------------------------ tenancy
def test_employee_endpoints_are_tenant_isolated(make_tenant):
    a, _, _ = make_tenant("Alpha")
    b, _, _ = make_tenant("Beta")
    dept = a.post("/api/departments", json={"name": "Alpha Dept"}).json()
    ea = mk_emp(a, department_id=dept["id"], personal={"curp": fake_curp(9)})
    eb = mk_emp(b)
    assert b.get("/api/employees").json()["total"] == 1
    assert a.get("/api/employees").json()["total"] == 1
    for method, path, kw in (
        ("get", f"/api/employees/{ea['id']}", {}),
        ("patch", f"/api/employees/{ea['id']}", {"json": {"first_name": "Hax"}}),
        ("get", f"/api/employees/{ea['id']}/history", {}),
        ("get", f"/api/employees/{ea['id']}/compensation", {}),
        (
            "post",
            f"/api/employees/{ea['id']}/compensation",
            {"json": {"effective_date": "2024-01-01", "daily_salary": "1"}},
        ),
        ("get", f"/api/employees/{ea['id']}/documents", {}),
        ("put", f"/api/employees/{ea['id']}/emergency-contacts", {"json": {"contacts": []}}),
        ("post", f"/api/employees/{ea['id']}/link-user", {"json": {"user_id": None}}),
    ):
        assert getattr(b, method)(path, **kw).status_code == 404, (method, path)
    # cross-tenant references are rejected, not silently accepted
    for field, val in (("department_id", dept["id"]), ("manager_id", ea["id"])):
        r = b.patch(f"/api/employees/{eb['id']}", json={field: val})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_reference", field
    assert a.get(f"/api/employees/{ea['id']}").json()["first_name"] == ea["first_name"]
