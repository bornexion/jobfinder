---
title: Accept the real ChatGPT model catalog within a separate bounded limit
type: bugfix
ticket: ''
created: '2026-12-13'
status: built
baseline_revision: 343edcfc7bcf0dd0a4772311b1dfddebf2921a25
route: oneshot
route_source: auto
risk: low
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - agents.md
---

<frozen-after-approval reason="Repair the confirmed defect reported during user testing">

## Intent

The model picker and job search fail before inference because catalog retrieval shares the small fixed-inference response limit. A read-only real-account diagnostic returned HTTP 200, valid required scopes, nine visible valid models, and a 934,907-byte catalog; the existing 262,144-byte cap rejects it. No model is selected. Increase only the catalog allowance to a finite 2 MiB, retaining its deadline, schema validation, credential handling, and existing inference/search limits.

Success: the real catalog loads through the deployed adapter without exposing credentials or running inference. Synthetic catalogs near the observed size pass; catalogs over 2 MiB remain rejected. No account reset, billing change, schema migration, or volume deletion.

</frozen-after-approval>

## Implementation Notes

Oneshot: approximately 35 changed code/test lines across the adapter and its existing regression suite, plus bilingual documentation. `OpenAIPlanProvider.catalog` in `backend/app/chatgpt.py` currently uses `MAX_STREAM_BYTES`; introduce a dedicated catalog constant. Reuse the MockTransport pattern in `backend/tests/test_chatgpt.py`. Update limit descriptions in `README.md`, preserving existing test and job-search bounds.

Added `MAX_CATALOG_BYTES = 2 MiB` only to catalog consumption. Before the fix, regressions at 300,000 and 934,907 padding bytes failed, proving the old cap rejected valid metadata; the oversized case already failed safely. After the fix, all 81 connection/search tests passed, including the three size cases and existing deadline, invalid-schema, inference-limit and credential-isolation tests. Compose rebuilt with retained volumes.

Se separó el límite de catálogo de 2 MiB sin cambiar los de inferencia. Antes del cambio fallaron los casos válidos de 300.000 y 934.907 bytes de metadatos; el caso excesivo ya se rechazaba correctamente. Después pasaron las 81 pruebas de conexión/búsqueda, incluidos tamaño, plazos, esquema, límites de inferencia y aislamiento. Se reconstruyó Compose conservando volúmenes.

## Plan Change Log

## Review Triage Log

Quick independent inspection returned no findings. Nothing deferred. The patch changes only the catalog bound and preserves existing deadline, schema, credential, inference and search behavior.

La revisión independiente rápida no encontró hallazgos. No se aplazó nada. Se conservan plazos, validación, credenciales y límites de inferencia/búsqueda.

## Verification

Completed: 81 affected backend tests passed; whitespace check passed; Compose rebuilt with existing volumes retained; the deployed adapter loaded nine real visible models using the single saved grant; read-only smoke checks passed. No credentials or CV context printed, no model selection modified, no inference/search request sent. One existing Starlette/AnyIO deprecation warning remains.

Completado: pasaron 81 pruebas afectadas, comprobación de espacios, reconstrucción con volúmenes conservados y pruebas de humo. El adaptador desplegado cargó nueve modelos reales con la conexión guardada, sin mostrar credenciales ni CV, cambiar el modelo ni ejecutar inferencia/búsqueda. Permanece una advertencia existente de obsolescencia de Starlette/AnyIO.

- In `backend`: `.venv/Scripts/python.exe -m pytest -q tests/test_chatgpt.py tests/test_job_search.py` — catalog, transport, connection and job-search regression tests pass.
- `git diff --check` — no whitespace defects.
- `docker compose -p jobfinder-test up --build -d` — deploy with all existing volumes retained.
- Read-only deployed adapter catalog check for the single saved connection — count visible models without printing credentials, private context or account identity; no selection changes and no inference request.
- Pipe `backend/tests/compose_job_search_smoke.py` to the backend container — health and route isolation pass.

## Traducción al español

El catálogo real respondió HTTP 200 con 934.907 bytes y nueve modelos visibles válidos, pero la app lo rechazaba por superar 256 KiB. Se separará el límite de catálogo (2 MiB) de los límites existentes de inferencia y búsqueda. Se conservarán validación, plazos, credenciales y volúmenes. Se probarán catálogos grandes y excesivos, y se verificará el adaptador desplegado sin ejecutar IA ni mostrar datos privados.
