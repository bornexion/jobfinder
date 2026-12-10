---
title: First delivery — account and resume profile
type: feature
created: '2026-12-09'
status: built
review: quick
review_source: pinned
lenses_ran:
  - quick
baseline_revision: 728d7c05050bf23074312373808bd14eb400137b
route: full
route_source: auto
risk: high
context:
  - agents.md
  - _bmad-output/first-delivery-jobfinder.md
  - _bmad-output/architecture-jobfinder.md
---

<frozen-after-approval reason="User-approved first delivery and onboarding behavior">

## Intent

Create the first end-to-end account and private profile: users register, sign in, save profile context, upload PDFs, and explicitly select an official resume. Success means two users can use these functions without seeing one another's records, with records and PDFs surviving container recreation when volumes remain.

## Boundaries & Constraints

**Always:** Keep per-user data isolated; permit accounts without a resume; preserve at most one official resume and select it explicitly; persist PostgreSQL and PDF files in retained volumes; keep passwords and resume contents out of logs.

**Never:** Implement job discovery, LLM integrations, offer tracking, automatic profile extraction, or sharing in this delivery; claim they work.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected behavior |
|---|---|---|
| Account | Valid unused credentials | User registers and signs in |
| Account | Duplicate email or invalid credentials | Reject without exposing another user's data |
| Profile | Signed-in user updates country, comments, instructions | Changes persist for that user |
| Resumes | Valid PDF upload | Store privately and list for owner |
| Resumes | Non-PDF or oversized upload | Reject with a clear error |
| Official | User selects one of their own resumes | Exactly that resume is official |
| Isolation | User requests another user's resume | Deny access |
| Persistence | Containers recreated with volumes retained | Database records and PDF remain accessible |

</frozen-after-approval>

## Code Map

- `agents.md` — bilingual project instructions and privacy constraints.
- `_bmad-output/first-delivery-jobfinder.md` — agreed delivery scope.
- `_bmad-output/architecture-jobfinder.md` — modular boundaries and persistence.
- `backend/`, `frontend/`, `compose.yaml` — new; repository has no existing application code.

## Tasks & Acceptance

- [x] `backend/` — implement FastAPI account, profile, PDF and official-resume operations with separation of domain, application and adapters; add meaningful API tests.
- [x] `frontend/` — build Angular registration/login and profile/resume screens with English and Spanish UI text.
- [x] `compose.yaml`, Dockerfiles and configuration — support local startup with persistent database and private file volumes.
- [x] `README.md` — document setup, verification, limitations, and data persistence in English and Spanish.
- [x] Verify isolation, upload validation, official selection, available tests, and startup as environment permits; report unverified scenarios.

## Implementation Notes

Implemented the first delivery. Backend API tests and the Angular production build passed. The implementer also reported three passing Angular tests. Docker engine and Compose were unavailable, so container startup and persistence across recreation remain unverified.

Subsequent verification: Rancher Desktop with dockerd started the Compose services. An isolated test profile and a test PDF remained intact after recreating the containers with their volumes retained. The downloaded PDF matched the original bytes.

## Plan Change Log

## Review Triage Log

- Medium — PDF validation: signature-only validation accepted unreadable files; fixed with parser-based validation and a malformed-PDF test.
- Medium — HTTP 413: oversized requests rejected by nginx received a generic message; fixed with a localized size error.
- Medium — account switching: a selected file survived logout; fixed by clearing the selection and input on logout.
- Medium — selecting an official resume replaced unsaved profile fields with persisted values; fixed by updating only the official resume identifier.
- Medium — a successful upload retained the file input value, preventing the same file from being selected again; fixed by clearing the input.

## Verification

On 2026-12-10, six backend tests, twelve Angular tests, and the Angular production build passed. The previously recorded Rancher persistence check was not repeated in this session; Docker access was unavailable inside the restricted environment.

# Traducción al español

El objetivo es permitir que cada persona cree una cuenta, inicie sesión, mantenga un perfil privado, suba PDF y seleccione explícitamente una hoja de vida oficial. Se permite crear la cuenta sin CV; se conservará como máximo uno oficial a la vez. Los datos y archivos deben persistir mientras se conserven los volúmenes.

El trabajo incluye backend FastAPI, frontend Angular, PostgreSQL, Docker Compose, pruebas relevantes y documentación bilingüe. La búsqueda, la IA, las ofertas guardadas, el intercambio y la migración quedan fuera de esta entrega. Se verificará el aislamiento entre usuarios y la persistencia, y se informará cualquier limitación del entorno.

Verificación posterior: Rancher Desktop con dockerd inició los servicios de Compose. Un perfil y un PDF de prueba se conservaron tras recrear los contenedores manteniendo sus volúmenes. El PDF descargado coincidió byte por byte con el original.

El 10 de diciembre de 2026 pasaron seis pruebas del backend, doce de Angular y la compilación de producción. Se corrigieron la pérdida de cambios sin guardar al elegir el CV oficial y la selección repetida de un mismo archivo. No se repitió la prueba de Rancher en esta sesión porque el entorno restringido no tenía acceso a Docker.
