import { Component, ElementRef, OnInit, ViewChild } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Observable } from 'rxjs';

interface Profile { email: string; country: string; comments: string; instructions: string; official_resume_id: number | null; }
interface Connection { connected: boolean; identity_verified: boolean; plan_permission: boolean; pending: boolean; error: string | null; email: string; }
interface ModelCatalog { models: {slug: string; display_name: string}[]; selected_model: string | null; }
interface Resume { id: number; filename: string; official: boolean; uploaded_at: string; }
interface ContextResume { id: number; filename: string; role: 'official' | 'supporting'; status: 'available' | 'empty' | 'unavailable'; text: string; }
interface Tag { type: 'tag'; value: string; }
interface Group { type: 'group'; items: (Tag | Group)[]; operators: ('AND' | 'OR')[]; }
interface Preferences { modality: string; city: string; schedule: string; contract: string; language: string; threshold: number | null; expression: Group | null; }
interface SearchContext { country: string; comments: string; instructions: string; resumes: ContextResume[]; preferences: Preferences; }
const emptyPreferences = (): Preferences => ({modality: '', city: '', schedule: '', contract: '', language: '', threshold: null, expression: null});

@Component({selector: 'app-root', standalone: true, imports: [CommonModule, FormsModule], templateUrl: './app.html'})
export class AppComponent implements OnInit {
  @ViewChild('fileInput') fileInput?: ElementRef<HTMLInputElement>;
  lang: 'en' | 'es' = 'en';
  profile: Profile | null = null;
  resumes: Resume[] = [];
  preferences: Preferences = emptyPreferences();
  preferencesLoading = false; preferencesSaving = false; preferencesLoaded = false; authPending = false;
  private accountVersion = 0;
  connection: Connection | null = null;
  connectionBusy = false;
  authorizationUrl = '';
  connectionNotice = false;
  private connectionVersion = 0;
  models: ModelCatalog['models'] = [];
  selectedModel = ''; modelsLoaded = false; inferenceBusy = false;
  inferenceOutput = ''; inferenceError = ''; inferenceCompleted = false;
  private inferenceVersion = 0;
  private clearInference(): void { this.inferenceVersion++; this.models = []; this.selectedModel = ''; this.modelsLoaded = false; this.inferenceBusy = false; this.inferenceOutput = ''; this.inferenceError = ''; this.inferenceCompleted = false; }
  private clearConnection(): void { this.clearInference(); this.connectionVersion++; this.connection = null; this.connectionBusy = false; this.authorizationUrl = ''; this.connectionNotice = false; }
  inferenceAction(action: 'models' | 'select' | 'test', model = ''): void {
    if (this.inferenceBusy || this.connectionBusy || !this.connection?.connected) return;
    const account = this.accountVersion, connection = this.connectionVersion, version = ++this.inferenceVersion;
    this.inferenceBusy = true; this.inferenceOutput = ''; this.inferenceError = ''; this.inferenceCompleted = false;
    const base = '/api/connections/chatgpt';
    const request: Observable<ModelCatalog | {model: string; output: string; completed: boolean}> = action === 'models' ? this.http.get<ModelCatalog>(base + '/models') : action === 'select' ? this.http.put<ModelCatalog>(base + '/model', {model}) : this.http.post<{model: string; output: string; completed: boolean}>(base + '/test', {});
    const current = () => account === this.accountVersion && connection === this.connectionVersion && version === this.inferenceVersion;
    request.subscribe({next: result => {
      if (!current()) return;
      this.inferenceBusy = false;
      if ('models' in result) { this.models = result.models; this.selectedModel = result.selected_model || ''; this.modelsLoaded = true; }
      else if (result.completed === true && result.model === this.selectedModel) { this.inferenceOutput = result.output; this.inferenceCompleted = true; }
      else this.inferenceError = this.t('The response did not complete. Retry the test.', 'La respuesta no se completó. Reintenta la prueba.');
    }, error: (e: HttpErrorResponse) => {
      if (!current()) return;
      this.inferenceBusy = false;
      const code = e.error?.detail;
      const errors: Record<string, [string, string]> = {
        authorization_required: ['Authorize ChatGPT again.', 'Vuelve a autorizar ChatGPT.'],
        access_expired: ['Access expired. Use Renew access or authorize again.', 'El acceso venció. Usa Renovar acceso o vuelve a autorizar.'],
        plan_permission_required: ['Authorize permission to use your ChatGPT plan.', 'Autoriza el permiso para usar tu plan de ChatGPT.'],
        model_unavailable: ['Model unavailable. Reload the catalog.', 'Modelo no disponible. Recarga el catálogo.'],
        model_required: ['Select an available model first.', 'Selecciona primero un modelo disponible.'],
        usage_or_permission_denied: ['Account usage or permission denied. Check your ChatGPT settings and limits.', 'Uso o permiso de la cuenta rechazado. Revisa la configuración y los límites de ChatGPT.'],
        test_in_progress: ['A test is already running. Wait before retrying.', 'Ya hay una prueba en curso. Espera antes de reintentar.'],
        connection_busy: ['Another connection operation is running. Wait briefly and retry.', 'Otra operación de conexión está en curso. Espera un momento y reintenta.']
      };
      const message = errors[code] || ['The provider response did not complete. Check account usage and retry; saved authorization was retained.', 'La respuesta del proveedor no se completó. Revisa el uso de la cuenta y reintenta; se conservó la autorización guardada.'];
      this.inferenceError = this.t(...message);
      if (action === 'select') this.selectedModel = '';
    }});
  }
  openConsent(url: string): void { window.open(url, '_blank', 'noopener,noreferrer'); }
  connectionAction(action: 'status' | 'start' | 'disconnect' | 'refresh'): void {
    if (this.connectionBusy) return;
    const account = this.accountVersion, version = ++this.connectionVersion;
    this.clearInference();
    this.connectionBusy = true; this.error = ''; this.message = ''; this.connectionNotice = false;
    const url = '/api/connections/chatgpt';
    const request = action === 'status' ? this.http.get<Connection>(url) : action === 'disconnect' ? this.http.delete<Connection>(url) : this.http.post<Connection & {authorization_url?: string}>(url + '/' + action, {});
    request.subscribe({next: result => {
      if (account !== this.accountVersion || version !== this.connectionVersion) return;
      this.connectionBusy = false;
      if (action === 'start') {
        const consent = (result as Connection & {authorization_url?: string}).authorization_url || '';
        if (!consent.startsWith('https://auth.openai.com/api/accounts/authorize?')) { this.error = this.t('Invalid authorization address.', 'Dirección de autorización inválida.'); return; }
        this.authorizationUrl = consent; this.openConsent(consent);
        this.connection = null;
      } else { this.connection = result; this.authorizationUrl = ''; this.connectionNotice = action === 'disconnect'; }
    }, error: (e: HttpErrorResponse) => {
      if (account !== this.accountVersion || version !== this.connectionVersion) return;
      this.connectionBusy = false;
      if (e.error?.detail === 'connection_busy') { this.error = this.t('Another connection operation is running. Wait briefly and retry.', 'Otra operación de conexión está en curso. Espera un momento y reintenta.'); return; }
      this.error = this.t('ChatGPT connection failed. Check the local callback on port 1455 and retry authorization.', 'La conexión con ChatGPT falló. Revisa el retorno local en el puerto 1455 y vuelve a autorizar.');
    }});
  }
  searchContext: SearchContext | null = null;
  contextLoading = false;
  private contextVersion = 0;
  private invalidateContext(): void { this.contextVersion++; this.searchContext = null; this.contextLoading = false; }
  email = ''; password = ''; message = ''; error = ''; selectedFile: File | null = null;
  constructor(private http: HttpClient) {}
  t(en: string, es: string): string { return this.lang === 'en' ? en : es; }
  ngOnInit(): void { const version = this.accountVersion; this.http.get<Profile>('/api/profile').subscribe({next: p => { if (version !== this.accountVersion) return; this.profile = p; this.loadResumes(); this.loadPreferences(); }, error: () => {}}); }
  fail(e: HttpErrorResponse): void {
    if (e.status === 413) { this.error = this.t('File exceeds the 10 MB limit', 'El archivo supera el límite de 10 MB'); this.message = ''; return; }
    const detail = typeof e.error?.detail === 'string' ? e.error.detail : '';
    const translations: Record<string, string> = {'Authentication required':'Debes iniciar sesión', 'Invalid credentials':'Credenciales inválidas', 'Email already registered':'Correo ya registrado', 'File must be a PDF':'El archivo debe ser un PDF', 'File must be a valid PDF':'El archivo debe ser un PDF válido', 'File exceeds the 10 MB limit':'El archivo supera el límite de 10 MB', 'Resume not found':'Hoja de vida no encontrada'};
    this.error = this.lang === 'es' ? (translations[detail] || 'No se pudo completar la operación. Revisa los datos e inténtalo de nuevo.') : (detail || 'The request failed. Check your input and try again.'); this.message = '';
  }
  register(): void { const version = this.accountVersion; this.http.post('/api/register', {email: this.email, password: this.password}).subscribe({next: () => {if (version !== this.accountVersion) return; this.error = ''; this.message = this.t('Account created. Please sign in.', 'Cuenta creada. Inicia sesión.');}, error: e => {if (version === this.accountVersion) this.fail(e);}}); }
  login(): void { if (this.authPending) return; this.clearConnection(); const version = ++this.accountVersion; this.authPending = true; this.invalidateContext(); this.http.post<Profile>('/api/login', {email: this.email, password: this.password}).subscribe({next: p => {if (version !== this.accountVersion) return; this.authPending = false; this.invalidateContext(); this.profile = p; this.password = ''; this.error = ''; this.message = ''; this.loadResumes(); this.loadPreferences();}, error: e => {if (version === this.accountVersion) {this.authPending = false; this.fail(e);}}}); }
  logout(): void { if (this.authPending) return; this.clearConnection(); const version = ++this.accountVersion; this.authPending = true; this.preferences = emptyPreferences(); this.preferencesLoading = false; this.preferencesSaving = false; this.preferencesLoaded = false; this.invalidateContext(); this.selectedFile = null; if (this.fileInput) this.fileInput.nativeElement.value = ''; this.profile = null; this.resumes = []; this.message = ''; this.http.post('/api/logout', {}).subscribe({next: () => {if (version === this.accountVersion) this.authPending = false;}, error: e => {if (version === this.accountVersion) {this.authPending = false; this.fail(e);}}}); }
  loadPreferences(): void { if (this.preferencesLoading || this.preferencesSaving || this.preferencesLoaded) return; const version = this.accountVersion; this.preferencesLoading = true; this.http.get<Preferences>('/api/search-preferences').subscribe({next: p => {if (version === this.accountVersion) {this.preferences = p; this.preferencesLoading = false; this.preferencesLoaded = true;}}, error: e => {if (version === this.accountVersion) {this.preferencesLoading = false; this.fail(e);}}}); }
  savePreferences(): void {
    if (!this.preferencesLoaded || this.preferencesLoading || this.preferencesSaving) return;
    const version = this.accountVersion; this.preferencesSaving = true; this.invalidateContext();
    const snapshot = structuredClone(this.preferences);
    this.http.put<Preferences>('/api/search-preferences', snapshot).subscribe({next: () => {if (version !== this.accountVersion) return; this.preferencesSaving = false; this.invalidateContext(); this.error = ''; this.message = this.t('Preferences saved.', 'Preferencias guardadas.');}, error: e => {if (version !== this.accountVersion) return; this.preferencesSaving = false; if (e.status === 422) {this.message = ''; this.error = this.t('Check the percentage (0–100), tag text and groups. Groups must contain items and the expression is limited to 50 items and three nested levels.', 'Revisa el porcentaje (0–100), las etiquetas y los grupos. Los grupos deben contener elementos y la expresión admite hasta 50 elementos y tres niveles anidados.');} else this.fail(e);}});
  }
  addItem(group: Group, type: 'tag' | 'group'): void { if (group.items.length) group.operators.push('AND'); group.items.push(type === 'tag' ? {type: 'tag', value: ''} : {type: 'group', items: [], operators: []}); }
  removeItem(group: Group, index: number): void { group.items.splice(index, 1); if (group.operators.length) group.operators.splice(index === 0 ? 0 : index - 1, 1); }
  expressionText(group: Group | null): string { return group ? '(' + group.items.map((item, i) => (i ? ` ${group.operators[i - 1]} ` : '') + (item.type === 'tag' ? item.value : this.expressionText(item))).join('') + ')' : '—'; }
  preferenceText(p: Preferences | undefined): string { return p ? `${this.t('Modality', 'Modalidad')}: ${p.modality || '—'}; ${this.t('City', 'Ciudad')}: ${p.city || '—'}; ${this.t('Schedule', 'Jornada')}: ${p.schedule || '—'}; ${this.t('Contract', 'Contrato')}: ${p.contract || '—'}; ${this.t('Language', 'Idioma')}: ${p.language || '—'}; ${this.t('Minimum fit', 'Encaje mínimo')}: ${p.threshold ?? '—'}; ${this.t('Tags', 'Etiquetas')}: ${this.expressionText(p.expression)}` : '—'; }
  save(): void { if (!this.profile) return; const version = this.accountVersion; this.invalidateContext(); this.http.put<Profile>('/api/profile', this.profile).subscribe({next: p => {if (version !== this.accountVersion) return; this.invalidateContext(); this.profile = p; this.error = ''; this.message = this.t('Profile saved.', 'Perfil guardado.');}, error: e => {if (version === this.accountVersion) this.fail(e);}}); }
  loadResumes(): void { const version = this.accountVersion; this.http.get<Resume[]>('/api/resumes').subscribe({next: r => {if (version === this.accountVersion) this.resumes = r;}, error: e => {if (version === this.accountVersion) this.fail(e);}}); }
  chooseFile(event: Event): void { this.selectedFile = (event.target as HTMLInputElement).files?.[0] || null; }
  upload(): void { if (!this.selectedFile) return; const version = this.accountVersion; this.invalidateContext(); const form = new FormData(); form.append('file', this.selectedFile); this.http.post('/api/resumes', form).subscribe({next: () => {if (version !== this.accountVersion) return; this.invalidateContext(); this.selectedFile = null; if (this.fileInput) this.fileInput.nativeElement.value = ''; this.error = ''; this.message = this.t('Resume uploaded.', 'Hoja de vida subida.'); this.loadResumes();}, error: e => {if (version === this.accountVersion) this.fail(e);}}); }
  selectOfficial(id: number): void { const version = this.accountVersion; this.invalidateContext(); this.http.put<Profile>(`/api/resumes/${id}/official`, {}).subscribe({next: p => {if (version !== this.accountVersion) return; this.invalidateContext(); if (this.profile) this.profile.official_resume_id = p.official_resume_id; this.error = ''; this.message = this.t('Official resume updated.', 'Hoja de vida oficial actualizada.'); this.loadResumes();}, error: e => {if (version === this.accountVersion) this.fail(e);}}); }
  prepareContext(): void {
    this.invalidateContext(); const version = this.contextVersion; this.error = ''; this.message = ''; this.contextLoading = true;
    this.http.get<SearchContext>('/api/search-context').subscribe({next: context => {if (version !== this.contextVersion) return; this.searchContext = context; this.contextLoading = false;}, error: e => {if (version !== this.contextVersion) return; this.contextLoading = false; if (e.status === 409) this.error = this.t('Select an official resume first.', 'Primero elige una hoja de vida oficial.'); else this.fail(e);}});
  }
  contextStatus(status: ContextResume['status']): string {
    return status === 'empty' ? this.t('No extractable text; the PDF may require OCR.', 'No hay texto extraíble; el PDF puede requerir OCR.') : this.t('Resume text unavailable or exceeds preview limits.', 'El texto no está disponible o supera los límites de la vista previa.');
  }
  async copyContext(): Promise<void> {
    const c = this.searchContext; if (!c) return;
    const sections = [
      `${this.t('Country of residence', 'País de residencia')}: ${c.country || '—'}`,
      `${this.t('Comments', 'Comentarios')}:\n${c.comments || '—'}`,
      `${this.t('Search instructions', 'Instrucciones de búsqueda')}:\n${c.instructions || '—'}`,
      `${this.t('Saved search preferences', 'Preferencias de búsqueda guardadas')}:\n${this.preferenceText(c.preferences)}`,
      ...c.resumes.map(r => `${r.role === 'official' ? this.t('Official resume', 'Hoja de vida oficial') : this.t('Supporting resume', 'Hoja de vida adicional')} — ${r.filename}\n${r.status === 'available' ? r.text : this.contextStatus(r.status)}`)
    ];
    const version = this.accountVersion;
    try { await navigator.clipboard.writeText(sections.join('\n\n')); if (version === this.accountVersion) {this.error = ''; this.message = this.t('Context copied.', 'Contexto copiado.');} }
    catch { if (version === this.accountVersion) {this.message = ''; this.error = this.t('Could not copy the context.', 'No se pudo copiar el contexto.');} }
  }
}
