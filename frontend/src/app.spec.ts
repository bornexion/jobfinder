import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { ElementRef } from '@angular/core';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { AppComponent } from './app';

describe('AppComponent', () => {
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
