import importlib
import sys
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter


writer = PdfWriter()
writer.add_blank_page(width=72, height=72)
pdf_bytes = BytesIO()
writer.write(pdf_bytes)
PDF = pdf_bytes.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("RESUME_DIR", str(tmp_path / "resumes"))
    sys.modules.pop("app.main", None)
    module = importlib.import_module("app.main")
    with TestClient(module.app) as client:
        yield client
    module.engine.dispose()


def register_and_login(client, email):
    credentials = {"email": email, "password": "a secure password"}
    assert client.post("/api/register", json=credentials).status_code == 201
    assert client.post("/api/login", json=credentials).status_code == 200


def upload(client, name="resume.pdf", content=PDF, content_type="application/pdf"):
    return client.post("/api/resumes", files={"file": (name, content, content_type)})


def test_accounts_profile_isolation_and_official_selection(client):
    register_and_login(client, "first@example.com")
    assert client.get("/api/profile").json()["official_resume_id"] is None
    assert client.put("/api/profile", json={"country": "Colombia", "comments": "private", "instructions": "remote"}).status_code == 200
    first = upload(client).json()["id"]
    second = upload(client, "second.pdf").json()["id"]
    assert client.put(f"/api/resumes/{first}/official").status_code == 200
    assert client.put(f"/api/resumes/{second}/official").status_code == 200
    assert [r["id"] for r in client.get("/api/resumes").json() if r["official"]] == [second]
    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/profile").status_code == 401
    register_and_login(client, "second@example.com")
    assert client.get("/api/profile").json()["comments"] == ""
    assert client.get("/api/resumes").json() == []
    assert client.get(f"/api/resumes/{first}").status_code == 404
    assert client.put(f"/api/resumes/{first}/official").status_code == 404
    client.post("/api/logout")
    assert client.post("/api/login", json={"email":"first@example.com", "password":"a secure password"}).status_code == 200
    assert client.get("/api/profile").json()["comments"] == "private"
    assert client.get(f"/api/resumes/{first}").content == PDF


def test_invalid_uploads_and_credentials(client):
    register_and_login(client, "first@example.com")
    assert upload(client, "bad.txt", b"text", "text/plain").status_code == 400
    assert upload(client, content=b"not a pdf").status_code == 400
    assert upload(client, content=b"%PDF-1.4\nexample\n%%EOF\n").status_code == 400
    assert upload(client, content=b"%PDF-" + b"x" * (10 * 1024 * 1024)).status_code == 400
    assert client.get("/api/resumes").json() == []
    assert client.post("/api/register", json={"email":"first@example.com", "password":"another password"}).status_code == 409
    assert client.post("/api/login", json={"email":"first@example.com", "password":"wrong password"}).status_code == 401
