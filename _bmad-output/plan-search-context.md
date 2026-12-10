---
title: Prepare a search context
type: feature
created: '2026-12-09'
status: built
baseline_revision: 5fdca87c1d1bbd4e92d0eb2473317f6efc0933dd
route: full
route_source: auto
risk: medium
context:
  - agents.md
  - _bmad-output/prd-jobfinder.md
  - _bmad-output/architecture-jobfinder.md
---

<frozen-after-approval reason="User requested continuation of agreed search-context functionality">

## Intent

Allow an authenticated person to preview and copy search context assembled from their profile and current resumes. Success means the official resume, supporting resumes, country, comments, and instructions are clearly distinguished in a local preview without sending them to an AI provider.

## Boundaries & Constraints

**Always:** Enforce ownership server-side; require an explicitly selected official resume before preparing search context; keep extracted text distinct from user comments and instructions; do not log resume text or send it externally; identify extraction failures and empty or scanned PDFs without inventing data.

**Never:** Claim to search the web, connect an LLM, perform OCR, infer qualifications, or calculate a match in this change. Do not alter the original PDF or automatically select a resume.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected behavior |
|---|---|---|
| Auth | Unauthenticated request | Reject access |
| No official | Profile has no official resume | Explain that an official resume is required |
| Context | Official and supporting current PDFs plus profile notes | Return labeled source text and separate user fields for that owner |
| Empty | A valid PDF contains no extractable text | Explicitly mark it as empty or requiring OCR; do not invent text |
| Failure | A stored PDF cannot be read or parsed | Mark the affected resume unavailable without leaking details or losing other context |
| Isolation | Another user has private resumes and notes | Never include their data |

</frozen-after-approval>

## Code Map

- `backend/app/main.py` — FastAPI routes, ownership, `current_user` and storage.
- `backend/app/application.py`, `backend/app/ports.py` — application logic and file-store interface.
- `backend/app/models.py` — user, official resume id, current resume state.
- `backend/tests/test_api.py` — existing authenticated integration tests and PDF helpers.
- `frontend/src/app.ts`, `frontend/src/app.html`, `frontend/src/styles.css` — bilingual profile interface.
- `frontend/src/app.spec.ts` — existing frontend tests.
- `README.md` — bilingual documentation; no web search or AI connection exists yet.

## Tasks & Acceptance

- [ ] Add bounded PDF text extraction through existing pypdf and a typed authenticated context-preview operation. Distinguish official/supporting files and separate notes; do not write extracted text to disk or logs.
- [ ] Show the preview in the Angular profile with English and Spanish text, clear empty/error states, and an explicit copy action. Do not auto-send or copy private data.
- [ ] Add meaningful API tests for ownership, missing official, supporting PDFs, empty and unreadable files; test frontend states and copying as practical.
- [ ] Update README in English and Spanish explaining what the preview does and does not do.

## Implementation Notes

Implemented the authenticated context preview and explicit copy action. Four backend tests, seven Angular tests, and the Angular production build passed. Extraction uses a time-limited subprocess and bounded stream decoding; these are not a hard memory limit for the entire parser, and some valid PDFs with unsupported filters may be reported unavailable.

## Plan Change Log

## Review Triage Log

- Fixed stale preview responses after account, profile, and resume changes; added frontend regression tests.
- Added time and decoded-stream bounds for PDF extraction and an oversized compressed-stream regression test; a hard process-wide memory cap remains an operational limitation.

## Verification

Run backend API tests and frontend build and focused frontend tests. Report environment limitations. Do not alter the existing first-delivery plan changes.

# Traducción al español

Permitir que una persona autenticada revise y copie el contexto de búsqueda construido con su perfil y sus hojas de vida vigentes. El CV oficial, los adicionales, el país, los comentarios y las instrucciones deben distinguirse. La vista previa es local: no envía datos a un proveedor de IA.

Se exige un CV oficial seleccionado por el usuario. Los PDF sin texto extraíble y los errores deben indicarse sin inventar información; no se hace OCR, búsqueda web ni cálculo de compatibilidad. Las pruebas deben cubrir autenticación, aislamiento, falta de CV oficial, PDF adicionales, archivos vacíos y fallos de lectura.

La vista previa y la copia explícita están implementadas. Pasaron cuatro pruebas de backend, siete de Angular y la compilación de producción. La extracción usa un proceso con límite de tiempo y limita la descompresión, pero no impone un límite estricto de memoria a todo el proceso; algunos filtros de PDF no admitidos pueden dejar la vista previa no disponible.
