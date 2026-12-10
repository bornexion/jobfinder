import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from test_api import client, register_and_login
from app.chatgpt import ChatGPTConnections, ISSUER, OpenAIPlanProvider, SCOPES
from app.models import ProviderConnection


@pytest.fixture
def oauth(client, monkeypatch):
    module = sys.modules['app.main']
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk['kid'] = 'test-key'
    state = {'scopes': SCOPES, 'claims': {}, 'exchanges': [], 'refreshes': 0}
    original_client = httpx.Client

    def transport(request):
        if request.url.path.endswith('openid-configuration'):
            return httpx.Response(200, json={'issuer': ISSUER, 'jwks_uri': ISSUER + '/jwks'})
        if request.url.path == '/jwks':
            return httpx.Response(200, json={'keys': [jwk]})
        assert str(request.url) == ISSUER + '/api/accounts/oauth/token'
        fields = parse_qs(request.content.decode())
        state['exchanges'].append(fields)
        if state.get('reject'):
            return httpx.Response(400, json={'error': 'invalid_grant', 'secret': 'never show this'})
        if state.get('temporary'):
            if state['temporary'] == 'connection':
                raise httpx.ConnectError('temporary connection failure', request=request)
            return httpx.Response(state['temporary'], json={'error': 'temporarily_unavailable'})
        if fields['grant_type'] == ['refresh_token']:
            state['refreshes'] += 1
            tokens = {'access_token': 'renewed-secret', 'refresh_token': f'rotated-{state["refreshes"]}', 'token_type': 'Bearer', 'expires_in': 3600}
            return httpx.Response(200, json=tokens)
        claims = {'iss': ISSUER, 'aud': fields['client_id'][0], 'sub': 'verified-account',
                  'email': 'chatgpt@example.com', 'nonce': state['nonce'], 'iat': int(time.time()), 'exp': int(time.time()) + 3600}
        claims.update(state['claims'])
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048) if state.get('bad_signature') else private_key
        return httpx.Response(200, json={'id_token': jwt.encode(claims, key, algorithm='RS256', headers={'kid': 'test-key'}),
            'access_token': 'access-secret', 'refresh_token': 'refresh-secret', 'token_type': 'Bearer', 'expires_in': 3600, 'scope': state['scopes']})

    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original_client(transport=httpx.MockTransport(transport), **kwargs))
    monkeypatch.setattr(httpx, 'get', lambda *args, **kwargs: httpx.Response(200, request=httpx.Request('GET', args[0]), json={'ready': True}))
    register_and_login(client, 'first@example.com')
    callback = TestClient(module.callback_app, base_url='http://127.0.0.1:1455')

    def start():
        response = client.post('/api/connections/chatgpt/start')
        assert response.status_code == 200
        params = {key: values[0] for key, values in parse_qs(urlparse(response.json()['authorization_url']).query).items()}
        state['nonce'] = params['nonce']
        return params

    def complete(params, **extra):
        return callback.get('/auth/callback', params={'state': params['state'], 'code': 'test-code', 'client_id': 'oaiapp_test', **extra})

    yield module, state, start, complete, callback
    callback.close()


def test_success_pkce_isolation_disconnect_and_reconnect(client, oauth):
    module, provider, start, complete, callback = oauth
    params = start()
    assert params['client_id'] == 'dynamic_agent_client'
    assert params['agent_name_hint'] == 'Jobfinder'
    assert params['redirect_uri'] == 'http://127.0.0.1:1455/auth/callback'
    assert params['code_challenge_method'] == 'S256'
    assert client.get('/api/connections/chatgpt').json()['connected'] is False
    assert complete(params).status_code == 200
    status = client.get('/api/connections/chatgpt')
    assert status.headers['cache-control'] == 'private, no-store'
    assert status.json()['connected'] is True
    assert 'secret' not in status.text
    fields = provider['exchanges'][0]
    import base64, hashlib
    assert base64.urlsafe_b64encode(hashlib.sha256(fields['code_verifier'][0].encode()).digest()).rstrip(b'=').decode() == params['code_challenge']
    with module.SessionLocal() as db:
        protected = db.get(ProviderConnection, 1).protected_data
        assert all(value not in protected for value in ['access-secret', 'refresh-secret', 'chatgpt@example.com'])
    assert complete(params).status_code == 400
    client.post('/api/logout')
    register_and_login(client, 'second@example.com')
    assert client.get('/api/connections/chatgpt').json()['connected'] is False
    client.delete('/api/connections/chatgpt')
    client.post('/api/login', json={'email': 'first@example.com', 'password': 'a secure password'})
    assert client.get('/api/connections/chatgpt').json()['connected'] is True
    disconnected = client.delete('/api/connections/chatgpt').json()
    assert not disconnected['connected'] and not disconnected['remote_revocation_confirmed']
    with module.connections._record(1) as (data, _):
        assert not any(key in data for key in ['access_token', 'refresh_token', 'id_token'])
    again = start()
    assert again['client_id'] == 'oaiapp_test'
    assert again['ext_agent_host_id'] == params['ext_agent_host_id']
    assert 'agent_name_hint' not in again and 'id_token_hint' not in again
    assert complete(again).status_code == 200


@pytest.mark.parametrize('claims', [{'nonce': 'wrong'}, {'iss': 'https://evil.invalid'}, {'aud': 'other'}, {'exp': 1}, {'sub': ''}])
def test_invalid_identity_is_rejected(client, oauth, claims):
    module, provider, start, complete, _ = oauth
    params = start(); provider['claims'] = claims
    assert complete(params).status_code == 400
    status = client.get('/api/connections/chatgpt').json()
    assert not status['connected'] and status['error'] == 'authorization_failed'
    with module.connections._record(1) as (data, _):
        assert 'access_token' not in data


def test_signature_denial_missing_scope_and_callback_constraints(client, oauth):
    module, provider, start, complete, callback = oauth
    params = start(); provider['bad_signature'] = True
    assert complete(params).status_code == 400
    provider['bad_signature'] = False
    params = start()
    assert complete(params, error='access_denied').status_code == 400
    assert not provider['exchanges'][1:]
    params = start(); provider['scopes'] = 'openid email profile'
    assert complete(params).status_code == 200
    status = client.get('/api/connections/chatgpt').json()
    assert status['identity_verified'] and not status['plan_permission'] and not status['connected']
    params = start()
    assert complete(params, client_id='other-client').status_code == 400
    params = start()
    assert callback.get('/auth/callback', params={'state': params['state'], 'code': 'code'}, headers={'host': 'evil.invalid'}).status_code == 400
    assert callback.get('/auth/callback?state=one&state=two').status_code == 400
    assert client.get('/auth/callback').status_code == 404
    assert callback.get('/api/profile').status_code == 404


def test_latest_attempt_expiry_failure_and_disconnect_cancel(client, oauth):
    module, provider, start, complete, _ = oauth
    first = start(); second = start()
    assert first['state'] != second['state'] and first['nonce'] != second['nonce']
    assert complete(first).status_code == 400
    assert complete(second).status_code == 200
    params = start(); provider['claims'] = {'sub': 'different-account'}
    assert complete(params).status_code == 400
    assert client.get('/api/connections/chatgpt').json()['connected']
    params = start()
    with module.connections._record(1) as (data, _):
        data['pending']['expires'] = 1
    assert complete(params).status_code == 400
    params = start(); provider['reject'] = True
    assert complete(params).status_code == 400
    params = start(); client.delete('/api/connections/chatgpt')
    assert complete(params).status_code == 400
    assert not client.get('/api/connections/chatgpt').json()['connected']


def test_persistence_refresh_and_concurrent_workers(client, oauth):
    module, provider, start, complete, _ = oauth
    params = start(); assert complete(params).status_code == 200
    second = ChatGPTConnections(module.SessionLocal, str(module.connections.directory), OpenAIPlanProvider())
    assert second.status(1)['connected']
    assert second._vault()[1] == params['ext_agent_host_id']
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda service: service.refresh(1), [module.connections, second]))
    assert results == [None, None]
    refreshes = provider['exchanges'][1:]
    assert refreshes[0]['refresh_token'] == ['refresh-secret']
    assert refreshes[1]['refresh_token'] == ['rotated-1']
    assert client.post('/api/connections/chatgpt/refresh').json()['connected']
    provider['reject'] = True
    status = client.post('/api/connections/chatgpt/refresh').json()
    assert not status['connected'] and status['error'] == 'reauthorization_required'
    client.post('/api/logout')
    for method, path in [('get', ''), ('post', '/start'), ('post', '/refresh'), ('delete', '')]:
        assert getattr(client, method)('/api/connections/chatgpt' + path).status_code == 401


def test_failed_registration_retains_issued_id_and_status_expires_pending(client, oauth, monkeypatch):
    module, provider, start, complete, callback = oauth
    params = start(); provider['reject'] = True
    assert complete(params).status_code == 400
    again = start()
    assert again['client_id'] == 'oaiapp_test'
    assert not client.get('/api/connections/chatgpt').json()['identity_verified']
    with module.connections._record(1) as (data, _):
        data['pending']['expires'] = 1
    status = client.get('/api/connections/chatgpt').json()
    assert not status['pending'] and status['error'] == 'authorization_expired'
    assert callback.get('/auth/callback?state=invalid').status_code == 400
    monkeypatch.setattr(httpx, 'get', lambda *args, **kwargs: (_ for _ in ()).throw(httpx.ConnectError('unavailable')))
    assert client.post('/api/connections/chatgpt/start').status_code == 503


@pytest.mark.parametrize('failure', [429, 503, 'connection'])
def test_refresh_preserves_tokens_on_temporary_failure_and_can_retry(client, oauth, failure):
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    with module.connections._record(1) as (data, _):
        saved = {key: data[key] for key in ('access_token', 'refresh_token', 'id_token', 'expires', 'scopes')}
    provider['temporary'] = failure
    status = client.post('/api/connections/chatgpt/refresh').json()
    assert status['connected'] and status['error'] == 'refresh_retryable'
    with module.connections._record(1) as (data, _):
        assert {key: data[key] for key in saved} == saved
        data['expires'] = 1
    status = client.post('/api/connections/chatgpt/refresh').json()
    assert not status['connected'] and status['error'] == 'refresh_retryable'
    provider.pop('temporary')
    status = client.post('/api/connections/chatgpt/refresh').json()
    assert status['connected'] and status['error'] is None
    provider['reject'] = True
    status = client.post('/api/connections/chatgpt/refresh').json()
    assert not status['connected'] and status['error'] == 'reauthorization_required'
    with module.connections._record(1) as (data, _):
        assert not any(key in data for key in ('access_token', 'refresh_token', 'id_token'))


@pytest.mark.parametrize('state', ['1.é', '2147483648.' + 'a' * 43, '9' * 1000 + '.' + 'a' * 43,
    '-1.' + 'a' * 43, '0.' + 'a' * 43, '01.' + 'a' * 43, '１.' + 'a' * 43, '1.' + 'é' * 43, '1', '1.' + 'a' * 44])
def test_malformed_callback_state_is_rejected_before_database_access(client, oauth, monkeypatch, state):
    module, _, _, _, callback = oauth
    def unexpected_record(*args):
        pytest.fail('Malformed state must not access credential records')
    monkeypatch.setattr(module.connections, '_record', unexpected_record)
    assert callback.get('/auth/callback', params={'state': state, 'code': 'code'}).status_code == 400
