import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { ElementRef } from '@angular/core';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { AppComponent } from './app';

describe('AppComponent', () => {
  it('loads a private profile and its resumes after login', () => {
    TestBed.configureTestingModule({imports: [AppComponent], providers: [provideHttpClient(), provideHttpClientTesting()]});
    const fixture = TestBed.createComponent(AppComponent);
    const http = TestBed.inject(HttpTestingController);
    const app = fixture.componentInstance;
    app.email = 'user@example.com'; app.password = 'password123'; app.login();
    http.expectOne('/api/login').flush({email: app.email, country: '', comments: '', instructions: '', official_resume_id: null});
    http.expectOne('/api/resumes').flush([]);
    expect(app.profile?.email).toBe('user@example.com');
    expect(app.password).toBe('');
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
