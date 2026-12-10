---
title: Configure search preferences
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
  - _bmad-output/plan-search-context.md
---

<frozen-after-approval reason="Previously agreed search preferences and continued development">

## Intent

Let each authenticated person save search preferences and professional-tag expressions that can be included in their local search-context preview. This configures a future search; it does not search jobs or infer skills.

## Boundaries & Constraints

**Always:** Keep data isolated by user; preserve all existing uncommitted search-context work and existing database data; do not require optional preferences; support per-tag AND/OR and visually grouped expressions; make the minimum fit threshold adjustable; expose only the user's own preferences in their preview.

**Never:** Automatically search, send data to an AI provider, fabricate tags from a CV, or claim matching has been performed.

## I/O & Edge-Case Matrix

| Scenario | State | Expected behavior |
|---|---|---|
| Defaults | New or existing user | Empty optional filters and unset threshold; no migration destroys data |
| Save | Modality, city, schedule, contract, language, threshold | Valid choices persist separately per user |
| Expression | .NET AND (Angular OR backend) | Visual editor saves and reloads the grouping and operators exactly |
| Validation | Invalid operators, malformed groups, extreme nesting or threshold outside 0–100 | Reject clearly without overwriting prior settings |
| Isolation | Second account reads preferences and context | Other user's preferences and tags remain inaccessible |
| Context | User prepares preview after saving | Include saved filters and expression, separate from CV text and user instructions |

</frozen-after-approval>

## Code Map

- `backend/app/models.py`, `backend/app/main.py`, `backend/app/application.py` — user and resume data, authenticated routes and search context.
- `backend/tests/test_api.py` — API integration tests and isolation fixtures.
- `frontend/src/app.ts`, `frontend/src/app.html`, `frontend/src/styles.css`, `frontend/src/app.spec.ts` — bilingual profile and context preview.
- `README.md` — bilingual usage and limitations.

## Tasks & Acceptance

- [x] Add a separate per-user preferences table or other non-destructive persistence compatible with the existing database. Validate and bound recursive tag groups and per-node operators. An empty preference is not a restriction.
- [x] Expose authenticated load/save routes and add saved preferences to the context-preview response. Do not break existing users or profile/resume APIs.
- [x] Provide bilingual controls for optional remote/hybrid/on-site, city, full-time/hourly, permanent/services contract, Spanish/English, optional 0–100 fit threshold, and visual grouped tag expressions with AND/OR between items. Let users enter their own tags; no automatic extraction claims.
- [x] Add meaningful tests for persistence, validation, grouping, context inclusion, and user isolation; keep existing tests passing.
- [x] Update the README in English and Spanish with what is configurable and what is not yet functional.

## Implementation Notes

Preferences are saved per account and included in the local context preview. Tags are entered manually; search and AI integration are not implemented.

## Plan Change Log

## Review Triage Log

Fixed stale account responses, preference request ordering, and the advertised nested-group depth; added regression coverage.

## Verification

Six backend tests and ten Angular tests passed, as did the Angular production build. Existing-data upgrade coverage used the test database; a PostgreSQL upgrade was not independently exercised for this change.

# Traducción al español

Permitir guardar por usuario filtros opcionales y una expresión visual de etiquetas profesionales con AND/OR y grupos; añadirlos a la vista previa local. El porcentaje de encaje será opcional y configurable. Los filtros incluirán modalidad, ciudad, jornada, contrato e idioma. Las etiquetas las introduce el usuario; esta entrega no busca ofertas, no envía datos a IA ni extrae etiquetas automáticamente.

La configuración debe persistir y mantenerse aislada, sin perder datos existentes. Se comprobarán valores vacíos, grupos, validación, persistencia y separación entre usuarios.

Se implementaron las preferencias y la vista previa local. Se corrigieron respuestas obsoletas y el límite de grupos tras la revisión. Pasaron seis pruebas de backend, diez de Angular y la compilación de producción. La actualización de una base PostgreSQL existente no se probó de forma independiente en esta entrega.
