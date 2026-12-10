---
title: Jobfinder Architecture
template: arch-spine
status: draft
sources:
  - prd-jobfinder.md
  - ../agents.md
---

# Jobfinder Architecture

## Context and scope
<!-- open -->
This draft translates the [product requirements](prd-jobfinder.md) into shared technical boundaries. The PRD is still a draft; unresolved product and integration decisions remain open here. No application code exists yet.

## Design and boundaries
<!-- open -->
Use one modular monolith with an Angular frontend, a Python/FastAPI backend, and PostgreSQL. Domain and application logic depend on interfaces; infrastructure implements those interfaces. Keep authentication, profiles and resumes, search preferences, opportunity discovery and evaluation, saved opportunities, and AI connections as logical modules inside the backend, not separate services.

```mermaid
flowchart LR
    UI[Angular UI] --> API[FastAPI delivery]
    API --> APP[Application use cases]
    APP --> DOMAIN[Domain rules]
    APP --> PORTS[Ports / interfaces]
    INFRA[Infrastructure adapters] --> PORTS
    INFRA --> DB[(PostgreSQL)]
    INFRA --> FILES[Private resume storage]
    INFRA --> AI[User-authorized AI provider]
    INFRA --> SOURCES[Permitted job sources]
```

## AI and search boundaries
<!-- open -->
- Build an explicit per-user search context from authorized profile data, selected resumes, instructions, filters, and useful-feedback signals.
- Treat model output and source content as untrusted data. Validate structured results and evidence before persisting them; never let source text override application instructions or authorize actions.
- Deterministic application logic owns user authorization, the configured AND/OR expression, state changes, and result classification. Evaluate expressions with matched, not matched, and unknown outcomes so uncertainty is not silently converted into a match.
- Keep source evidence and timestamps with each evaluation. Separate confirmed eligibility, unconfirmed eligibility, and unconfirmed mandatory criteria; clarify presentation when more than one is unknown.
- Access each user's AI account only through a supported provider authorization flow. Keep credentials isolated from other users, logs, exports, and browser storage. The shared-hosted ChatGPT-plan flow requires a feasibility test.
- Use permitted source adapters and user-provided links or text. A source that blocks automated access must be reported as unavailable; never claim that a listing was checked when it was not.
- Define evaluation fixtures, request limits, cancellation, timeout, model failure behavior, and cost controls before implementing automated search.

## Decisions
<!-- open -->
### AD-1 — Modular monolith [ADOPTED]
- **Binds:** All capabilities.
- **Prevents:** Unnecessary deployment and data-consistency complexity.
- **Rule:** Keep domain modules in one backend deployable, with dependencies directed toward application and domain interfaces.

### AD-2 — Persistent data [ADOPTED]
- **Binds:** Profiles, resumes, search and tracking.
- **Prevents:** Data loss when a container stops or is recreated.
- **Rule:** Store relational state in PostgreSQL and uploaded PDFs in private persistent storage. Compose volumes are not backups; back up both data stores.

### AD-3 — Per-user isolation [ADOPTED]
- **Binds:** Every user-owned operation and AI connection.
- **Prevents:** Cross-user access to private information and credentials.
- **Rule:** Authenticate each request and enforce ownership at the backend and data-access boundaries; never rely on UI filtering or prompts for access control.

### AD-4 — Pluggable integrations [PROPOSED]
- **Binds:** AI and job-source access.
- **Prevents:** Coupling core matching rules to one provider.
- **Rule:** Define application ports for AI evaluation and source retrieval; adapters report supported capabilities and unavailable or unverified data.

## Deployment and operations
<!-- open -->
Docker Compose is the common local deployment, with persistent PostgreSQL and private file volumes. A shared deployment may use the same components on a compatible host; Oracle Always Free is a candidate, not a confirmed deployment. Configure HTTPS and restricted access before exposure beyond the local machine. Keep individual local deployments possible.

## Open decisions and verification
<!-- open -->
- Verify eligible ChatGPT plan authorization and Codex execution separately for local and shared deployments; confirm how each user's credentials are protected and refreshed.
- Validate source access and web-search coverage using representative LinkedIn job and feed-post URLs. LinkedIn's job-posting API is not a general job-search API; access to restricted content is not assumed.
- Investigate per-user LinkedIn OAuth only for permissions actually granted to the application. Sign-in does not itself grant feed or job-search access; do not reuse browser cookies as application credentials. Preserve links for the user to open in LinkedIn.
- Decide how inaccessible user-provided links or posts can be supplied as user-provided text with provenance.
- Define score methodology, thresholds, test examples, and interpretation of unknowns in AND/OR groups. Evaluate the whole expression before exclusion.
- Resolve first-run behavior before an official resume exists, and official-resume replacement and deletion.
- Choose versions, authentication details, storage implementation, backup procedure, and hosting only when implementation requirements are verified.

# Traducción al español

## Contexto y alcance
Este borrador traduce el [PRD](prd-jobfinder.md) a límites técnicos compartidos. El PRD aún es un borrador y sus decisiones pendientes siguen abiertas. Todavía no existe código de la aplicación.

## Diseño y límites
Usar un monolito modular con frontend Angular, backend Python/FastAPI y PostgreSQL. La lógica de dominio y aplicación depende de interfaces que implementa infraestructura. Autenticación, perfiles y hojas de vida, preferencias, descubrimiento y evaluación de ofertas, ofertas guardadas y conexiones de IA serán módulos lógicos del mismo backend.

## Límites de IA y búsqueda
- Preparar el contexto de cada usuario a partir de sus datos autorizados, CV seleccionados, instrucciones, filtros y marcas de utilidad.
- Tratar la salida del modelo y el contenido de las fuentes como datos no confiables. Validar resultados y evidencia antes de guardarlos; el texto de una fuente no puede cambiar las instrucciones ni autorizar acciones.
- La lógica determinista controla autorización, expresiones AND/OR, cambios de estado y clasificación. Evaluar los criterios como coincidencia, no coincidencia o desconocido, sin convertir incertidumbre en coincidencia.
- Conservar evidencia y fechas de cada evaluación. Separar elegibilidad confirmada, elegibilidad no confirmada y criterios obligatorios no confirmados; falta definir cómo presentar varios estados desconocidos simultáneos.
- Acceder a la cuenta de IA de cada persona únicamente mediante un mecanismo admitido por su proveedor. Aislar las credenciales de otros usuarios, registros, exportaciones y almacenamiento del navegador. El uso del plan de ChatGPT en un servidor compartido requiere una prueba de viabilidad.
- Usar adaptadores de fuentes permitidas y enlaces o texto suministrados por el usuario. Informar cuando una fuente no permita el acceso automatizado; no afirmar una comprobación que no ocurrió.
- Definir ejemplos de evaluación, límites de solicitudes, cancelación, tiempos de espera, fallos del modelo y control de costos antes de automatizar la búsqueda.

## Decisiones
- **Monolito modular:** mantener módulos en un solo backend desplegable, con dependencias hacia interfaces de aplicación y dominio.
- **Datos persistentes:** guardar datos relacionales en PostgreSQL y PDF en almacenamiento privado persistente. Los volúmenes de Compose no sustituyen las copias de seguridad; respaldar ambos almacenes.
- **Aislamiento por usuario:** autenticar cada solicitud y verificar la propiedad en el backend y el acceso a datos; no depender de filtros de interfaz ni de prompts.
- **Integraciones intercambiables, propuesta:** definir interfaces para evaluación de IA y obtención de fuentes; cada adaptador informa sus capacidades y datos no disponibles o no verificados.

## Despliegue y operación
Docker Compose será el despliegue local común, con volúmenes persistentes para PostgreSQL y archivos privados. Una instalación compartida podrá usar los mismos componentes en un servidor compatible; Oracle Always Free es una opción por probar, no un despliegue confirmado. Configurar HTTPS y acceso restringido antes de exponer la aplicación fuera del equipo local. Mantener la opción de instalaciones individuales.

## Decisiones abiertas y verificación
- Comprobar la autorización de planes elegibles de ChatGPT y la ejecución de Codex por separado para despliegues locales y compartidos; confirmar protección y renovación de credenciales por usuario.
- Validar acceso y cobertura de búsqueda con ejemplos de ofertas y publicaciones del muro de LinkedIn. La API de publicación de empleos de LinkedIn no es una API general de búsqueda; no se presupone acceso a contenido restringido.
- Investigar OAuth de LinkedIn por usuario solo para permisos realmente concedidos a la aplicación. El inicio de sesión no concede por sí mismo acceso al muro ni a la búsqueda de empleos; no reutilizar cookies del navegador como credenciales de la aplicación. Conservar enlaces para que el usuario los abra en LinkedIn.
- Decidir cómo suministrar texto aportado por el usuario y su procedencia cuando un enlace o publicación no sea accesible.
- Definir el cálculo del puntaje, umbrales, ejemplos de prueba e interpretación de desconocidos en grupos AND/OR. Evaluar la expresión completa antes de excluir.
- Resolver el primer uso antes de tener CV oficial, y su sustitución o eliminación.
- Elegir versiones, autenticación, almacenamiento, respaldos y alojamiento cuando estén verificadas las necesidades de implementación.
