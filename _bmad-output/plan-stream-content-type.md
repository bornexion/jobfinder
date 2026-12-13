---
title: Validate complete SSE responses when Content-Type is omitted
type: bugfix
ticket: ''
created: '2026-12-13'
status: built
baseline_revision: a9811713bc2c842db9989a6aac9df37a47dff86c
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

<frozen-after-approval reason="Repair the confirmed failure reported during user testing">

## Intent

Both fixed inference and job search reject otherwise valid responses because the provider's HTTP 200 response omits Content-Type. A single minimal real request returned 13 correctly framed SSE events, output deltas, and response.completed, but the adapter rejects it before parsing. Permit an omitted Content-Type while retaining strict parsing, successful completion, byte/output/time limits, HTTP error handling and rejection of explicit incompatible media types. Parse an explicit SSE media type case-insensitively, ignoring parameters.

Success: missing-header valid SSE completes through the same deployed adapter used by the app; partial, failed, invalid or non-SSE responses never become successes. Validate the shared search path with a bounded public-topic web-tool smoke request, without private profile/CV content or changing the selected model. Preserve credentials, selection and all volumes. Do not auto-retry or switch billing.

</frozen-after-approval>

## Implementation Notes

Oneshot: under 60 changed code/test lines. Modify only the media-type gate in `OpenAIPlanProvider._stream` (`backend/app/chatgpt.py`), add missing/mixed-case/wrong-media and incomplete-stream regressions in `backend/tests/test_chatgpt.py`, and document the behavior in English/Spanish in `README.md`. Existing SSE validation remains the authority; absence of a header is not proof of success. Root `agents.md` loaded before implementation.

Live verification exposed a second transport assumption in the same success path: the provider emits completed web-search items through `response.output_item.done` but its terminal snapshot has an empty output array. Preserve at most 128 completed items for provenance alongside final-snapshot items; never return success before `response.completed`. Add sparse-terminal success/failed/missing regressions in `backend/tests/test_job_search.py`. This is necessary for the planned web-tool smoke success, not an API or scope expansion. Total code/test change remains under 100 lines.

La comprobación real mostró otra suposición del mismo flujo: las fuentes llegan en `response.output_item.done`, pero el resumen final tiene salida vacía. Se conservan como máximo 128 elementos completados junto con el resumen final; jamás se declara éxito sin `response.completed`. Se añadieron pruebas de resumen reducido con éxito, fallo y ausencia de confirmación. No cambia la API ni el alcance.

Verified: 92 connection/search tests passed (one existing Starlette/AnyIO deprecation warning). Initial regressions reproduced missing/mixed-case-header rejection. The deployed fixed inference completed; a public-topic web smoke request completed with 15 validated source URLs and successful result parsing. Health/authentication/callback smoke checks passed. No private CV/profile was sent, credentials printed, model selection changed, or automatic retry made. All existing volumes were retained.

Verificado: pasaron 92 pruebas de conexión/búsqueda (una advertencia existente). Se reprodujo primero el rechazo del encabezado ausente o con mayúsculas. La inferencia mínima desplegada completó; la comprobación web pública completó con 15 fuentes validadas y análisis de resultado correcto. Pasaron las comprobaciones de salud, autenticación y callback. No se envió CV/perfil privado ni se mostraron credenciales, cambió el modelo o ejecutaron reintentos automáticos. Se conservaron los volúmenes.

## Plan Change Log

## Review Triage Log

- Low / patch — A present malformed media type consisting only of parameters became empty after splitting and was mistaken for an omitted header. Verified in the gate; fixed by distinguishing absence (`None`) from a supplied value, with empty/parameter-only header regressions. No API or credential changes.

- Bajo / corrección — Un tipo explícito formado solo por parámetros se confundía con un encabezado ausente. Se distinguió ausencia de valor enviado y se añadieron regresiones para encabezados vacíos o solo con parámetros. No cambia la API ni credenciales.

Final verification after the review patch: 94 affected tests passed; Compose rebuild and read-only smoke passed; whitespace check clean. The review finding is fixed, nothing deferred. Real fixed inference and public web/source parsing succeeded during this run, without sending private context. No temporary servers/watchers remain; the user's persistent deployment remains running.

Verificación final tras la revisión: pasaron 94 pruebas afectadas, reconstrucción Compose, pruebas de humo y comprobación de espacios. Se corrigió el hallazgo y no se aplazó nada. La inferencia real y la búsqueda pública con fuentes completaron durante esta ejecución sin contexto privado. No quedan servidores temporales; el despliegue del usuario sigue activo.

## Verification

- In `backend`: `.venv/Scripts/python.exe -m pytest -q tests/test_chatgpt.py tests/test_job_search.py` — shared transport and search regressions pass.
- `git diff --check` — whitespace check passes.
- `docker compose -p jobfinder-test up --build -d` — rebuild existing application with volumes retained.
- Minimal fixed-test request through the deployed adapter, using the single saved grant/model, without private context — terminal success; print only outcome, not credentials or output.
- One bounded web-tool smoke request about a public topic using the same adapter/model, with no real CV/profile and no automatic retries — report verified tool/source outcome or concrete capability error honestly.
- Existing read-only Compose smoke script — health, authentication and callback isolation pass.

## Traducción al español

La prueba real respondió HTTP 200 con eventos SSE válidos y confirmación final, pero sin Content-Type. La app descartaba la respuesta antes de analizarla. Se permitirá la ausencia del encabezado, manteniendo análisis estricto, confirmación final, límites y rechazo de tipos explícitamente incompatibles. Se verificarán pruebas automáticas y el adaptador desplegado con solicitudes mínimas sin CV ni datos privados. Se conservarán autorización, selección de modelo y volúmenes.
