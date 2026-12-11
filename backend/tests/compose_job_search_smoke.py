"""Read-only Compose smoke checks; never invoke a real provider account."""

import urllib.error
import urllib.request


def status(url, expected, data=None):
    request = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        response = urllib.request.urlopen(request, timeout=5)
    except urllib.error.HTTPError as error:
        response = error
    assert response.code == expected, (url, response.code)
    return response


assert b'<app-root>' in status('http://frontend/', 200).read()
response = status('http://frontend/api/job-search', 401, b'{}')
assert response.headers['Cache-Control'] == 'private, no-store'
status('http://chatgpt-callback:1455/health', 200)
status('http://chatgpt-callback:1455/api/job-search', 404, b'{}')
status('http://frontend/auth/callback', 200)  # SPA route, never the authorization callback.
status('http://127.0.0.1:8000/auth/callback', 404)
print('Frontend health, unauthenticated search denial/no-store, and callback isolation passed.')
