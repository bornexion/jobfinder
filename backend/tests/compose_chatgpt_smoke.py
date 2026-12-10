"""Run inside the isolated backend container; never uses a real provider account.

Ejecutar dentro del contenedor backend aislado; nunca usa una cuenta real.
"""
import json
import sys
import time
import urllib.request
import urllib.error
from http.cookiejar import CookieJar
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, '/app')
from app.main import connections

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))


def request(path, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    with opener.open(urllib.request.Request('http://127.0.0.1:8000' + path, body, {'Content-Type': 'application/json'}, method=method)) as response:
        return json.load(response)


credentials = {'email': 'isolated-smoke@example.com', 'password': 'isolated-only-password'}
if sys.argv[1] == 'seed':
    try:
        request('/api/register', credentials)
    except urllib.error.HTTPError as error:
        if error.code != 409:
            raise
request('/api/login', credentials)
if sys.argv[1] == 'seed':
    request('/api/profile', {'country': 'Colombia', 'comments': 'isolated mock profile', 'instructions': 'mock only'}, 'PUT')
    if not request('/api/resumes'):
        from io import BytesIO
        from pypdf import PdfWriter
        writer = PdfWriter(); writer.add_blank_page(width=72, height=72)
        pdf = BytesIO(); writer.write(pdf)
        body = b'--smoke\r\nContent-Disposition: form-data; name="file"; filename="mock.pdf"\r\nContent-Type: application/pdf\r\n\r\n' + pdf.getvalue() + b'\r\n--smoke--\r\n'
        with opener.open(urllib.request.Request('http://127.0.0.1:8000/api/resumes', body, {'Content-Type': 'multipart/form-data; boundary=smoke'})) as response:
            resume = json.load(response)
        request('/api/resumes/' + str(resume['id']) + '/official', {}, 'PUT')
    with connections._record(1) as (data, host_id):
        data.update({'client_id': 'oaiapp_mock', 'subject': 'mock-identity', 'email': 'mock@example.com',
                     'access_token': 'mock-access', 'refresh_token': 'mock-refresh', 'id_token': 'mock-id',
                     'scopes': ['resource.invoke', 'chatgpt.tokens.use.direct'], 'expires': time.time() + 3600,
                     'smoke_host_id': host_id})
    url = request('/api/connections/chatgpt/start', {})['authorization_url']
    state = parse_qs(urlparse(url).query)['state'][0]
    # Host-side script sends this state to the published callback; it contains no tokens.
    print(state)
else:
    status = request('/api/connections/chatgpt')
    assert status['connected'] and status['plan_permission']
    assert status['error'] == 'authorization_failed' and not status['pending']
    assert request('/api/profile')['comments'] == 'isolated mock profile'
    resumes = request('/api/resumes')
    assert len(resumes) == 1 and resumes[0]['official']
    with opener.open('http://127.0.0.1:8000/api/resumes/' + str(resumes[0]['id'])) as response:
        assert response.read().startswith(b'%PDF-')
    with connections._record(1) as (data, host_id):
        assert data['smoke_host_id'] == host_id
        assert data['refresh_token'] == 'mock-refresh'
    print('Retained encrypted mock credentials, host identity, profile, PDF and callback outcome verified.')
