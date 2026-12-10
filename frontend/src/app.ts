import { Component, ElementRef, OnInit, ViewChild } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';

interface Profile { email: string; country: string; comments: string; instructions: string; official_resume_id: number | null; }
interface Resume { id: number; filename: string; official: boolean; uploaded_at: string; }

@Component({selector: 'app-root', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './app.html'})
export class AppComponent implements OnInit {
  @ViewChild('fileInput') fileInput?: ElementRef<HTMLInputElement>;
  lang: 'en' | 'es' = 'en';
  profile: Profile | null = null;
  resumes: Resume[] = [];
  email = ''; password = ''; message = ''; error = ''; selectedFile: File | null = null;
  constructor(private http: HttpClient) {}
  t(en: string, es: string): string { return this.lang === 'en' ? en : es; }
  ngOnInit(): void { this.http.get<Profile>('/api/profile').subscribe({next: p => { this.profile = p; this.loadResumes(); }, error: () => {}}); }
  fail(e: HttpErrorResponse): void {
    if (e.status === 413) { this.error = this.t('File exceeds the 10 MB limit', 'El archivo supera el límite de 10 MB'); this.message = ''; return; }
    const detail = typeof e.error?.detail === 'string' ? e.error.detail : '';
    const translations: Record<string, string> = {'Authentication required':'Debes iniciar sesión', 'Invalid credentials':'Credenciales inválidas', 'Email already registered':'Correo ya registrado', 'File must be a PDF':'El archivo debe ser un PDF', 'File must be a valid PDF':'El archivo debe ser un PDF válido', 'File exceeds the 10 MB limit':'El archivo supera el límite de 10 MB', 'Resume not found':'Hoja de vida no encontrada'};
    this.error = this.lang === 'es' ? (translations[detail] || 'No se pudo completar la operación. Revisa los datos e inténtalo de nuevo.') : (detail || 'The request failed. Check your input and try again.'); this.message = '';
  }
  register(): void { this.http.post('/api/register', {email: this.email, password: this.password}).subscribe({next: () => {this.error = ''; this.message = this.t('Account created. Please sign in.', 'Cuenta creada. Inicia sesión.');}, error: e => this.fail(e)}); }
  login(): void { this.http.post<Profile>('/api/login', {email: this.email, password: this.password}).subscribe({next: p => {this.profile = p; this.password = ''; this.error = ''; this.message = ''; this.loadResumes();}, error: e => this.fail(e)}); }
  logout(): void { this.http.post('/api/logout', {}).subscribe({next: () => {this.selectedFile = null; if (this.fileInput) this.fileInput.nativeElement.value = ''; this.profile = null; this.resumes = []; this.message = '';}, error: e => this.fail(e)}); }
  save(): void { if (!this.profile) return; this.http.put<Profile>('/api/profile', this.profile).subscribe({next: p => {this.profile = p; this.error = ''; this.message = this.t('Profile saved.', 'Perfil guardado.');}, error: e => this.fail(e)}); }
  loadResumes(): void { this.http.get<Resume[]>('/api/resumes').subscribe({next: r => this.resumes = r, error: e => this.fail(e)}); }
  chooseFile(event: Event): void { this.selectedFile = (event.target as HTMLInputElement).files?.[0] || null; }
  upload(): void { if (!this.selectedFile) return; const form = new FormData(); form.append('file', this.selectedFile); this.http.post('/api/resumes', form).subscribe({next: () => {this.selectedFile = null; this.error = ''; this.message = this.t('Resume uploaded.', 'Hoja de vida subida.'); this.loadResumes();}, error: e => this.fail(e)}); }
  selectOfficial(id: number): void { this.http.put<Profile>(`/api/resumes/${id}/official`, {}).subscribe({next: p => {this.profile = p; this.error = ''; this.message = this.t('Official resume updated.', 'Hoja de vida oficial actualizada.'); this.loadResumes();}, error: e => this.fail(e)}); }
}
