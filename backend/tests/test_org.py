import pytest

from tests.conftest import join_as, mk_emp, signup

CATALOGS = [
    ("/api/departments", {"name": "Engineering", "code": "ENG"}, {"name": "Engineering 2"}, "name"),
    ("/api/locations", {"name": "HQ", "city": "CDMX", "state": "CDMX"}, {"name": "HQ2"}, "name"),
    ("/api/cost-centers", {"code": "CC-1", "name": "Ops"}, {"code": "CC-2", "name": "Ops 2"}, "code"),
    ("/api/job-titles", {"name": "Engineer", "level": "L3"}, {"name": "Senior Engineer"}, "name"),
]


@pytest.mark.parametrize(("path", "body", "update", "uniq"), CATALOGS)
def test_catalog_crud(client, path, body, update, uniq):
    signup(client)
    r = client.post(path, json=body)
    assert r.status_code == 201, r.text
    item = r.json()
    assert client.get(path).json()[0]["id"] == item["id"]
    # duplicate (case-insensitive) is a conflict
    dup = dict(body, **{uniq: body[uniq].lower()})
    assert client.post(path, json=dup).status_code == 409
    r = client.patch(f"{path}/{item['id']}", json={**body, **update})
    assert r.status_code == 200
    assert client.delete(f"{path}/{item['id']}").status_code == 204
    assert client.get(path).json() == []


@pytest.mark.parametrize(("path", "body", "update", "uniq"), CATALOGS)
def test_catalog_permissions(client, new_client, path, body, update, uniq):
    signup(client)
    emp, _, _ = join_as(client, new_client, "employee")
    hr, _, _ = join_as(client, new_client, "hr_admin")
    assert emp.get(path).status_code == 200  # everyone can read the structure
    assert emp.post(path, json=body).status_code == 403
    assert hr.post(path, json=body).status_code == 201


def test_cannot_delete_catalog_entries_in_use(client):
    signup(client)
    dept = client.post("/api/departments", json={"name": "Sales"}).json()
    loc = client.post("/api/locations", json={"name": "HQ"}).json()
    title = client.post("/api/job-titles", json={"name": "Rep"}).json()
    cc = client.post("/api/cost-centers", json={"code": "C1", "name": "C1"}).json()
    mk_emp(
        client,
        department_id=dept["id"],
        location_id=loc["id"],
        job_title_id=title["id"],
        cost_center_id=cc["id"],
    )
    for path, obj in (("departments", dept), ("locations", loc), ("job-titles", title), ("cost-centers", cc)):
        r = client.delete(f"/api/{path}/{obj['id']}")
        assert r.status_code == 409 and r.json()["error"]["code"] == "in_use", path


def test_department_hierarchy_and_cycles(client):
    signup(client)
    a = client.post("/api/departments", json={"name": "A"}).json()
    b = client.post("/api/departments", json={"name": "B", "parent_id": a["id"]}).json()
    c = client.post("/api/departments", json={"name": "C", "parent_id": b["id"]}).json()
    # A under C would create A -> C -> B -> A
    r = client.patch(f"/api/departments/{a['id']}", json={"name": "A", "parent_id": c["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "department_cycle"
    r = client.patch(f"/api/departments/{a['id']}", json={"name": "A", "parent_id": a["id"]})
    assert r.status_code == 409
    assert client.delete(f"/api/departments/{a['id']}").status_code == 409  # has children


def test_catalogs_are_tenant_isolated(make_tenant):
    a, _, _ = make_tenant("Alpha")
    b, _, _ = make_tenant("Beta")
    dept = a.post("/api/departments", json={"name": "Secret Dept"}).json()
    assert b.get("/api/departments").json() == []
    assert b.patch(f"/api/departments/{dept['id']}", json={"name": "Hacked"}).status_code == 404
    assert b.delete(f"/api/departments/{dept['id']}").status_code == 404
    # B cannot use A's department as a parent, and the same name is allowed in B.
    assert b.post("/api/departments", json={"name": "X", "parent_id": dept["id"]}).status_code == 422
    assert b.post("/api/departments", json={"name": "Secret Dept"}).status_code == 201
