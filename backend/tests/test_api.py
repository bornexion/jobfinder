import importlib
import sys
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


writer = PdfWriter()
writer.add_blank_page(width=72, height=72)
pdf_bytes = BytesIO()
writer.write(pdf_bytes)
PDF = pdf_bytes.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("RESUME_DIR", str(tmp_path / "resumes"))
    monkeypatch.setenv("PROVIDER_SECRET_DIR", str(tmp_path / "provider-secrets"))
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


def text_pdf(text):
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(f'BT /F1 12 Tf 10 100 Td ({text}) Tj ET'.encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_search_context_is_private_and_handles_each_resume(client):
    assert client.get('/api/search-context').status_code == 401
    register_and_login(client, 'first@example.com')
    assert client.get('/api/search-context').status_code == 409
    client.put('/api/profile', json={'country': 'Colombia', 'comments': 'private comment', 'instructions': 'remote'})
    official = upload(client, 'official.pdf', text_pdf('Official experience')).json()['id']
    supporting = upload(client, 'support.pdf', text_pdf('Supporting experience')).json()['id']
    empty = upload(client, 'empty.pdf').json()['id']
    broken = upload(client, 'broken.pdf').json()['id']
    client.put(f'/api/resumes/{official}/official')
    module = sys.modules['app.main']
    with module.SessionLocal() as db:
        record = db.get(module.Resume, broken)
        module.store.delete(record.storage_key)
    response = client.get('/api/search-context')
    assert response.headers['cache-control'] == 'private, no-store'
    result = response.json()
    assert (result['country'], result['comments'], result['instructions']) == ('Colombia', 'private comment', 'remote')
    resumes = {r['id']: r for r in result['resumes']}
    assert resumes[official]['role'] == 'official' and 'Official experience' in resumes[official]['text']
    assert resumes[supporting]['role'] == 'supporting' and 'Supporting experience' in resumes[supporting]['text']
    assert resumes[empty]['status'] == 'empty'
    assert resumes[broken]['status'] == 'unavailable' and resumes[broken]['text'] == ''
    client.post('/api/logout')
    register_and_login(client, 'second@example.com')
    own = upload(client, 'own.pdf').json()['id']
    client.put(f'/api/resumes/{own}/official')
    other = client.get('/api/search-context').json()
    assert other['comments'] == '' and [r['id'] for r in other['resumes']] == [own]


def test_search_context_rejects_compressed_stream_bomb(client):
    import zlib
    from pypdf.generic import EncodedStreamObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=72, height=72)
    stream = EncodedStreamObject()
    stream._data = zlib.compress(b' ' * (11 * 1024 * 1024))
    stream[NameObject('/Filter')] = NameObject('/FlateDecode')
    page[NameObject('/Contents')] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    register_and_login(client, 'bomb@example.com')
    resume = upload(client, content=output.getvalue()).json()['id']
    client.put(f'/api/resumes/{resume}/official')
    assert client.get('/api/search-context').json()['resumes'][0]['status'] == 'unavailable'


def test_preferences_persist_validate_and_remain_private(client):
    assert client.get('/api/search-preferences').status_code == 401
    register_and_login(client, 'preferences@example.com')
    defaults = client.get('/api/search-preferences').json()
    assert defaults == {'modality': '', 'city': '', 'schedule': '', 'contract': '', 'language': '', 'threshold': None, 'expression': None}
    expression = {'type': 'group', 'items': [{'type': 'tag', 'value': '.NET'}, {'type': 'group', 'items': [{'type': 'tag', 'value': 'Angular'}, {'type': 'tag', 'value': 'backend'}], 'operators': ['OR']}], 'operators': ['AND']}
    saved = {'modality': 'hybrid', 'city': 'Bogotá', 'schedule': 'hourly', 'contract': 'services', 'language': 'english', 'threshold': 65, 'expression': expression}
    assert client.put('/api/search-preferences', json=saved).json() == saved
    deepest = {'type': 'group', 'items': [{'type': 'group', 'items': [expression], 'operators': []}], 'operators': []}
    assert client.put('/api/search-preferences', json=dict(saved, expression=deepest)).status_code == 200
    assert client.put('/api/search-preferences', json=saved).status_code == 200
    deep = {'type': 'group', 'items': [deepest], 'operators': []}
    for invalid in [dict(saved, threshold=101), dict(saved, threshold=-1), dict(saved, modality='other'), dict(saved, expression={'type': 'group', 'items': [], 'operators': []}), dict(saved, expression={'type': 'group', 'items': [{'type': 'tag', 'value': 'A'}, {'type': 'tag', 'value': 'B'}], 'operators': ['XOR']}), dict(saved, expression=deep)]:
        assert client.put('/api/search-preferences', json=invalid).status_code == 422
        assert client.get('/api/search-preferences').json() == saved
    resume = upload(client).json()['id']
    client.put(f'/api/resumes/{resume}/official')
    assert client.get('/api/search-context').json()['preferences'] == saved
    client.post('/api/logout')
    register_and_login(client, 'other-preferences@example.com')
    assert client.get('/api/search-preferences').json() == defaults
    own = upload(client).json()['id']
    client.put(f'/api/resumes/{own}/official')
    assert client.get('/api/search-context').json()['preferences'] == defaults
    client.post('/api/logout')
    client.post('/api/login', json={'email': 'preferences@example.com', 'password': 'a secure password'})
    assert client.get('/api/search-preferences').json() == saved


def test_additive_preferences_table_preserves_existing_profile(client):
    register_and_login(client, 'existing@example.com')
    client.put('/api/profile', json={'country': 'Colombia', 'comments': 'existing', 'instructions': 'keep'})
    module = sys.modules['app.main']
    module.SearchPreferences.__table__.drop(module.engine)
    module.Base.metadata.create_all(module.engine)
    assert client.get('/api/profile').json()['comments'] == 'existing'
    assert client.get('/api/search-preferences').json()['expression'] is None
