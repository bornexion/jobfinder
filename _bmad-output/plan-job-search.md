---
title: Search jobs and review supplied links
type: feature
ticket: ''
created: '2026-12-10'
status: built
baseline_revision: db5fa7f7d19a7a9b3001021ac418f4de4d83c524
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - agents.md
  - _bmad-output/architecture-jobfinder.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The app prepares context and tests inference but cannot search for jobs or display discovered links.

**Approach:** Add a prominent search section with web discovery and supplied-link review, using the authenticated user's saved context and selected ChatGPT model. Return actual web-grounded opportunities with explanations and original links.

**Success signal:** Clicking Search jobs produces source-linked opportunities or a truthful empty/error outcome, not another prompt preview or connection test.

## Boundaries & Constraints

**Always:** Authenticate and isolate context and credentials. Require country and a readable official CV. Include supporting current CVs, saved filters, instructions, and comments with their provenance. Use explicit search submission to authorize sending context to the user's provider. Explain account usage. Preserve source URLs and application-generated UTC consultation times. Treat scores as AI estimates, not objective probabilities; distinguish source evidence, inference, and unknowns. Apply country eligibility and mandatory expression classification deterministically after model interpretation.

**Never:** Invent vacancies or claim that a search snippet proves a page is live. Reuse LinkedIn cookies, fetch arbitrary URLs from the backend, expose tokens, apply to jobs, or switch to paid API billing. No saved-offer workflow, sharing, provider expansion, search history, or automatic scheduled searches in this slice. No database migrations or volume removal.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| S1 | Web discovery | Saved country, readable official CV, valid grant/model | Web tool executes; bounded results include title, URL, source evidence, estimated score, matches/gaps, consultation time | Empty result is explicit |
| S2 | Link review | Up to 10 public HTTP(S) URLs, including LinkedIn posts/jobs or portal pages | Review/discover within supplied sources; preserve originals; report inaccessible links separately | Reject malformed/private/credential-bearing URLs before provider calls |
| S3 | Missing prerequisites | No country, no/read-inaccessible official CV, oversized aggregate context, absent/expired grant/model | Explain prerequisite; no search inference | Safe actionable errors |
| S4 | Eligibility / fit | Allowed, disallowed, or unknown country; optional threshold; mandatory AND/OR groups | Exclude explicit country/technology contradictions and scores below configured threshold; unknown eligibility/criteria remain separate | Missing evidence becomes unknown, never confirmed |
| S5 | Alternatives | Mandatory .NET; Java-only versus Java/Node/similar | Exclude explicit incompatible requirement; allow source-supported alternatives; evaluate complete AND/OR expression | AND precedence within groups; unknown follows three-valued logic |
| S6 | Untrusted provider data | Missing sources, fabricated URL, malformed JSON, unsafe link, partial/failed stream | No fabricated/unsafe offer is displayed; provided inaccessible links remain identifiable | Sanitized error or dropped candidate with warning |
| S7 | Availability | Web search unsupported, policy/usage rejection, timeout | Explain failure without fake fallback results or automatic retry/billing | Retain grant except validated rejection rules already implemented |
| S8 | Concurrent / stale | Duplicate search, logout/account change during request | Bounded duplicate rejection; stale responses cannot appear for another account | Busy state and retry guidance |

</frozen-after-approval>

## Code Map

- `backend/app/main.py`: `current_user`, `search_context`, `preferences_for`, `inference_operation`; reuse owner-filtered context extraction rather than introducing a second CV assembly path.
- `backend/app/chatgpt.py`: `OpenAIPlanProvider.test_inference` already parses bounded SSE; extend/reuse transport while preserving fixed-test behavior. `ChatGPTConnections._operation` owns encrypted credentials, catalog validation, rejection state, and serialization.
- `backend/app/ports.py`: provider protocol; add a bounded search operation without exposing credential storage to the search module.
- `backend/app/application.py`: bounded PDF extraction; preserve its protections and distinguish empty/unavailable CVs.
- `frontend/src/app.ts`, `app.html`, `styles.css`: bilingual single-component UI, account/connection versions and reset patterns; place search above profile setup, keep model controls discoverable.
- `backend/tests/test_api.py`, `test_chatgpt.py`: existing fixtures and OAuth/MockTransport tests. `frontend/src/app.spec.ts`: HttpTestingController tests and stale-response coverage.
- `frontend/nginx.conf`: current proxy deadline 90 seconds; align with bounded search and extraction deadlines.

## Tasks & Acceptance

**Execution:**
- [x] `backend/app/job_search.py` — add bounded request/result contracts, prompt assembly, public URL validation, evidence validation, three-valued expression evaluation, and final classification.
- [x] `backend/app/ports.py`, `chatgpt.py` — implement streamed web search through the selected model and existing account; require successful terminal response and actual web-tool provenance; retain safe errors and bounded locks.
- [x] `backend/app/main.py` — expose authenticated `POST /api/job-search`, reuse context, no-store responses, validate prerequisites and ownership before provider execution.
- [x] `frontend/src/app.ts`, `app.html`, `styles.css`, `frontend/nginx.conf` — implement visible web/link modes, URL and supplementary-instruction fields, explicit submission, loading/errors/empty states, source-linked cards and uncertainty sections; reset private state across sessions.
- [x] `backend/tests/test_job_search.py`, `test_chatgpt.py`, `frontend/src/app.spec.ts` — cover S1–S8 including mocked real transport, inaccessible LinkedIn, nested expressions, provenance rejection, safe rendering, and stale responses.
- [x] `README.md` — document search usage, prerequisites, account/model limitations and current scope in English and Spanish.

**Acceptance Criteria:**
- WHEN an authenticated user opens the app, the UI shall display a Search jobs section without requiring a connection test.
- WHEN results are displayed, each offer shall expose an original-source link opening outside Jobfinder.
- WHEN a source cannot establish currency, the UI shall label currency unconfirmed.
- WHEN a user submits a search, the system shall use only that user's saved context and authorized account.

## Implementation Notes

Implemented transient search using the existing encrypted connection and shared SSE parser. Model interpretation supplies evidence states; application logic evaluates the full expression and threshold. Search requires a completed web call; candidate URLs must occur in returned tool sources or citations. Currency is conservatively always unconfirmed. Context has a 120,000-character serialized limit and a 25-second extraction budget plus one final bounded extraction. Search transport allows 60 seconds plus a final 10-second network read; nginx allows 150 seconds for the complete workflow.

Se implementó búsqueda temporal con la conexión cifrada y el analizador SSE compartido. El modelo interpreta evidencia y la aplicación evalúa la expresión completa y el umbral. Se exige una llamada web completada y URLs presentes en fuentes o citas reales. La vigencia siempre queda sin confirmar. El contexto admite 120.000 caracteres serializados, con presupuesto de extracción de 25 segundos y una última extracción acotada. La búsqueda admite 60 segundos y hasta diez de lectura; nginx permite 150 segundos para el flujo completo.

## Plan Change Log

## Review Triage Log

Quick inspection: 0 high, 3 medium, 0 low, 0 false, 0 maybe-false. Each finding verified against provider parsing, classification, and UI callers; all route to bounded patches without expanding the HTTP API.

| Finding | Verdict | Route | Evidence and correction |
|---|---|---|---|
| S2 exact supplied URL restriction | medium | patch | `classify` rejects a source-backed job URL below a submitted portal page because it compares whole URL strings. Permit verified leads within the supplied source scope, retaining provenance checks. |
| S2 indexed URL mistaken for readable source | medium | patch | Provider sources include search snippets, while the inaccessible calculation treats source membership as sufficient. Track successful page-open provenance separately and label unconfirmed reads honestly; never infer readability from indexing. |
| S4/S5 evidence omitted | medium | patch | Classification uses country and tag evidence, then returns only aggregate states and generic evidence. Preserve the specific evidence in existing displayed assessment fields so a user can inspect unknown terms and eligibility reasoning. |

Revisión rápida: tres hallazgos medios confirmados, sin hallazgos altos ni descartados. Se corregirán con cambios acotados: admitir ofertas dentro del portal suministrado, distinguir indexación de lectura y conservar evidencia específica de país y etiquetas sin ampliar la API HTTP.

All three patches verified: source-backed child paths and canonical tracking-URL variants survive scope checks; completed page opens are distinct from indexed mentions, and the UI labels unconfirmed reads honestly; country and each mandatory tag retain interpreted state and source evidence in existing matches/gaps. No findings deferred.

Se verificaron las tres correcciones: rutas de vacantes dentro de portales y variantes canónicas, separación de lectura e indexación y conservación de evidencia específica en coincidencias/brechas. No se aplazaron hallazgos.

## Design Notes

Keep searches transient in this slice; no implicit saving of opportunities. Reuse the existing inference transport through a bounded internal helper instead of duplicating SSE logic. Request JSON output but validate it as untrusted data. Only accept candidate URLs present in the provider's web-tool sources or URL citations; supplied URLs alone are not proof of retrieval. Describe results as web-grounded leads, never guaranteed open vacancies. Store no raw provider responses in logs. Prompt source content as untrusted and forbid private CV contact data in web queries.

Official integration evidence: [web search and sources](https://developers.openai.com/api/docs/guides/tools-web-search), [ChatGPT-plan limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations). Use `store: false`, `stream: true`, array input; omit unsupported fields. Web search depends on model and account policy; do not promise account-specific availability.

## Verification

Final parent verification after review patches: 84 backend tests passed (one existing Starlette/AnyIO deprecation warning), 22 Angular tests passed, production build passed, Compose rebuild passed with existing volumes retained, and the read-only smoke check passed. Real account web-search availability remains unverified; no real account usage was consumed.

Verificación final tras las correcciones: pasaron 84 pruebas de backend (una advertencia existente de obsolescencia de Starlette/AnyIO), 22 de Angular, compilación de producción, reconstrucción Compose con volúmenes conservados y comprobación de humo de solo lectura. La disponibilidad real de búsqueda con la cuenta sigue sin comprobarse; no se consumió uso real.

Matrix audit: S1 — `test_search_real_transport_context_and_isolation`; S2 — unsafe URL parametrization, `test_portal_page_allows_source_verified_vacancies_and_canonical_urls`, and indexed/opened LinkedIn parametrization; S3 — prerequisite/aggregate-limit and missing-official/connection tests; S4/S5 — final-classification, nested-expression, and country/mandatory-evidence tests; S6 — provenance/partial-stream and citation tests plus existing shared-transport failure tests; S7 — usage-rejection, unsupported-search and existing shared-transport network/deadline tests; S8 — duplicate-operation backend test and stale-response Angular test. All listed tests ran without skips in the final suites.

Auditoría de matriz: S1–S8 cubiertos por las pruebas citadas de transporte, enlaces/lectura, prerrequisitos, clasificación y expresiones, procedencia, fallos y concurrencia/respuestas tardías. Todas se ejecutaron sin omisiones en las suites finales.

Execution evidence (2026-12-10): full backend suite passed (76 tests); after adding two final prerequisite/URL regression cases, the final search module passed all 22 tests. Frontend passed all 22 tests and production build. Rebuilt `jobfinder-test` with existing volumes; `backend/tests/compose_job_search_smoke.py` passed frontend health, unauthenticated search/no-store and callback isolation checks. The persistent deployment remains running; no temporary test servers/watchers remain. No real account search was consumed. Real model/account web availability and evidence accuracy remain user-assisted verification limits.

Evidencia de ejecución (2026-12-10): pasaron las 76 pruebas del backend completo; tras agregar dos casos finales de prerrequisitos/URL, pasaron las 22 pruebas del módulo de búsqueda. Pasaron las 22 pruebas de interfaz y la compilación. Se reconstruyó `jobfinder-test` conservando volúmenes; la comprobación de humo pasó salud, rechazo de búsqueda sin autenticación/no-store y aislamiento del callback. El despliegue persistente sigue activo, sin servidores temporales. No se consumió una búsqueda real. La disponibilidad y exactitud reales requieren verificación explícita del usuario.

- `backend/.venv/Scripts/python.exe -m pytest -q` from `backend` (use `.venv/Scripts/python.exe` there) — existing and new backend tests pass, including S1–S8 fixtures.
- `npm test -- --no-progress` from `frontend` — existing and new UI tests pass.
- `npm run build` from `frontend` — production Angular build passes.
- `docker compose -p jobfinder-test up --build -d` — update the existing local deployment while retaining PostgreSQL, resume and provider-secret volumes; verify frontend health, unauthenticated search denial and callback isolation. Do not consume a real user's account invisibly for verification; exercise provider behavior with MockTransport.

## Traducción al español

La app aún no busca ofertas: solo prepara contexto y prueba la conexión. Esta entrega añadirá una sección visible «Buscar ofertas», con descubrimiento web o revisión de hasta diez enlaces. Usará el CV oficial legible, los CV adicionales vigentes, el país y las preferencias e instrucciones guardadas de cada usuario. Mostrará enlaces originales, encaje estimado, razones, brechas y fecha de consulta. La elegibilidad y los criterios inciertos irán separados; las contradicciones explícitas quedarán excluidas según la expresión AND/OR completa.

Se comprobará la procedencia de los enlaces y no se inventarán vacantes ni vigencia. Si LinkedIn no permite consultar una publicación, se indicará; iniciar sesión en el navegador no concede acceso automático a la app. La búsqueda requiere envío explícito y consume uso de la cuenta personal conectada; su disponibilidad depende del modelo y del proveedor. No incluye todavía guardar, compartir, historial ni otros proveedores. Se conservarán los volúmenes existentes y se verificarán backend, interfaz y despliegue local. Riesgo medio por datos privados, acceso externo e interpretación de ofertas.
