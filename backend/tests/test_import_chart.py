from tests.conftest import fake_curp, join_as, mk_emp, signup

HEADER = (
    "employee_number,first_name,last_name,work_email,hire_date,department,job_title,manager_employee_number\n"
)
GOOD = HEADER + (
    "T1,Test1,Boss,boss@c1.example.com,2020-01-01,Engineering,Director,\n"
    "T2,Test2,Report,rep@c1.example.com,2021-06-01,Engineering,Engineer,T1\n"
    "T3,Test3,Other,oth@c1.example.com,2022-03-01,Sales,Rep,T2\n"
)


def imp(c, text, **params):
    return c.post(
        "/api/employees/import", params=params, content=text.encode(), headers={"content-type": "text/csv"}
    )


def test_dry_run_writes_nothing(client):
    signup(client)
    r = imp(client, GOOD, create_missing="true")  # dry_run defaults to true
    body = r.json()
    assert r.status_code == 200 and body["dry_run"] and body["valid"] == 3 and body["created"] == 0
    assert client.get("/api/employees").json()["total"] == 0
    assert client.get("/api/departments").json() == []


def test_apply_creates_everything_with_hierarchy(client):
    signup(client)
    body = imp(client, GOOD, dry_run="false", create_missing="true").json()
    assert body["created"] == 3 and body["valid"] == 3
    emps = {e["employee_number"]: e for e in client.get("/api/employees").json()["items"]}
    assert emps["T2"]["manager"]["id"] == emps["T1"]["id"] and emps["T3"]["manager"]["id"] == emps["T2"]["id"]
    assert emps["T1"]["department"]["name"] == "Engineering"
    assert {d["name"] for d in client.get("/api/departments").json()} == {"Engineering", "Sales"}
    assert client.get("/api/audit-logs", params={"action": "employee.imported"}).json()["total"] == 1


def test_unknown_lookup_values_are_errors_unless_create_missing(client):
    signup(client)
    r = imp(client, GOOD, dry_run="false").json()
    assert r["created"] == 0 and r["valid"] == 0
    assert "unknown department: Engineering" in r["rows"][0]["errors"]


def test_all_or_nothing_when_any_row_is_bad(client):
    signup(client)
    csv = GOOD + "T4,Test4,Bad,not-an-email,2022-13-45,Sales,Rep,\n"
    r = imp(client, csv, dry_run="false", create_missing="true").json()
    assert r["created"] == 0 and r["valid"] == 3 and r["total"] == 4
    assert not r["rows"][3]["ok"] and r["rows"][3]["row"] == 5
    assert client.get("/api/employees").json()["total"] == 0


def test_duplicates_within_file_and_against_existing(client):
    signup(client)
    mk_emp(client, employee_number="T1", work_email="boss@c1.example.com")
    r = imp(client, GOOD, create_missing="true").json()
    assert any("already exists" in e for e in r["rows"][0]["errors"])
    dup = HEADER + "D1,A,B,a@c1.example.com,2020-01-01,,,\nD1,C,D,c@c1.example.com,2020-01-01,,,\n"
    r = imp(client, dup).json()
    assert r["rows"][1]["ok"] is False and "D1" in r["rows"][1]["errors"][0]


def test_header_validation(client):
    signup(client)
    r = imp(client, "first_name,salary\nA,100\n").json()
    assert "Missing required column: hire_date" in r["header_errors"]
    assert "Unknown column: salary" in r["header_errors"]


def test_unknown_manager_and_cycle(client):
    signup(client)
    r = imp(client, HEADER + "A1,A,A,,2020-01-01,,,NOPE\n").json()
    assert "unknown manager_employee_number: NOPE" in r["rows"][0]["errors"]
    cyc = HEADER + "C1,A,A,,2020-01-01,,,C2\nC2,B,B,,2020-01-01,,,C1\n"
    r = client.post("/api/employees/import", params={"dry_run": "false"}, content=cyc.encode())
    assert r.status_code == 400 and r.json()["error"]["code"] == "manager_cycle"
    assert client.get("/api/employees").json()["total"] == 0  # rolled back


def test_import_handles_bom_and_personal_columns(client):
    signup(client)
    csv = (
        "﻿employee_number,first_name,last_name,hire_date,curp\n"
        + f"P1,Test,Person,2020-01-01,{fake_curp(11)}\n"
    )
    assert imp(client, csv, dry_run="false").json()["created"] == 1
    e = client.get("/api/employees").json()["items"][0]
    assert client.get(f"/api/employees/{e['id']}").json()["personal"]["curp"] == fake_curp(11)


def test_import_requires_manage_permission_and_utf8(client, new_client):
    signup(client)
    for role in ("employee", "manager", "payroll", "auditor"):
        c, _, _ = join_as(client, new_client, role)
        assert imp(c, GOOD).status_code == 403, role
    r = client.post("/api/employees/import", content="é".encode("latin-1") + b",x\n")
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_encoding"


def test_import_is_tenant_scoped(make_tenant):
    a, _, _ = make_tenant("Alpha")
    b, _, _ = make_tenant("Beta")
    imp(a, GOOD, dry_run="false", create_missing="true")
    # Beta can reuse the same employee numbers and sees none of Alpha's lookups.
    r = imp(b, GOOD, dry_run="false", create_missing="true").json()
    assert r["created"] == 3
    assert b.get("/api/employees").json()["total"] == 3 and a.get("/api/employees").json()["total"] == 3


# ------------------------------------------------------------------ org chart
def test_org_chart_tree(client):
    signup(client)
    imp(client, GOOD, dry_run="false", create_missing="true")
    tree = client.get("/api/org/chart").json()
    assert len(tree) == 1 and tree[0]["full_name"] == "Test1 Boss"
    assert tree[0]["children"][0]["full_name"] == "Test2 Report"
    assert tree[0]["children"][0]["children"][0]["job_title"] == "Rep"


def test_org_chart_excludes_terminated_and_floats_orphans(client):
    signup(client)
    boss, mid, low = mk_emp(client), mk_emp(client), mk_emp(client)
    client.patch(f"/api/employees/{mid['id']}", json={"manager_id": boss["id"]})
    client.patch(f"/api/employees/{low['id']}", json={"manager_id": mid["id"]})
    client.patch(f"/api/employees/{mid['id']}", json={"status": "terminated"})
    tree = client.get("/api/org/chart").json()
    roots = {n["id"] for n in tree}
    assert roots == {boss["id"], low["id"]}  # low lost their manager -> becomes a root


def test_org_chart_visible_to_all_roles_but_isolated(make_tenant, new_client):
    a, _, _ = make_tenant("Alpha")
    b, _, _ = make_tenant("Beta")
    mk_emp(a)
    emp_c, _, _ = join_as(a, new_client, "employee")
    assert len(emp_c.get("/api/org/chart").json()) == 1
    assert b.get("/api/org/chart").json() == []
