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
from app.chatgpt import ChatGPTConnections, ISSUER, OpenAIPlanProvider, SCOPES, TEST_PROMPT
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
        if request.url.host == 'api.openai.com':
            state.setdefault('requests', []).append(request)
            if state.get('api_status'):
                return httpx.Response(state['api_status'], json={'error': 'access-secret private upstream error'})
            if request.url.path == '/v1/models':
                return httpx.Response(200, json=state.get('catalog', {'models': [
                    {'slug': 'hidden', 'display_name': 'Hidden', 'visibility': 'hide'},
                    {'slug': 'test-model', 'display_name': 'Test model', 'visibility': 'list'},
                    {'slug': 'second', 'display_name': 'Second', 'visibility': 'list'}]}))
            assert request.url.path == '/v1/responses'
            default = 'data: {"type":"response.output_text.delta","delta":"Hello, world!"}\r\n\r\ndata: {"type":"response.completed","response":{"status":"completed"}}\r\n\r\n'
            return httpx.Response(200, content=state.get('stream', default), headers={'content-type': 'text/event-stream'})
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


def test_catalog_selection_inference_persistence_and_isolation(client, oauth):
    module, provider, start, complete, callback = oauth
    assert complete(start()).status_code == 200
    base = '/api/connections/chatgpt'
    catalog = client.get(base + '/models')
    assert catalog.headers['cache-control'] == 'private, no-store'
    assert [m['slug'] for m in catalog.json()['models']] == ['test-model', 'second']
    assert catalog.json()['selected_model'] is None
    assert client.post(base + '/test', json={}).json()['detail'] == 'model_required'
    assert client.put(base + '/model', json={'model': 'hidden'}).status_code == 409
    assert client.put(base + '/model', json={'model': 'test-model'}).json()['selected_model'] == 'test-model'
    restarted = ChatGPTConnections(module.SessionLocal, str(module.connections.directory), OpenAIPlanProvider())
    assert restarted.catalog(1)['selected_model'] == 'test-model'
    result = client.post(base + '/test', json={})
    assert result.json() == {'completed': True, 'model': 'test-model', 'output': 'Hello, world!'}
    request = provider['requests'][-1]
    assert request.headers['authorization'] == 'Bearer access-secret'
    assert json.loads(request.content) == {'model': 'test-model', 'input': [{'role': 'user', 'content': TEST_PROMPT}], 'store': False, 'stream': True}
    assert client.post(base + '/test', json={'prompt': 'private'}).status_code == 422
    assert client.put(base + '/model', json={'model': 'test-model', 'url': 'https://evil.invalid'}).status_code == 422
    assert callback.get(base + '/models').status_code == 404
    client.post('/api/logout'); register_and_login(client, 'other@example.com')
    assert client.get(base + '/models').json()['detail'] == 'authorization_required'
    client.delete(base)
    client.post('/api/login', json={'email': 'first@example.com', 'password': 'a secure password'})
    assert client.get(base + '/models').json()['selected_model'] == 'test-model'
    provider['catalog'] = {'models': []}
    assert client.get(base + '/models').json() == {'models': [], 'selected_model': None}
    client.delete(base)
    with module.connections._record(1) as (data, _):
        assert 'selected_model' not in data
    client.post('/api/logout')
    for method, path, kwargs in [('get', '/models', {}), ('put', '/model', {'json': {'model': 'test-model'}}), ('post', '/test', {'json': {}})]:
        response = getattr(client, method)(base + path, **kwargs)
        assert response.status_code == 401
        assert response.headers['cache-control'] == 'private, no-store'


@pytest.mark.parametrize('ending', [
    '', 'data: {"type":"response.failed"}\n\n', 'data: {"type":"response.incomplete"}\n\n',
    'data: {"type":"error"}\n\n', 'data: invalid\n\n',
    'data: {"type":"response.completed"}\n\n',
    'data: {"type":"response.completed","response":{"status":"incomplete"}}\n\n'])
def test_partial_stream_is_never_success_and_preserves_grant(client, oauth, ending):
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    client.put('/api/connections/chatgpt/model', json={'model': 'test-model'})
    provider['stream'] = 'data: {"type":"response.output_text.delta","delta":"partial private"}\n\n' + ending
    response = client.post('/api/connections/chatgpt/test', json={})
    assert response.status_code == 502
    assert 'partial' not in response.text and 'secret' not in response.text
    assert client.get('/api/connections/chatgpt').json()['connected']


@pytest.mark.parametrize('condition, expected', [('expired', 'access_expired'), ('scope', 'plan_permission_required'), (429, 'usage_or_permission_denied'), (503, 'provider_unavailable'), (401, 'authorization_required')])
def test_unusable_grants_and_upstream_errors(client, oauth, condition, expected):
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    if condition in ('expired', 'scope'):
        with module.connections._record(1) as (data, _):
            if condition == 'expired': data['expires'] = 1
            else: data['scopes'] = ['openid']
    else: provider['api_status'] = condition
    response = client.get('/api/connections/chatgpt/models')
    assert response.json()['detail'] == expected
    assert 'secret' not in response.text
    if condition in ('expired', 'scope'):
        assert not provider.get('requests')
    with module.connections._record(1) as (data, _):
        assert data['access_token'] == 'access-secret'
    if condition == 401:
        count = len(provider['requests'])
        assert not client.get('/api/connections/chatgpt').json()['connected']
        client.get('/api/connections/chatgpt/models')
        assert len(provider['requests']) == count


def test_duplicate_tests_and_disconnect_are_serialized(client, oauth, monkeypatch):
    import threading
    from app.chatgpt import InferenceFailure
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    module.connections.select_model(1, 'test-model')
    entered, release = threading.Event(), threading.Event()
    def blocked(token, model):
        entered.set()
        assert release.wait(5)
        return 'Hello'
    monkeypatch.setattr(module.connections.provider, 'test_inference', blocked)
    second = ChatGPTConnections(module.SessionLocal, str(module.connections.directory), module.connections.provider)
    with ThreadPoolExecutor(max_workers=2) as executor:
        pending = executor.submit(module.connections.test, 1)
        try:
            assert entered.wait(5)
            with pytest.raises(InferenceFailure, match='') as error:
                second.test(1)
            assert error.value.code == 'test_in_progress'
            disconnected = executor.submit(second.disconnect, 1)
            assert not disconnected.done()
        finally:
            release.set()
        assert pending.result()['completed']
        disconnected.result()
    assert not second.status(1)['connected']


@pytest.mark.parametrize('catalog', [{}, {'models': {}}, {'models': [None]}, {'models': [{'visibility': 'list', 'slug': '', 'display_name': 'Bad'}]}, {'models': [{'visibility': 'list', 'slug': 'x', 'display_name': 'X'}] * 2}])
def test_invalid_catalog_is_sanitized(client, oauth, catalog):
    _, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    provider['catalog'] = catalog
    response = client.get('/api/connections/chatgpt/models')
    assert response.status_code == 502
    assert response.json()['detail'] == 'invalid_provider_data'


def test_stream_fragmentation_limits_and_network_failure(monkeypatch):
    from app.chatgpt import InferenceFailure
    original = httpx.Client
    class Fragmented(httpx.SyncByteStream):
        def __iter__(self):
            for value in payload:
                yield bytes([value])
    def transport(request):
        if failure:
            raise failure('upstream private secret', request=request)
        return httpx.Response(200, stream=Fragmented(), headers={'content-type': 'text/event-stream'})
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs))
    failure = None
    provider = OpenAIPlanProvider()
    payload = b': heartbeat\r\ndata: {"type":"response.output_text.delta",\r\ndata: "delta":"Hello"}\r\n\r\ndata: {"type":"response.completed","response":{"status":"completed"}}\r\n\r\n'
    assert provider.test_inference('secret', 'model') == 'Hello'
    payload = ('data: ' + json.dumps({'type': 'response.output_text.delta', 'delta': 'x' * 4097}) + '\n\n').encode()
    with pytest.raises(InferenceFailure) as error:
        provider.test_inference('secret', 'model')
    assert error.value.code == 'response_limit'
    payload = b':' + b'x' * 262145
    with pytest.raises(InferenceFailure) as error:
        provider.test_inference('secret', 'model')
    assert error.value.code == 'response_limit'
    failure = httpx.ReadTimeout
    with pytest.raises(httpx.ReadTimeout):
        provider.test_inference('secret', 'model')

    # A continuously active stream still cannot exceed the total deadline.
    import app.chatgpt as chatgpt_module
    from types import SimpleNamespace
    failure = None
    payload = b': heartbeat\n\n'
    ticks = iter([0, 46])
    monkeypatch.setattr(chatgpt_module, 'time', SimpleNamespace(monotonic=lambda: next(ticks)))
    with pytest.raises(InferenceFailure) as error:
        provider.test_inference('secret', 'model')
    assert error.value.code == 'response_limit'


@pytest.mark.parametrize('exception, expected', [(httpx.ReadTimeout, 'request_timeout'), (httpx.ConnectError, 'provider_unavailable')])
def test_network_failure_is_sanitized_and_retains_tokens(client, oauth, monkeypatch, exception, expected):
    module, _, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    module.connections.select_model(1, 'test-model')
    def failed(*args):
        raise exception('access-secret private')
    monkeypatch.setattr(module.connections.provider, 'test_inference', failed)
    response = client.post('/api/connections/chatgpt/test', json={})
    assert response.json()['detail'] == expected
    assert response.status_code == 502
    assert client.get('/api/connections/chatgpt').json()['connected']


@pytest.mark.parametrize('recovery', ['refresh', 'consent'])
def test_rejected_grant_stays_unusable_until_validated_replacement(client, oauth, recovery):
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    provider['api_status'] = 401
    base = '/api/connections/chatgpt'
    assert client.get(base + '/models').json()['detail'] == 'authorization_required'
    provider.pop('api_status')
    count = len(provider['requests'])
    def denied():
        assert not client.get(base).json()['connected']
        assert client.get(base + '/models').json()['detail'] == 'authorization_required'
        assert client.post(base + '/test', json={}).json()['detail'] == 'authorization_required'
        assert len(provider['requests']) == count
    denied()
    pending = start(); denied()
    assert complete(pending, error='access_denied').status_code == 400
    denied()
    pending = start()
    with module.connections._record(1) as (data, _):
        data['pending']['expires'] = 1
    denied()  # Expired consent updates the display error without reviving access.
    provider['temporary'] = 503
    client.post(base + '/refresh'); denied()
    provider.pop('temporary')
    if recovery == 'refresh':
        assert client.post(base + '/refresh').json()['connected']
    else:
        assert complete(start()).status_code == 200
    assert client.get(base).json()['connected']
    assert client.get(base + '/models').status_code == 200


def test_expiry_during_catalog_prevents_inference_post(client, oauth, monkeypatch):
    import app.chatgpt as chatgpt_module
    from types import SimpleNamespace
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    module.connections.select_model(1, 'test-model')
    with module.connections._record(1) as (data, _):
        data['expires'] = 2
    clock = [1]
    monkeypatch.setattr(chatgpt_module, 'time', SimpleNamespace(time=lambda: clock[0], monotonic=time.monotonic))
    original_catalog = module.connections.provider.catalog
    def catalog(token):
        result = original_catalog(token)
        clock[0] = 3
        return result
    monkeypatch.setattr(module.connections.provider, 'catalog', catalog)
    provider['requests'].clear()
    response = client.post('/api/connections/chatgpt/test', json={})
    assert response.status_code == 409
    assert response.json()['detail'] == 'access_expired'
    assert [request.url.path for request in provider['requests']] == ['/v1/models']


@pytest.mark.parametrize('content_type, accepted', [(None, True), ('Text/Event-Stream; charset=utf-8', True), ('application/json', False), ('text/html', False), ('', False), ('; charset=utf-8', False)])
def test_stream_content_type_is_optional_but_explicit_types_are_checked(monkeypatch, content_type, accepted):
    from app.chatgpt import InferenceFailure
    original = httpx.Client
    body = 'data: {"type":"response.output_text.delta","delta":"Hello"}\n\ndata: {"type":"response.completed","response":{"status":"completed"}}\n\n'
    headers = {} if content_type is None else {'content-type': content_type}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body.encode(), headers=headers))
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original(transport=transport, **kwargs))
    if accepted:
        assert OpenAIPlanProvider().test_inference('test-secret', 'model') == 'Hello'
    else:
        with pytest.raises(InferenceFailure) as error:
            OpenAIPlanProvider().test_inference('test-secret', 'model')
        assert error.value.code == 'invalid_provider_data'


@pytest.mark.parametrize('body', [b'<html>Error</html>', b'{"status":"completed","output":[]}', b'data: {"type":"response.output_text.delta","delta":"partial"}\n\n', b'data: {"type":"response.failed"}\n\n'])
def test_missing_content_type_never_bypasses_sse_completion(monkeypatch, body):
    from app.chatgpt import InferenceFailure
    original = httpx.Client
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original(transport=transport, **kwargs))
    with pytest.raises(InferenceFailure):
        OpenAIPlanProvider().test_inference('test-secret', 'model')


@pytest.mark.parametrize('padding, accepted', [(300000, True), (934907, True), (2 * 1024 * 1024, False)])
def test_catalog_uses_independent_bounded_limit(monkeypatch, padding, accepted):
    from app.chatgpt import InferenceFailure
    original = httpx.Client
    payload = {'models': [{'visibility': 'list', 'slug': 'model', 'display_name': 'Model',
                           'provider_metadata': 'x' * padding}]}
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original(transport=transport, **kwargs))
    if accepted:
        assert OpenAIPlanProvider().catalog('test-secret') == [{'slug': 'model', 'display_name': 'Model'}]
    else:
        with pytest.raises(InferenceFailure) as error:
            OpenAIPlanProvider().catalog('test-secret')
        assert error.value.code == 'invalid_provider_data'


def test_catalog_deadline_includes_request_and_headers(monkeypatch):
    import app.chatgpt as chatgpt_module
    from app.chatgpt import InferenceFailure
    from types import SimpleNamespace
    clock = [0]
    original = httpx.Client
    def transport(request):
        clock[0] = 21
        return httpx.Response(200, json={'models': []})
    monkeypatch.setattr(chatgpt_module, 'time', SimpleNamespace(monotonic=lambda: clock[0]))
    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs))
    with pytest.raises(InferenceFailure) as error:
        OpenAIPlanProvider().catalog('secret')
    assert error.value.code == 'invalid_provider_data'


def test_slow_user_does_not_block_others_and_same_user_waits_are_bounded(client, oauth, monkeypatch):
    import threading
    import app.chatgpt as chatgpt_module
    module, _, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    module.connections.select_model(1, 'test-model')
    pending_consent = start()
    register_and_login(client, 'second@example.com')
    module.connections.status(2)
    client.post('/api/login', json={'email': 'first@example.com', 'password': 'a secure password'})
    monkeypatch.setattr(chatgpt_module, 'RECORD_LOCK_TIMEOUT', 0.05)
    entered, release = threading.Event(), threading.Event()
    def blocked(token, model):
        entered.set()
        assert release.wait(10)
        return 'Hello'
    monkeypatch.setattr(module.connections.provider, 'test_inference', blocked)
    with ThreadPoolExecutor(max_workers=2) as executor:
        inference = executor.submit(module.connections.test, 1)
        try:
            assert entered.wait(2)
            assert not executor.submit(module.connections.status, 2).result(timeout=1)['connected']
            executor.submit(module.connections.disconnect, 2).result(timeout=1)
            base = '/api/connections/chatgpt'
            for method, path, kwargs in [('get', '', {}), ('delete', '', {}), ('post', '/start', {}), ('post', '/refresh', {}), ('get', '/models', {}), ('put', '/model', {'json': {'model': 'test-model'}})]:
                before = time.monotonic()
                response = getattr(client, method)(base + path, **kwargs)
                assert time.monotonic() - before < 1
                assert response.status_code == 409
                assert response.json() == {'detail': 'connection_busy'}
                assert response.headers['retry-after'] == '1'
                assert response.headers['cache-control'] == 'private, no-store'
            callback = complete(pending_consent)
            assert callback.status_code == 409
            assert 'reload this callback page' in callback.text
            assert 'recarga esta página' in callback.text
            assert 'secret' not in callback.text
        finally:
            release.set()
        assert inference.result()['completed']
    assert complete(pending_consent).status_code == 200
