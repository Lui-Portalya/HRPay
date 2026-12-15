import os
from datetime import date, timedelta

from tests.conftest import join_as, mk_emp, signup

PDF = b"%PDF-1.4\n% FAKE TEST DOCUMENT\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
HDR = {"content-type": "application/octet-stream"}


def upload(c, emp_id, data=PDF, **params):
    q = {"title": "Contract (FAKE)", "filename": "contract.pdf", "category": "contract", **params}
    return c.post(f"/api/employees/{emp_id}/documents", params=q, content=data, headers=HDR)


def test_upload_list_download_delete(client, app):
    signup(client)
    e = mk_emp(client)
    r = upload(client, e["id"])
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["content_type"] == "application/pdf" and doc["size_bytes"] == len(PDF)
    assert "storage_key" not in doc
    assert client.get(f"/api/employees/{e['id']}/documents").json()[0]["id"] == doc["id"]
    dl = client.get(f"/api/documents/{doc['id']}/download")
    assert dl.status_code == 200 and dl.content == PDF
    assert dl.headers["content-type"] == "application/pdf"
    assert dl.headers["content-disposition"].startswith("attachment")
    assert dl.headers["x-content-type-options"] == "nosniff"
    files_before = sum(len(f) for _, _, f in os.walk(app.state.settings.storage_dir))
    assert files_before == 1
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert sum(len(f) for _, _, f in os.walk(app.state.settings.storage_dir)) == 0
    assert client.get(f"/api/documents/{doc['id']}/download").status_code == 404


def test_type_is_sniffed_not_trusted(client):
    signup(client)
    e = mk_emp(client)
    assert upload(client, e["id"], data=b"just some text", filename="evil.pdf").status_code == 415
    assert upload(client, e["id"], data=b"<script>alert(1)</script>", filename="x.png").status_code == 415
    assert upload(client, e["id"], data=PNG, filename="id.png").json()["content_type"] == "image/png"
    assert upload(client, e["id"], data=b"").status_code == 400


def test_size_limit(client, app):
    signup(client)
    e = mk_emp(client)
    big = PDF + b"0" * app.state.settings.max_upload_bytes
    assert upload(client, e["id"], data=big).status_code == 413


def test_filename_is_sanitised(client):
    signup(client)
    e = mk_emp(client)
    d = upload(client, e["id"], filename="../../etc/pass\x00wd.pdf").json()
    assert "/" not in d["filename"] and "\x00" not in d["filename"]


def test_document_permissions_and_self_access(client, new_client):
    signup(client)
    emp_c, _, email = join_as(client, new_client, "employee")
    mine = mk_emp(client, work_email=email)
    other = mk_emp(client)
    my_doc = upload(client, mine["id"]).json()
    other_doc = upload(client, other["id"]).json()
    # The employee can read their own documents but not others', and cannot upload/delete.
    assert emp_c.get(f"/api/documents/{my_doc['id']}/download").status_code == 200
    assert emp_c.get(f"/api/employees/{mine['id']}/documents").status_code == 200
    assert emp_c.get(f"/api/documents/{other_doc['id']}/download").status_code == 403
    assert emp_c.get(f"/api/employees/{other['id']}/documents").status_code == 403
    assert upload(emp_c, mine["id"]).status_code == 403
    assert emp_c.delete(f"/api/documents/{my_doc['id']}").status_code == 403
    pay, _, _ = join_as(client, new_client, "payroll")
    assert pay.get(f"/api/documents/{other_doc['id']}/download").status_code == 200
    assert upload(pay, other["id"]).status_code == 403
    mgr, _, _ = join_as(client, new_client, "manager")
    assert mgr.get(f"/api/documents/{other_doc['id']}/download").status_code == 403


def test_documents_are_tenant_isolated(make_tenant):
    a, _, _ = make_tenant("Alpha")
    b, _, _ = make_tenant("Beta")
    ea = mk_emp(a)
    doc = upload(a, ea["id"]).json()
    assert b.get(f"/api/documents/{doc['id']}/download").status_code == 404
    assert b.delete(f"/api/documents/{doc['id']}").status_code == 404
    assert upload(b, ea["id"]).status_code == 404
    assert b.get("/api/documents/expiring").json() == []


def test_expiring_documents(client):
    signup(client)
    e = mk_emp(client)
    soon = (date.today() + timedelta(days=10)).isoformat()
    later = (date.today() + timedelta(days=200)).isoformat()
    past = (date.today() - timedelta(days=3)).isoformat()
    upload(client, e["id"], title="Soon", expires_on=soon)
    upload(client, e["id"], title="Later", expires_on=later)
    upload(client, e["id"], title="Past", expires_on=past)
    upload(client, e["id"], title="Never")
    items = client.get("/api/documents/expiring", params={"days": 30}).json()
    assert [(i["title"], i["days_left"]) for i in items] == [("Past", -3), ("Soon", 10)]
    assert items[0]["employee_name"].startswith("Test")
