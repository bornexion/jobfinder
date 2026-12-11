import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { ElementRef } from '@angular/core';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { AppComponent } from './app';

describe('AppComponent', () => {
  it('submits explicit web and link searches, blocks duplicates and renders safe source evidence and uncertainty', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const fixture = TestBed.createComponent(AppComponent), app = fixture.componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.profile = {email: 'user@example.com', country: 'Colombia', comments: '', instructions: '', official_resume_id: 1};
    fixture.detectChanges(); http.expectOne('/api/profile').flush({}, {status: 401, statusText: 'Unauthorized'});
    expect(fixture.nativeElement.querySelector('#search-heading').textContent).toContain('Search jobs');
    http.expectNone('/api/job-search');
    app.searchInstructions = 'Remote only'; app.searchJobs(); app.searchJobs();
    const request = http.expectOne('/api/job-search');
    expect(request.request.body).toEqual({mode: 'web', urls: [], instructions: 'Remote only'});
    request.flush({opportunities: [{title: '<img src=x onerror=alert(1)>', url: 'https://example.com/job', evidence: '<script>secret</script>', score: 82, matches: ['Angular'], gaps: ['Salary unknown'], eligibility: 'unknown', criteria: 'unknown', consulted_at: '2026-12-10T13:00:00Z', currency: 'unconfirmed'}, {title: 'Unsafe', url: 'javascript:alert(1)'}], inaccessible_urls: ['https://www.linkedin.com/posts/test'], warnings: ['Limited evidence']});
    fixture.detectChanges();
    const card = fixture.nativeElement.querySelector('.opportunity');
    expect(card.querySelector('a').getAttribute('href')).toBe('https://example.com/job');
    expect(card.querySelector('a').getAttribute('target')).toBe('_blank');
    expect(card.querySelector('a').getAttribute('rel')).toContain('noopener');
    expect(card.textContent).toContain('<img'); expect(card.querySelector('img')).toBeNull(); expect(card.querySelector('script')).toBeNull();
    expect(card.textContent).toContain('Country eligibility unconfirmed'); expect(card.textContent).toContain('Mandatory criteria unconfirmed');
    expect(card.textContent).toContain('Currency unconfirmed'); expect(card.textContent).toContain('2026-12-10 13:00:00');
    expect(fixture.nativeElement.querySelectorAll('.opportunity').length).toBe(1);
    app.lang = 'es'; fixture.detectChanges(); expect(card.textContent).toContain('Vigencia no confirmada');
    app.searchMode = 'links'; app.searchUrls = 'https://www.linkedin.com/posts/test\nhttps://example.com/jobs'; app.searchJobs();
    const links = http.expectOne('/api/job-search'); expect(links.request.body.urls.length).toBe(2);
    links.flush({opportunities: [], inaccessible_urls: ['https://www.linkedin.com/posts/test'], warnings: []});
    fixture.detectChanges(); expect(fixture.nativeElement.textContent).toContain('Ninguna oportunidad'); expect(fixture.nativeElement.textContent).toContain('Lectura de páginas sin confirmar'); expect(fixture.nativeElement.textContent).toContain('Los fragmentos indexados no demuestran');
    http.verify();
  });

  it('validates link count, protocols and credentials before submitting search', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance, http = TestBed.inject(HttpTestingController);
    app.profile = {email: 'user@example.com', country: 'Colombia', comments: '', instructions: '', official_resume_id: 1}; app.searchMode = 'links';
    for (const urls of ['', 'javascript:alert(1)', 'https://user:secret@example.com/job', Array(11).fill('https://example.com/job').join('\n')]) {
      app.searchUrls = urls; app.searchJobs(); expect(app.jobSearchError).toContain('1–10'); http.expectNone('/api/job-search');
    }
    http.verify();
  });

  it('discards search responses after logout, connection changes and saved profile changes', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance, http = TestBed.inject(HttpTestingController);
    const profile = {email: 'user@example.com', country: 'Colombia', comments: '', instructions: '', official_resume_id: 1};
    const result = {opportunities: [], inaccessible_urls: [], warnings: ['private old response']};
    app.profile = profile; app.searchInstructions = 'private draft'; app.searchUrls = 'https://example.com'; app.searchJobs(); const old = http.expectOne('/api/job-search');
    app.logout(); http.expectOne('/api/logout').flush({}); old.flush(result);
    expect(app.jobResults).toBeNull(); expect(app.searchInstructions).toBe(''); expect(app.searchUrls).toBe('');
    app.profile = profile; app.searchJobs(); const disconnected = http.expectOne('/api/job-search');
    app.connectionAction('disconnect'); http.expectOne('/api/connections/chatgpt').flush({connected: false}); disconnected.flush(result);
    expect(app.jobResults).toBeNull();
    app.searchJobs(); const changed = http.expectOne('/api/job-search'); app.save(); http.expectOne('/api/profile').flush(profile); changed.flush(result);
    expect(app.jobResults).toBeNull(); expect(app.jobSearchBusy).toBeFalse(); http.verify();
  });

  it('shows actionable bilingual prerequisite failures and hides raw provider errors', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance, http = TestBed.inject(HttpTestingController);
    app.profile = {email: 'user@example.com', country: '', comments: '', instructions: '', official_resume_id: null};
    const checks = [['country_required', 'country'], ['official_resume_required', 'official resume'], ['official_resume_unreadable', 'readable text'], ['context_limit', 'limits'], ['model_required', 'model'], ['authorization_required', 'Authorize'], ['search_in_progress', 'already running']];
    for (const [detail, message] of checks) {
      app.searchJobs(); http.expectOne('/api/job-search').flush({detail}, {status: 409, statusText: 'Conflict'}); expect(app.jobSearchError).toContain(message); expect(app.jobSearchBusy).toBeFalse();
    }
    app.lang = 'es'; app.searchJobs(); http.expectOne('/api/job-search').flush({detail: 'country_required'}, {status: 409, statusText: 'Conflict'}); expect(app.jobSearchError).toContain('país');
    app.searchJobs(); http.expectOne('/api/job-search').flush({detail: 'token private data'}, {status: 502, statusText: 'Failure'}); expect(app.jobSearchError).toContain('no se completó'); expect(app.jobSearchError).not.toContain('token');
    http.verify();
  });
  it('offers bilingual retry recovery when another connection operation is busy', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.connectionAction('status');
    http.expectOne('/api/connections/chatgpt').flush({detail: 'connection_busy'}, {status: 409, statusText: 'Conflict'});
    expect(app.error).toContain('Wait briefly and retry');
    app.lang = 'es';
    app.connection = {connected: true, identity_verified: true, plan_permission: true, pending: false, error: null, email: ''};
    app.inferenceAction('models');
    http.expectOne('/api/connections/chatgpt/models').flush({detail: 'connection_busy'}, {status: 409, statusText: 'Conflict'});
    expect(app.inferenceError).toContain('Espera un momento y reintenta');
    expect(app.inferenceBusy).toBeFalse();
    http.verify();
  });
  it('loads and saves provider models and waits for the explicit completed test', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const fixture = TestBed.createComponent(AppComponent), app = fixture.componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.profile = {email: 'user@example.com', country: '', comments: '', instructions: '', official_resume_id: null};
    app.connection = {connected: true, identity_verified: true, plan_permission: true, pending: false, error: null, email: ''};
    fixture.detectChanges(); http.expectOne('/api/profile').flush({}, {status: 401, statusText: 'Unauthorized'});
    http.expectNone('/api/connections/chatgpt/test');
    app.inferenceAction('models');
    http.expectOne('/api/connections/chatgpt/models').flush({models: [{slug: 'model-a', display_name: 'Model A'}], selected_model: 'model-a'});
    expect(app.selectedModel).toBe('model-a');
    app.inferenceAction('select', 'model-a');
    const selection = http.expectOne('/api/connections/chatgpt/model');
    expect(selection.request.body).toEqual({model: 'model-a'});
    selection.flush({models: [{slug: 'model-a', display_name: 'Model A'}], selected_model: 'model-a'});
    app.inferenceAction('test'); app.inferenceAction('test');
    expect(app.inferenceCompleted).toBeFalse();
    const test = http.expectOne('/api/connections/chatgpt/test');
    expect(test.request.body).toEqual({});
    test.flush({model: 'model-a', output: '<img src=x onerror=alert(1)>', completed: true});
    fixture.detectChanges();
    expect(app.inferenceCompleted).toBeTrue();
    expect(fixture.nativeElement.querySelector('pre').textContent).toContain('<img');
    expect(fixture.nativeElement.querySelector('pre img')).toBeNull();
    expect(fixture.nativeElement.textContent).toContain('consumes account usage');
    app.lang = 'es'; fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('consume uso de la cuenta');
    app.inferenceAction('models');
    expect(app.inferenceOutput).toBe('');
    http.expectOne('/api/connections/chatgpt/models').flush({models: [], selected_model: null});
    expect(app.modelsLoaded).toBeTrue(); expect(app.selectedModel).toBe('');
    http.verify();
  });

  it('discards inference on logout, disconnect and model changes and sanitizes failure', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const connect = () => {app.connection = {connected: true, identity_verified: true, plan_permission: true, pending: false, error: null, email: ''}; app.selectedModel = 'a';};
    connect(); app.inferenceAction('test'); const old = http.expectOne('/api/connections/chatgpt/test');
    app.logout(); http.expectOne('/api/logout').flush({});
    old.flush({model: 'a', output: 'old private', completed: true});
    expect(app.inferenceOutput).toBe(''); expect(app.selectedModel).toBe('');
    connect(); app.inferenceAction('test'); const disconnected = http.expectOne('/api/connections/chatgpt/test');
    app.connectionAction('disconnect');
    disconnected.flush({model: 'a', output: 'old private', completed: true});
    http.expectOne('/api/connections/chatgpt').flush({connected: false});
    expect(app.inferenceOutput).toBe(''); expect(app.models).toEqual([]);
    connect(); app.inferenceAction('test');
    http.expectOne('/api/connections/chatgpt/test').flush({model: 'a', output: 'partial', completed: false});
    expect(app.inferenceCompleted).toBeFalse(); expect(app.inferenceOutput).toBe('');
    app.lang = 'es'; app.inferenceAction('test');
    http.expectOne('/api/connections/chatgpt/test').flush({detail: 'raw secret'}, {status: 502, statusText: 'Failure'});
    expect(app.inferenceError).toContain('no se completó'); expect(app.inferenceError).not.toContain('raw secret');
    app.inferenceCompleted = true; app.inferenceOutput = 'previous';
    app.inferenceAction('select', 'b');
    expect(app.inferenceCompleted).toBeFalse(); expect(app.inferenceOutput).toBe('');
    http.expectOne('/api/connections/chatgpt/model').flush({models: [{slug: 'b', display_name: 'B'}], selected_model: 'b'});
    expect(app.selectedModel).toBe('b');
    http.verify();
  });
  it('renders retryable renewal separately from authorization rejection in both languages', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const fixture = TestBed.createComponent(AppComponent);
    const app = fixture.componentInstance;
    app.profile = {email: 'user@example.com', country: '', comments: '', instructions: '', official_resume_id: null};
    app.connection = {connected: true, identity_verified: true, plan_permission: true, pending: false, error: 'refresh_retryable', email: 'account@example.com'};
    fixture.detectChanges();
    TestBed.inject(HttpTestingController).expectOne('/api/profile').flush({}, {status: 401, statusText: 'Unauthorized'});
    expect(fixture.nativeElement.textContent).toContain('try Renew access again later');
    expect(fixture.nativeElement.textContent).not.toContain('Start a fresh authorization attempt');
    app.connection.connected = false; fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Retry renewal later');
    expect(fixture.nativeElement.textContent).not.toContain('authorization required');
    app.lang = 'es'; fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Se conservó tu autorización guardada');
    expect(fixture.nativeElement.textContent).not.toContain('Inicia una nueva autorización');
    app.connection.error = 'reauthorization_required'; fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Inicia una nueva autorización');
    app.lang = 'en'; fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Start a fresh authorization attempt');
    TestBed.inject(HttpTestingController).verify();
  });
  it('opens official consent without treating a started attempt as connected', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const open = spyOn(app, 'openConsent');
    app.connectionAction('start'); app.connectionAction('start');
    http.expectOne('/api/connections/chatgpt/start').flush({authorization_url: 'https://auth.openai.com/api/accounts/authorize?state=test'});
    expect(open).toHaveBeenCalled(); expect(app.connection).toBeNull();
    app.connectionAction('status');
    http.expectOne('/api/connections/chatgpt').flush({connected: false, identity_verified: true, plan_permission: false, pending: false, error: null, email: 'account@example.com'});
    expect(app.connection?.plan_permission).toBeFalse(); expect(app.connection?.connected).toBeFalse();
    app.connectionAction('disconnect');
    http.expectOne('/api/connections/chatgpt').flush({connected: false, identity_verified: true, plan_permission: false, pending: false, error: null, email: 'account@example.com'});
    expect(app.connectionNotice).toBeTrue(); expect(app.authorizationUrl).toBe('');
    http.verify();
  });

  it('ignores consent and status results after account changes and shows bilingual failures', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const open = spyOn(app, 'openConsent');
    app.connectionAction('start'); const consent = http.expectOne('/api/connections/chatgpt/start');
    app.logout(); http.expectOne('/api/logout').flush({});
    consent.flush({authorization_url: 'https://auth.openai.com/api/accounts/authorize?state=old'});
    expect(open).not.toHaveBeenCalled(); expect(app.authorizationUrl).toBe('');
    app.connectionAction('status'); const status = http.expectOne('/api/connections/chatgpt');
    app.logout(); http.expectOne('/api/logout').flush({});
    status.flush({connected: true, email: 'old@example.com'});
    expect(app.connection).toBeNull();
    app.lang = 'es'; app.connectionAction('start');
    http.expectOne('/api/connections/chatgpt/start').flush({}, {status: 503, statusText: 'Unavailable'});
    expect(app.error).toContain('puerto 1455'); expect(app.connectionBusy).toBeFalse();
    app.lang = 'en'; app.connectionAction('start');
    http.expectOne('/api/connections/chatgpt/start').flush({authorization_url: 'https://evil.invalid/'});
    expect(app.error).toContain('Invalid authorization'); expect(open).not.toHaveBeenCalled();
    http.verify();
  });
  it('preserves unsaved profile fields when selecting an official resume', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.profile = {email: 'user@example.com', country: 'Unsaved', comments: 'Draft', instructions: 'New', official_resume_id: null};
    app.selectOfficial(2);
    http.expectOne('/api/resumes/2/official').flush({email: 'user@example.com', country: '', comments: '', instructions: '', official_resume_id: 2});
    http.expectOne('/api/resumes').flush([]);
    expect(app.profile).toEqual({email: 'user@example.com', country: 'Unsaved', comments: 'Draft', instructions: 'New', official_resume_id: 2});
    http.verify();
  });

  it('clears the file input after a successful upload', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const input = document.createElement('input'); input.type = 'file';
    const files = new DataTransfer(); files.items.add(new File(['pdf'], 'resume.pdf'));
    input.files = files.files; app.fileInput = new ElementRef(input); app.selectedFile = files.files[0];
    app.upload(); http.expectOne('/api/resumes').flush({}); http.expectOne('/api/resumes').flush([]);
    expect(app.selectedFile).toBeNull(); expect(input.files?.length).toBe(0);
    http.verify();
  });

  it('ignores a previous account preview after sign out and sign in', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.prepareContext(); const pending = http.expectOne('/api/search-context');
    app.logout(); http.expectOne('/api/logout').flush({});
    app.login(); http.expectOne('/api/login').flush({email: 'other@example.com', country: '', comments: '', instructions: '', official_resume_id: null});
    http.expectOne('/api/resumes').flush([]);
    http.expectOne('/api/search-preferences').flush({modality: '', city: '', schedule: '', contract: '', language: '', threshold: null, expression: null});
    pending.flush({country: '', comments: 'old private data', instructions: '', resumes: []});
    expect(app.searchContext).toBeNull(); expect(app.contextLoading).toBeFalse();
    http.verify();
  });

  it('ignores previews invalidated by profile or resume changes', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const profile = {email: 'user@example.com', country: '', comments: '', instructions: '', official_resume_id: 1};
    app.profile = profile;
    app.prepareContext(); const beforeSave = http.expectOne('/api/search-context');
    app.save(); http.expectOne('/api/profile').flush(profile);
    beforeSave.flush({country: '', comments: 'stale', instructions: '', resumes: []});
    expect(app.searchContext).toBeNull();
    app.prepareContext(); const beforeSelection = http.expectOne('/api/search-context');
    app.selectOfficial(2); http.expectOne('/api/resumes/2/official').flush({...profile, official_resume_id: 2});
    http.expectOne('/api/resumes').flush([]);
    beforeSelection.flush({country: '', comments: 'stale', instructions: '', resumes: []});
    expect(app.searchContext).toBeNull(); http.verify();
  });
  it('prepares and explicitly copies labeled context', async () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.prepareContext();
    http.expectOne('/api/search-context').flush({country: 'Colombia', comments: 'private', instructions: 'remote', resumes: [{id: 1, filename: 'cv.pdf', role: 'official', status: 'empty', text: ''}]});
    const write = spyOn(navigator.clipboard, 'writeText').and.resolveTo();
    expect(write).not.toHaveBeenCalled();
    await app.copyContext();
    expect(write).toHaveBeenCalled();
    expect(write.calls.mostRecent().args[0]).toContain('Official resume — cv.pdf');
    expect(write.calls.mostRecent().args[0]).toContain('No extractable text');
    http.verify();
  });

  it('reports a missing official resume', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.lang = 'es'; app.prepareContext();
    http.expectOne('/api/search-context').flush({}, {status: 409, statusText: 'Conflict'});
    expect(app.error).toContain('hoja de vida oficial');
    expect(app.searchContext).toBeNull();
    http.verify();
  });
  it('loads a private profile and its resumes after login', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const fixture = TestBed.createComponent(AppComponent);
    const http = TestBed.inject(HttpTestingController);
    const app = fixture.componentInstance;
    app.email = 'user@example.com'; app.password = 'password123'; app.login();
    http.expectOne('/api/login').flush({email: app.email, country: '', comments: '', instructions: '', official_resume_id: null});
    http.expectOne('/api/resumes').flush([]);
    expect(app.profile?.email).toBe('user@example.com');
    http.expectOne('/api/search-preferences').flush({modality: '', city: '', schedule: '', contract: '', language: '', threshold: null, expression: null});
    expect(app.password).toBe('');
    http.verify();
  });

  it('saves grouped preferences and invalidates a stale preview', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const expression = {type: 'group' as const, items: [{type: 'tag' as const, value: '.NET'}, {type: 'group' as const, items: [{type: 'tag' as const, value: 'Angular'}, {type: 'tag' as const, value: 'backend'}], operators: ['OR' as const]}], operators: ['AND' as const]};
    app.preferencesLoaded = true;
    app.preferences.expression = expression;
    app.prepareContext(); const pending = http.expectOne('/api/search-context');
    app.savePreferences(); const save = http.expectOne('/api/search-preferences');
    expect(save.request.body.expression).toEqual(expression);
    save.flush({...app.preferences});
    pending.flush({country: '', comments: '', instructions: '', resumes: []});
    expect(app.searchContext).toBeNull();
    expect(app.expressionText(app.preferences.expression)).toBe('(.NET AND (Angular OR backend))');
    http.verify();
  });

  it('ignores initial profile and account-bound responses after switching accounts', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const old = {email: 'old@example.com', country: '', comments: '', instructions: '', official_resume_id: 1};
    app.ngOnInit(); const initial = http.expectOne('/api/profile');
    app.profile = old; app.loadResumes(); const resumes = http.expectOne('/api/resumes');
    app.save(); const save = http.expectOne('/api/profile');
    app.selectOfficial(1); const selection = http.expectOne('/api/resumes/1/official');
    app.logout(); http.expectOne('/api/logout').flush({});
    app.login(); http.expectOne('/api/login').flush({...old, email: 'new@example.com'});
    http.expectOne('/api/resumes').flush([]);
    http.expectOne('/api/search-preferences').flush({modality: '', city: '', schedule: '', contract: '', language: '', threshold: null, expression: null});
    initial.flush(old); resumes.flush([{id: 1, filename: 'private.pdf', official: true, uploaded_at: ''}]); save.flush(old); selection.flush(old);
    expect(app.profile?.email).toBe('new@example.com'); expect(app.resumes).toEqual([]);
    http.verify();
  });

  it('blocks editing while loading and serializes preference saves', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    app.loadPreferences(); const load = http.expectOne('/api/search-preferences');
    app.savePreferences(); http.expectNone({method: 'PUT', url: '/api/search-preferences'});
    load.flush({modality: '', city: 'Saved', schedule: '', contract: '', language: '', threshold: null, expression: null});
    app.preferences.city = 'New'; app.savePreferences(); const save = http.expectOne({method: 'PUT', url: '/api/search-preferences'});
    app.savePreferences(); app.loadPreferences(); http.expectNone('/api/search-preferences');
    app.preferences.city = 'Later edit'; save.flush({...save.request.body});
    expect(app.preferences.city).toBe('Later edit'); expect(app.preferencesSaving).toBeFalse();
    http.verify();
  });

  it('reports an oversized upload in both languages', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const error = new HttpErrorResponse({status: 413, error: '<html>Request too large</html>'});
    app.fail(error);
    expect(app.error).toContain('10 MB');
    app.lang = 'es'; app.fail(error);
    expect(app.error).toBe('El archivo supera el límite de 10 MB');
  });

  it('clears the selected file and input when signing out', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const app = TestBed.createComponent(AppComponent).componentInstance;
    const http = TestBed.inject(HttpTestingController);
    const input = document.createElement('input'); input.type = 'file';
    const files = new DataTransfer(); files.items.add(new File(['pdf'], 'private.pdf'));
    input.files = files.files;
    app.fileInput = new ElementRef(input); app.selectedFile = files.files[0];
    app.logout(); http.expectOne('/api/logout').flush({});
    expect(app.selectedFile).toBeNull(); expect(input.files?.length).toBe(0);
    http.verify();
  });
});
