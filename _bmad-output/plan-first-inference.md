---
title: Verify a first ChatGPT inference
type: feature
created: '2026-12-10'
status: built
review: quick
review_source: pinned
lenses_ran:
  - quick
baseline_revision: be6538b5646562620311c611c864309ab795daec
route: full
route_source: auto
risk: high
context:
  - agents.md
  - _bmad-output/architecture-jobfinder.md
  - _bmad-output/plan-chatgpt-connection.md
---

<frozen-after-approval reason="User requested continuation of the authorized per-user AI integration">

## Intent

Allow a signed-in user to choose a model from their authorized ChatGPT account's catalog and explicitly send a brief, fixed connection-test request. Success means the UI shows a completed provider response only after the real response stream reports completion. This is the smallest operational check before job discovery and will work without any resume.

## Boundaries & Constraints

**Always:** Use only the requesting user's authorized grant (INV-21, INV-25); keep credentials inside the backend; list models from the provider rather than hardcoding an assumed entitlement (INV-20); label the check as consuming account usage; send only a fixed non-sensitive test prompt after an explicit click; show clear bilingual pending, success and failure states; preserve existing data and refresh behavior.

**Never:** Send profile fields, PDFs, search instructions or private context; run tests automatically at login; require a separate API key; claim a model is usable based only on catalog membership; expose raw provider errors or tokens; run web search or tools, calculate matches, or claim Codex CLI execution is implemented.

## I/O & Edge-Case Matrix

| Scenario | Input/state | Expected behavior |
|---|---|---|
| Unauthorized | Missing app session, missing grant, missing plan scope or expired access | Deny catalog and inference access with clear recovery; do not send provider requests using an unusable grant. |
| Catalog | Valid per-user grant and visible provider models | Show returned display names/order; use the selected slug; empty catalogs are explicit. |
| Selection | User selects a visible model | Persist selection privately; restore it when still available; reject models not in the current catalog. |
| Completed | Fixed request emits output and response.completed | Show success and bounded plain-text output only after completed inference. |
| Failed | HTTP errors, quota denial, failed/incomplete event, invalid data, timeout or truncated stream | Show a sanitized failure; partial output must never appear as completed success; preserve tokens on temporary failures. |
| Isolation | Account switch, logout or disconnect while request is pending | Ignore stale results and clear selection/results from the old account; users cannot access one another's credentials or selections. |
| Persistence | Backend/service restarts with retained data | Keep saved per-user selection without changing profile, PDF or provider registration. |

</frozen-after-approval>

## Code Map

- `backend/app/chatgpt.py` — `ChatGPTConnections._record` owns encrypted per-user state and locks; `OpenAIPlanProvider` is the existing injectable HTTP adapter. Never return bearer credentials from this module. `_record` commits only on successful context exit; persist necessary error state before raising sanitized failures.
- `backend/app/ports.py` — extend the existing provider protocol for catalog and fixed inference; do not introduce a parallel credential system.
- `backend/app/main.py` — authenticated connection route family and no-store responses. Keep inference out of the unauthenticated callback app.
- `backend/tests/test_chatgpt.py`, `backend/tests/test_api.py` — reusable authenticated fixtures, RSA tokens and HTTP mocks.
- `frontend/src/app.ts`, `frontend/src/app.html`, `frontend/src/app.spec.ts` — existing bilingual ChatGPT card, account/connection versions and stale-response guards. Extend these for catalog, selection and test result lifecycle.
- `frontend/nginx.conf` — proxy timeout must allow the bounded request or fail clearly.
- `README.md` — revise the claims that AI execution is unavailable and document the explicit check.

## Tasks & Acceptance

- [x] `backend/app/chatgpt.py`, `backend/app/ports.py` — implement catalog loading, validated per-user selection and fixed non-sensitive inference using the official plan-token endpoints. Save selection in encrypted JSON, avoiding schema migration. Use finite network/request deadlines, bounded stream bytes/output, no automatic inference retry, and success only on the provider completion event. Keep expired-grant recovery explicit through existing renewal/authorization controls.
- [x] `backend/app/main.py` — add authenticated catalog/selection/test operations with validated input, safe error codes and private/no-store responses. Serialize state changes consistently with disconnect and refresh; prevent duplicate in-flight tests per user. Do not expose arbitrary prompting or client-selected upstream URLs.
- [x] `frontend/src/` — show a model picker, loading/empty state, saved selection and explicit test button explaining account usage. Present plain-text output on success and useful bilingual errors. Clear or invalidate results on account/model/connection changes; disable duplicate submissions.
- [x] `backend/tests/`, `frontend/src/app.spec.ts` — cover all matrix rows with mocked HTTP and real SSE framing, including terminal failure after text, interrupted streams, account isolation and persisted selection; keep existing tests passing.
- [x] `README.md` — describe usage, limits, and real-account verification separately from simulated tests, in English and Spanish. Preserve local Compose setup and volumes.

**Acceptance Criteria:**

- WHEN the user clicks the test button, the app shall send only the documented fixed test prompt using that user's selected model and credentials.
- WHEN a stream ends without confirmed completion, the app shall report failure rather than success.
- WHEN a user changes account or disconnects, the UI shall clear the previous account's model and inference state.

## Implementation Notes

Added authenticated catalog GET, model-selection PUT and fixed-test POST operations. Selection remains in the encrypted per-user record. Tests use the current visible catalog and exactly `Say exactly: Hello, world!`, without profile or resume data. Stream parsing handles fragmented UTF-8, CRLF and multi-line SSE data; completion requires a valid `response.completed` event and bounded nonempty text. Limits are 256 KiB and 4,096 output characters, with finite network and total consumption deadlines. No automatic inference retry occurs. A separate per-user cross-process test lock rejects duplicates; existing record locks serialize renewal and disconnect. Bilingual UI state invalidates on account, connection and model operations.

Se añadieron operaciones autenticadas GET de catálogo, PUT de selección y POST de prueba fija. La selección permanece cifrada por usuario. La prueba valida el catálogo visible actual y envía exactamente `Say exactly: Hello, world!`, sin perfil ni CV. El análisis admite UTF-8 fragmentado, CRLF y datos SSE multilínea; exige `response.completed` válido y texto no vacío acotado. Se limitan la respuesta a 256 KiB y la salida a 4.096 caracteres, con plazos finitos y sin reintentos automáticos. Un bloqueo por usuario rechaza pruebas duplicadas; los bloqueos existentes serializan renovación y desconexión. La interfaz bilingüe invalida el estado al cambiar cuenta, conexión o modelo.

## Plan Change Log

## Review Triage Log

- Medium / patch — Provider 401 only set an error flag, which `start()` cleared before new consent completed; retain an unusable rejected grant state until validated replacement or renewal.
- Medium / patch — Token expiry could pass during catalog retrieval; recheck immediately before the usage-consuming inference request.
- Medium / patch — The instance-wide record lock held slow provider calls and blocked unrelated users, with unbounded acquisition waits; retain per-user serialization, bound waits, and report a sanitized retryable busy state.

Se verificaron tres hallazgos de severidad media y se enviaron a corrección: no reactivar acceso rechazado al iniciar consentimiento, comprobar vencimiento antes de inferencia y evitar bloqueo global entre usuarios con esperas acotadas.

All three patches passed regression tests. Rejected access has an independent persistent flag cleared only after validated replacement/renewal. Usability is checked again before inference. Per-user locks have finite waits, database row locks reject contention immediately, and API/callback busy responses are sanitized. The catalog deadline now includes request initiation. No findings were deferred.

Las tres correcciones pasaron pruebas de regresión. El rechazo queda registrado de forma independiente hasta validar una sustitución o renovación. Se comprueba el acceso justo antes de inferencia. Los bloqueos son por usuario, con esperas finitas y rechazo inmediato de contención en filas; las respuestas de operación ocupada son seguras. El plazo del catálogo incluye el inicio de la solicitud. No quedaron hallazgos aplazados.

## Design Notes

Reuse existing provider state and its refresh semantics; a new adapter method is enough. Official contracts: [models and inference](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference) and [preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations). Model catalog uses `models` with visible entries, `slug` and `display_name`. Send OAuth bearer to the public Responses endpoint with array input, `store: false`, `stream: true`; do not send unsupported parameters such as `max_output_tokens`. Bound local consumption and wait for `response.completed`; interrupted/incomplete/failed streams are not success. Model selection is configuration, not an entitlement check.

On the current local deployment there are no saved provider connection records. Implement and test using mocks; actual consent and inference await a connected user. Continue within the user's authorization to advance the integration; no additional design decision requires another approval.

## Verification

Final verification after review: 56 backend tests and 18 Angular tests passed, as did the production build. Updated `jobfinder-test` with retained volumes; HTTP checks returned frontend 200, callback health 200 and unauthenticated catalog 401. Real-account consent and inference remain pending; no real request was sent.

Verificación final tras la revisión: pasaron 56 pruebas de backend, 18 de Angular y la compilación de producción. Se actualizó `jobfinder-test` conservando los volúmenes; frontend 200, salud del callback 200 y catálogo sin sesión 401. El consentimiento y la inferencia con una cuenta real siguen pendientes; no se envió una solicitud real.

Implemented verification: 51 backend tests and 17 ChromeHeadless Angular tests passed; production build passed. The first sandbox Angular setup stalled and was stopped; the scoped elevated run completed successfully. `git diff --check` passed. Rebuilt the existing `jobfinder-test` deployment preserving named volumes: frontend and callback health returned 200, unauthenticated model catalog returned 401 with private/no-store, and the callback app rejected the catalog route with 404. No real account was connected and no real inference was sent. Test processes completed; no Angular watcher remained.

Verificación implementada: pasaron 51 pruebas backend y 17 de Angular con ChromeHeadless; compilación de producción aprobada. El primer inicio de Angular en el sandbox se estancó y se detuvo; la ejecución elevada acotada terminó correctamente. `git diff --check` pasó. Se reconstruyó `jobfinder-test` conservando los volúmenes: frontend y salud del callback respondieron 200, catálogo sin sesión 401 con private/no-store y catálogo en la aplicación callback 404. No se conectó una cuenta real ni se envió inferencia real. Los procesos de prueba terminaron y no quedó un watcher de Angular.

- In `backend`: `.venv/Scripts/python.exe -m pytest -q` — all relevant API/provider tests pass.
- In `frontend`: `npm test -- --no-progress` and `npm run build` — tests and production build pass.
- `git diff --check` — no whitespace errors.
- Update existing local deployment with `docker compose -p jobfinder-test up --build -d`, preserving all named volumes; confirm frontend, callback and unauthenticated-route behavior. Do not run real-account inference without a connected user and an explicit test action.

# Traducción al español

Permitir elegir un modelo del catálogo de la cuenta autorizada y probar una primera respuesta con un mensaje fijo breve, sin datos del perfil ni CV. La prueba consume uso de la cuenta y se ejecuta solo al pulsar el botón. La selección se guarda por usuario; el catálogo no demuestra acceso efectivo al modelo.

Se declarará éxito únicamente tras recibir la confirmación final del proveedor. Los fallos de red, cuota, datos inválidos o transmisión interrumpida deben producir errores claros, sin mostrar salida parcial como éxito ni borrar credenciales por fallos temporales. Se aislarán cuentas y resultados, y se conservarán datos existentes y volúmenes. Las pruebas simuladas cubren catálogo, selección, transmisión y aislamiento; la prueba con una cuenta real sigue pendiente de conexión y acción del usuario. Esta entrega prepara la integración de búsquedas posterior.
