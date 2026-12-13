import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from test_api import client, register_and_login, text_pdf, upload
from test_chatgpt import oauth
from app.chatgpt import ChatGPTConnections, InferenceFailure
from app.job_search import MAX_PROVENANCE_URLS, SearchProvenance, SearchRequest, build_prompt, classify, evaluate_expression, public_url

URL = 'https://www.linkedin.com/jobs/view/123'


def candidate(**changes):
    return {'title': 'Developer', 'url': URL, 'evidence': 'Remote role explicitly open to Colombia. Requires .NET or similar.',
            'score': 80, 'matches': ['Estimated fit: .NET experience'], 'gaps': ['Salary unknown'],
            'country': {'state': 'matched', 'evidence': 'Open to Colombia'},
            'tags': {'.NET': {'state': 'matched', 'evidence': '.NET or similar'}}, **changes}


def stream(items, sources=None, web=True, ending=True, opened=(), inaccessible=()):
    response = {'status': 'completed', 'output': []}
    if web:
        response['output'].append({'type': 'web_search_call', 'status': 'completed', 'action': {'type': 'search', 'sources': [{'url': url} for url in (sources if sources is not None else [URL])]}})
        response['output'].extend({'type': 'web_search_call', 'status': 'completed', 'action': {'type': 'open_page', 'url': url}} for url in opened)
    output = json.dumps({'opportunities': items, 'inaccessible_urls': list(inaccessible)})
    events = [{'type': 'response.output_text.delta', 'delta': output}]
    if ending:
        events.append({'type': 'response.completed', 'response': response})
    return ''.join('data: ' + json.dumps(event) + '\r\n\r\n' for event in events)


def ready(client, oauth):
    module, provider, start, complete, _ = oauth
    assert complete(start()).status_code == 200
    client.put('/api/connections/chatgpt/model', json={'model': 'test-model'})
    client.put('/api/profile', json={'country': 'Colombia', 'comments': 'My saved comment', 'instructions': 'Remote please'})
    resume = upload(client, 'official.pdf', text_pdf('Official .NET experience')).json()['id']
    client.put(f'/api/resumes/{resume}/official')
    provider['stream'] = stream([candidate()])
    return module, provider


def test_search_real_transport_context_and_isolation(client, oauth):
    module, provider = ready(client, oauth)
    upload(client, 'support.pdf', text_pdf('Supporting Angular'))
    response = client.post('/api/job-search', json={'instructions': 'My extra instructions'})
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'private, no-store'
    item = response.json()['opportunities'][0]
    assert item['url'] == URL and item['currency'] == 'unconfirmed'
    assert item['eligibility'] == item['criteria'] == 'matched'
    assert item['consulted_at'].endswith('+00:00')
    payload = json.loads(provider['requests'][-1].content)
    assert payload['model'] == 'test-model' and payload['store'] is False and payload['stream'] is True
    assert payload['tools'] == [{'type': 'web_search'}]
    assert payload['include'] == ['web_search_call.action.sources']
    data = json.loads(payload['input'][1]['content'])
    assert data['explicit_submission']['instructions'] == 'My extra instructions'
    context = data['saved_context']
    assert context['comments'] == 'My saved comment' and context['instructions'] == 'Remote please'
    assert [r['role'] for r in context['resumes']] == ['official', 'supporting']
    client.post('/api/logout')
    denied = client.post('/api/job-search', json={})
    assert denied.status_code == 401 and 'no-store' in denied.headers['cache-control']
    register_and_login(client, 'other@example.com')
    assert client.post('/api/job-search', json={}).json()['detail'] == 'country_required'


@pytest.mark.parametrize('url', ['file:///private', 'https://user:pass@example.com/job', 'http://127.0.0.1', 'http://[::1]', 'https://10.0.0.1', 'https://169.254.169.254', 'https://localhost', 'https://company.internal/a', 'https://2130706433', 'https://127.1', 'https://0x7f.0x0.0x0.0x1', 'https://example.com:22', 'https://example.com\\@127.0.0.1', 'javascript:alert(1)'])
def test_unsafe_supplied_links_never_call_provider(client, oauth, url):
    _, provider, _, _, _ = oauth
    assert client.post('/api/job-search', json={'mode': 'links', 'urls': [url]}).status_code == 422
    assert not provider.get('requests')


def test_prerequisites_and_aggregate_limit(client, oauth, monkeypatch):
    module, provider = ready(client, oauth)
    monkeypatch.setattr(module, 'extract_resume_text', lambda *args: ('empty', ''))
    assert client.post('/api/job-search', json={}).json()['detail'] == 'official_resume_unreadable'
    monkeypatch.setattr(module, 'extract_resume_text', lambda *args: ('available', 'x' * 120001))
    assert client.post('/api/job-search', json={}).json()['detail'] == 'context_limit'
    monkeypatch.setattr(module, 'extract_resume_text', lambda *args: ('available', 'Readable'))
    with module.connections._record(1) as (data, _):
        data.pop('selected_model')
    assert client.post('/api/job-search', json={}).json()['detail'] == 'model_required'
    with module.connections._record(1) as (data, _):
        data['expires'] = 1
    assert client.post('/api/job-search', json={}).json()['detail'] == 'access_expired'


def test_missing_official_and_connection_never_infer(client, oauth, monkeypatch):
    module, provider, _, _, _ = oauth
    client.put('/api/profile', json={'country': 'Colombia', 'comments': '', 'instructions': ''})
    assert client.post('/api/job-search', json={}).json()['detail'] == 'official_resume_required'
    resume = upload(client).json()['id']
    client.put(f'/api/resumes/{resume}/official')
    monkeypatch.setattr(module, 'extract_resume_text', lambda *args: ('available', 'Readable'))
    assert client.post('/api/job-search', json={}).json()['detail'] == 'authorization_required'
    assert not provider.get('requests')


@pytest.mark.parametrize('ending', ['completed', 'failed', 'missing'])
def test_search_preserves_done_item_sources_with_sparse_terminal_response(client, oauth, ending):
    _, provider = ready(client, oauth)
    web_item = {'type': 'web_search_call', 'status': 'completed', 'action': {'type': 'search', 'sources': [{'url': URL}]}}
    events = [{'type': 'response.output_item.done', 'item': web_item},
              {'type': 'response.output_text.delta', 'delta': json.dumps({'opportunities': [candidate()], 'inaccessible_urls': []})}]
    if ending != 'missing':
        events.append({'type': 'response.' + ending, 'response': {'status': ending, 'output': []}})
    provider['stream'] = ''.join('data: ' + json.dumps(event) + '\n\n' for event in events)
    response = client.post('/api/job-search', json={})
    if ending == 'completed':
        assert response.status_code == 200
        assert response.json()['opportunities'][0]['url'] == URL
    else:
        assert response.status_code == 502 and URL not in response.text


def test_provenance_partial_stream_and_unsupported_search(client, oauth):
    _, provider = ready(client, oauth)
    for data in [stream([candidate()], web=False), stream([candidate()], ending=False), 'data: invalid\n\n']:
        provider['stream'] = data
        response = client.post('/api/job-search', json={})
        assert response.status_code == 502
        assert URL not in response.text
    provider['stream'] = stream([candidate()], sources=[])
    response = client.post('/api/job-search', json={}).json()
    assert response['opportunities'] == [] and response['warnings']
    assert client.get('/api/connections/chatgpt').json()['connected']


def test_inaccessible_link_empty_search_and_citations(client, oauth):
    _, provider = ready(client, oauth)
    provider['stream'] = stream([], sources=[])
    result = client.post('/api/job-search', json={'mode': 'links', 'urls': [URL]}).json()
    assert result == {'opportunities': [], 'inaccessible_urls': [URL], 'warnings': []}
    assert client.post('/api/job-search', json={}).json()['opportunities'] == []
    provider['stream'] = stream([candidate()], sources=['https://other.com/job'])
    events = provider['stream'].split('data: ')
    end = json.loads(events[-1].strip())
    end['response']['output'].append({'type': 'message', 'content': [{'annotations': [{'type': 'url_citation', 'url': URL}]}]})
    provider['stream'] = 'data: ' + events[1] + 'data: ' + json.dumps(end) + '\n\n'
    assert client.post('/api/job-search', json={}).json()['opportunities'][0]['url'] == URL


def test_portal_page_allows_source_verified_vacancies_and_canonical_urls(client, oauth):
    _, provider = ready(client, oauth)
    portal = 'https://jobs.company.com/careers/'
    vacancy = 'https://jobs.company.com/careers/developer/'
    provider['stream'] = stream([candidate(url=vacancy), candidate(url='https://jobs.company.com/unrelated/role'), candidate(url='https://another.company.com/careers/role')],
        sources=['https://JOBS.company.com:443/careers/developer?utm_source=index#summary', 'https://jobs.company.com/unrelated/role', 'https://another.company.com/careers/role'], opened=[portal])
    result = client.post('/api/job-search', json={'mode': 'links', 'urls': [portal]}).json()
    assert [item['url'] for item in result['opportunities']] == [vacancy]
    assert result['inaccessible_urls'] == []
    provider['stream'] = stream([candidate(url=vacancy)], sources=[portal], opened=[portal])
    assert client.post('/api/job-search', json={'mode': 'links', 'urls': [portal]}).json()['opportunities'] == []


@pytest.mark.parametrize('opened, blocked, expected_unconfirmed', [(False, False, True), (True, False, False), (True, True, True)])
def test_indexed_linkedin_source_is_not_a_confirmed_page_read(client, oauth, opened, blocked, expected_unconfirmed):
    _, provider = ready(client, oauth)
    provider['stream'] = stream([candidate()], sources=[URL], opened=[URL + '/?utm_source=reader#top'] if opened else [], inaccessible=[URL] if blocked else [])
    result = client.post('/api/job-search', json={'mode': 'links', 'urls': [URL]}).json()
    assert len(result['opportunities']) == 1  # An indexed lead remains useful without claiming a read.
    assert result['inaccessible_urls'] == ([URL] if expected_unconfirmed else [])


def test_country_and_each_mandatory_term_preserve_interpretation_and_evidence():
    expression = group([tag('.NET'), tag('Angular'), tag('Node')], ['AND', 'AND'])
    item = candidate(matches=[], gaps=[], tags={'.NET': {'state': 'matched', 'evidence': '.NET or similar'}, 'Angular': {'state': 'unknown', 'evidence': 'Frontend stack not stated'}})
    result = classify(json.dumps({'opportunities': [item], 'inaccessible_urls': []}), {URL}, {'preferences': {'expression': expression}}, SearchRequest())['opportunities'][0]
    assert result['criteria'] == 'unknown'
    assert any('Country eligibility' in text and 'matched' in text and 'Source evidence' in text and 'Open to Colombia' in text for text in result['matches'])
    assert any('".NET"' in text and 'AI interpretation' in text and '.NET or similar' in text for text in result['matches'])
    assert any('"Angular"' in text and 'unknown' in text and 'Frontend stack not stated' in text for text in result['gaps'])
    assert any('"Node"' in text and 'unknown' in text and 'Not supplied' in text for text in result['gaps'])


def test_internal_provenance_is_bounded():
    provenance = SearchProvenance()
    for index in range(MAX_PROVENANCE_URLS):
        provenance.record(f'https://company.com/jobs/{index}', opened=True)
    with pytest.raises(ValueError):
        provenance.record('https://company.com/jobs/overflow', opened=True)
    assert len(provenance) == len(provenance.opened) == MAX_PROVENANCE_URLS


def tag(value):
    return {'type': 'tag', 'value': value}


def group(items, operators):
    return {'type': 'group', 'items': items, 'operators': operators}


def test_nested_expression_and_precedence_three_values():
    expr = group([tag('A'), tag('B'), tag('C')], ['OR', 'AND'])
    assert evaluate_expression(expr, {'A': 'matched', 'B': 'not_matched', 'C': 'unknown'}) == 'matched'
    assert evaluate_expression(expr, {'A': 'not_matched', 'B': 'matched'}) == 'unknown'
    nested = group([tag('.NET'), group([tag('Angular'), tag('backend')], ['OR'])], ['AND'])
    assert evaluate_expression(nested, {'.NET': 'matched', 'backend': 'matched'}) == 'matched'
    assert evaluate_expression(nested, {'.NET': 'not_matched', 'backend': 'matched'}) == 'not_matched'


def test_final_classification_unknowns_threshold_and_alternatives():
    context = {'preferences': {'threshold': 70, 'expression': group([tag('.NET'), tag('Node')], ['OR'])}}
    request = SearchRequest()
    def run(item):
        return classify(json.dumps({'opportunities': [item], 'inaccessible_urls': []}), {URL}, context, request)['opportunities']
    assert not run(candidate(country={'state': 'not_matched', 'evidence': 'US residents only'}))
    assert not run(candidate(score=69))
    assert not run(candidate(tags={'.NET': {'state': 'not_matched', 'evidence': 'Java only'}, 'Node': {'state': 'not_matched', 'evidence': 'Java only'}}))
    alternatives = {'.NET': {'state': 'not_matched', 'evidence': 'Java or Node'}, 'Node': {'state': 'matched', 'evidence': 'Java or Node'}}
    assert run(candidate(tags=alternatives))[0]['criteria'] == 'matched'
    item = run(candidate(country={'state': 'matched', 'evidence': ''}, tags={}))[0]
    assert item['eligibility'] == item['criteria'] == 'unknown'
    assert not run(candidate(url='javascript:alert(1)'))


def test_search_duplicate_and_usage_rejection(client, oauth, monkeypatch):
    module, provider = ready(client, oauth)
    entered, release = threading.Event(), threading.Event()
    original = module.connections.provider.search
    def blocked(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)
    monkeypatch.setattr(module.connections.provider, 'search', blocked)
    second = ChatGPTConnections(module.SessionLocal, str(module.connections.directory), module.connections.provider)
    prompt = build_prompt({'preferences': {}}, SearchRequest())
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(module.connections.search, 1, prompt)
        try:
            assert entered.wait(2)
            with pytest.raises(InferenceFailure) as error:
                second.search(1, prompt)
            assert error.value.code == 'search_in_progress'
        finally:
            release.set()
        assert pending.result()[1] == {URL}
    provider['api_status'] = 429
    result = client.post('/api/job-search', json={})
    assert result.json()['detail'] == 'usage_or_permission_denied'
    assert 'secret' not in result.text
    assert client.get('/api/connections/chatgpt').json()['connected']
