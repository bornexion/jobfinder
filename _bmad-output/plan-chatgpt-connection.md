---
title: Connect a local ChatGPT account
type: feature
created: '2026-12-10'
status: built
review: quick
review_source: pinned
lenses_ran:
  - quick
baseline_revision: a4e546c5130f419f711e9f968bdbf2c8adde01fa
route: full
route_source: auto
risk: high
context:
  - agents.md
  - _bmad-output/prd-jobfinder.md
  - _bmad-output/architecture-jobfinder.md
---

<frozen-after-approval reason="User-approved local provider connection">

## Intent

Let a signed-in Jobfinder user explicitly authorize their own eligible ChatGPT account for future AI use on a local installation. Success means an authorized user can connect, see the real connection and plan-permission status, and disconnect without exposing credentials to other users or the browser. No separate API key is required by the documented ChatGPT plan flow.

## Boundaries & Constraints

**Always:** Respect profile and credential isolation (INV-1, INV-21, INV-25); use the official supported Sign in with ChatGPT flow with user consent and validate identity and granted scopes; keep tokens out of logs, exports, responses and browser storage; make failures and unavailable plan permission clear; support a local Docker Compose installation without destroying existing volumes or data.

**Never:** Reuse browser cookies or another application's credential file; claim a session is connected based only on identity sign-in; require a paid API key; run job searches, expose credentials to another user, or promise compatibility with a shared cloud installation in this delivery. Do not claim an actual inference or web search has succeeded if only authorization was tested.

## I/O & Edge-Case Matrix

| Scenario | Input / state | Expected behavior |
|---|---|---|
| Start | Authenticated user initiates local connection | Start a fresh authorization attempt bound to this user; open an official browser consent URL. |
| Success | Valid callback, identity and required plan scope | Save protected credentials for the initiating user; report connected and plan permission enabled. |
| Declined or invalid | Denial, expired state, mismatched state, nonce, signature or callback | Reject safely; no connection or credentials are exposed or silently associated with another user. |
| Missing scope | Identity is valid, plan permission not granted | Clearly report plan use unavailable; do not claim the connection is ready for AI requests. |
| Isolation | A second Jobfinder account checks or disconnects | It cannot see or affect the first user's credentials or connection. |
| Disconnect | Owner disconnects | Remove local usable credentials and report disconnected; do not claim provider-side revocation unless actually performed. |
| Restart | Local containers are recreated with retained data | Persist protected connection data and host identifier without changing existing profile or PDF data. |

</frozen-after-approval>

## Code Map

- `backend/app/main.py` — authenticated FastAPI routes, `current_user`, cookie sessions and initialization; add connection routes without exposing tokens.
- `backend/app/models.py` and `backend/app/ports.py` — user-owned data and infrastructure boundaries; introduce only what is needed for isolated provider credentials.
- `backend/app/adapters.py` — existing local file-storage adapter; keep resumes and provider secrets separate.
- `backend/tests/test_api.py` — isolated authenticated API test fixtures; use fake OAuth/provider responses and cross-user checks.
- `frontend/src/app.ts`, `frontend/src/app.html`, `frontend/src/app.spec.ts` — bilingual profile UI, account-version guards and tests.
- `compose.yaml`, `backend/Dockerfile`, `README.md` — localhost-only deployment, persistent volumes, dependencies and bilingual setup documentation.

## Tasks & Acceptance

**Execution:**

- [x] `backend/` — implement the documented OAuth authorization-code + PKCE flow, callback and identity verification using maintained libraries; validate state, nonce, issuer, signature, audience and granted scope, and bind each pending attempt to the initiating Jobfinder user.
- [x] `backend/`, `compose.yaml` — protect credential records per user, maintain host identity, support atomic token refresh and disconnect, and make the official loopback callback reachable from the same local machine without opening it publicly or changing existing data volumes.
- [x] `frontend/src/` — provide bilingual connection, status, errors and disconnect controls with stale-response safeguards; never expose credentials.
- [x] `backend/tests/`, `frontend/src/app.spec.ts` — cover every matrix row using deterministic provider mocks, including authorization rejection, reconnect, concurrent attempts, cross-user isolation and persistence.
- [x] `README.md` — explain local setup, callback port, consent, security assumptions, account eligibility, disconnect semantics, and the need for a separate real-account smoke test; include English and Spanish.

**Acceptance Criteria:**

- WHEN an authenticated local user chooses to connect, the application shall use the documented OpenAI consent flow and identify the result as connected only after verifying identity and the plan-use scope.
- WHEN another Jobfinder user requests connection status or disconnects, the application shall neither expose nor alter the first user's connection.
- WHEN an authorization attempt fails or is declined, the application shall present a clear failure without storing unvalidated credentials.

## Implementation Notes

The additive `provider_connections` table stores one encrypted payload per authenticated user. The separate `provider_secrets` volume holds a Fernet key and stable UUID host ID; existing database and PDF volumes retain their names and contents. A dedicated callback process shares the same database and secret volume and publishes only `127.0.0.1:1455`. PostgreSQL row locks and per-user runtime file locks serialize attempts, refresh and disconnect. A newer attempt supersedes the previous pending attempt, while a validated active connection survives failed reauthorization. Issued client registration survives a failed code exchange without being treated as a verified identity. Disconnect clears all locally usable tokens and retains only account/client metadata; provider revocation is explicitly unconfirmed.

La tabla adicional `provider_connections` conserva un registro cifrado por usuario autenticado. El volumen separado `provider_secrets` guarda la clave Fernet y el UUID estable del equipo; los volúmenes de base de datos y PDF conservan sus nombres y contenido. Un proceso de retorno comparte esos datos y publica únicamente `127.0.0.1:1455`. Bloqueos de filas y archivos serializan intentos, renovación y desconexión. Un nuevo intento sustituye al pendiente anterior sin reemplazar una conexión validada cuando falla la reautorización. El cliente registrado se conserva si falla el intercambio sin afirmar identidad verificada. Desconectar elimina los tokens locales y conserva metadatos de cuenta/cliente; no se confirma revocación remota.

## Plan Change Log

## Review Triage Log

- Medium / patch — Refresh caught every exception and committed removal of the existing token set. Temporary connection errors, rate limits and upstream outages must preserve the existing grant and report a retryable failure; definitive authorization rejection still requires reauthorization.
- Medium / patch — Non-ASCII state reached `compare_digest` outside safe handling, and an unbounded numeric user prefix could reach SQL. Validate the callback state format and identifier bounds before comparison or database access.

Both patches are complete with regression coverage: temporary failures preserve the saved token set and report a retryable state, while definitive rejection removes unusable tokens; callback state format and user ID bounds are checked before record access.

Se corrigieron ambos hallazgos con pruebas de regresión: los fallos temporales conservan los tokens e indican que se puede reintentar; el rechazo definitivo elimina los tokens inutilizables. Se validan el formato del estado y los límites del identificador antes de consultar registros.

## Design Notes

The provider documents an OAuth loopback callback on `127.0.0.1`; a container loopback is not the user's host loopback. The implementation must explicitly bridge this on a host-local-only port and test the full routing. The provider's local/open-source and self-hosted VM guidance does not establish that a publicly hosted shared multi-user service is eligible; that deployment remains unverified.

Follow official documentation: [overview](https://developers.openai.com/siwc/token-sharing-open-source), [sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in), [Codex app-server](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server), and [preview limitations](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations). Actual plan entitlement and web-search availability depend on the user's account, workspace and model.

## Verification

Final verification after review patches: 29 backend tests and 15 Angular tests passed; production build passed. Updated the existing `jobfinder-test` local deployment with retained PostgreSQL/PDF volumes and the additional secret volume. HTTP checks returned frontend 200, callback health 200 and unauthenticated connection status 401. Real user consent is still pending.

Verificación final tras las correcciones: pasaron 29 pruebas del backend, 15 de Angular y la compilación de producción. Se actualizó `jobfinder-test` conservando sus volúmenes de PostgreSQL y PDF y añadiendo el volumen de claves. Respondieron frontend 200, salud del callback 200 y estado de conexión sin sesión 401. Sigue pendiente el consentimiento real del usuario.

Implemented verification: backend 16 tests passed; frontend 14 ChromeHeadless tests passed; frontend production build passed. The first sandbox browser run failed to launch Chrome (Windows GPU/encryption access); the scoped elevated rerun passed. An isolated Compose project (`jobfinder-chatgpt-check`, override `compose-chatgpt-check.yaml`) built and verified host loopback callback routing with denied consent, then recreated containers with retained volumes and verified encrypted mock credentials, host ID, profile, official PDF and callback outcome. Its containers and network were stopped/removed; its test volumes were retained. Existing `jobfinder-test` containers and volumes were untouched. No actual account consent, inference or web search was performed.

Verificación realizada: 16 pruebas backend y 14 pruebas frontend con ChromeHeadless aprobadas; compilación de producción aprobada. Chrome no inició dentro del sandbox por restricciones de GPU/cifrado de Windows; la repetición con permisos específicos pasó. El proyecto Compose aislado comprobó el retorno local con consentimiento rechazado y la conservación de credenciales simuladas cifradas, UUID, perfil, PDF oficial y resultado del callback al recrear contenedores. Sus contenedores y red se cerraron y retiraron, conservando los volúmenes de prueba. No se modificaron los contenedores ni volúmenes existentes de `jobfinder-test`. No se realizó consentimiento real, inferencia ni búsqueda web.

- `backend/.venv/Scripts/python.exe -m pytest -q` — API and isolation tests pass.
- `npm test -- --no-progress` and `npm run build` in `frontend/` — UI tests and build pass.
- Test a local Compose loopback and volume recreation with an isolated test configuration when Docker is available. An actual account consent and inference test requires the user's participation and must be reported separately, not simulated as success.

# Traducción al español

Permitir que cada usuario de una instalación local conecte explícitamente su propia cuenta elegible de ChatGPT y vea si autorizó el uso del plan. La conexión debe aislarse por usuario; no se reutilizarán cookies del navegador ni se expondrán credenciales. Desconectar elimina las credenciales locales, sin prometer revocación en OpenAI si no se ha realizado.

El inicio de sesión utiliza el mecanismo oficial con consentimiento, PKCE, validación de identidad y permisos. Docker deberá dirigir el retorno local del navegador correctamente sin exponerlo públicamente. Se conservarán las credenciales protegidas, el identificador de instalación, los perfiles y los PDF entre recreaciones con volúmenes retenidos. La búsqueda de ofertas, la ejecución real de Codex y el despliegue compartido en la nube quedan para entregas posteriores. Las pruebas con una cuenta real requieren participación del usuario y se informarán por separado de las pruebas simuladas.
