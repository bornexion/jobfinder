---
title: Jobfinder Product Requirements
template: prd
status: draft
sources:
  - ../agents.md
---

# Jobfinder Product Requirements

## Problem and users
<!-- open -->
Jobfinder is a personal application for the project owner and friends. It helps each person find relevant jobs using a private professional profile, PDF resumes, and search instructions. It is not a product for sale.

## Scope and non-goals
<!-- open -->
### First version

- Account creation and a private profile.
- PDF resume uploads, official-resume selection, search instructions, and professional criteria.
- Connection to a compatible AI provider.
- Web discovery and analysis of provided links, with fit explanations and links to original sources.
- Saving opportunities and tracking their status.

### Later deliveries

- Sharing opportunities with other users and across installations.
- Manual profile export and import between installations.

### Product scope and constraints

- Each person can create an account and maintain a profile.
- A profile can contain multiple current PDF resumes; one is official and the others provide context.
- Users can provide comments, search instructions, and links, or request a web search.
- Search includes user-provided links and automatic discovery. LinkedIn jobs and posts are desired sources; feasible access remains to be verified.
- Investigate optional per-user LinkedIn authorization through supported permissions; a browser session or sign-in alone does not establish access to feed posts or job search. Preserve the original LinkedIn URL for the user to open and apply at the source.
- Identify opportunities with partial potential fit, including candidates who can adapt; do not require a perfect match. Each user can configure a minimum fit threshold, potentially with a slider.
- Let users review professional tags derived from their resumes and mark selected tags as mandatory search criteria, such as .NET, Angular, full-stack, or backend. Mandatory criteria are separate from the overall fit threshold.
- When a search has more than one mandatory professional tag, let the user choose AND or OR between individual tags.
- Let users visually group professional tags and combine groups with AND or OR without typing expressions or parentheses.
- For mandatory technology criteria, exclude an opportunity when it specifically requires a different technology and does not accept alternatives. If the source explicitly accepts similar technologies, it may remain eligible for matching; explain the evidence and uncertainty.
- If a source neither confirms nor contradicts mandatory professional criteria, show the opportunity separately as criteria to be confirmed so the user can request more information from the source.
- Show evidence about an opportunity's existence and current availability when the source permits verification, and link directly to the original listing or LinkedIn post.
- Jobfinder is a job finder, not an application portal. Users apply through the original source.
- Location eligibility for the user's country of residence is required. Work modality, location, schedule, contract, language, and other preferences are optional filters.
- The application is for personal use, not sale.
- Confirmed technical direction: Angular frontend; Python and FastAPI backend; modular monolith; clean architecture and SOLID; PostgreSQL database.
- Provide Docker Compose so friends can download and run the project locally using a compatible container runtime, including Rancher where supported. Persist PostgreSQL data across restarts and container recreation using a volume.
- Support a shared installation with separate user accounts and an independent installation with its own database for each person who wants one.
- In a shared installation, each user connects and uses their own AI provider account and model; users do not share an AI account or authorization by default.
- Support sharing an opportunity with users of the same installation and sharing it by link across independent installations; the cross-installation mechanism remains to be designed.
- Allow a user to manually export and import a complete profile between independent installations as a migration. The destination creates its own internal identifiers and preserves relationships among imported records. Automatic ongoing synchronization is deferred.
- Do not include provider credentials or login sessions in profile exports; users reconnect providers at the destination.
- Users can save opportunities and mark their status, such as interested, applied, or discarded.
- Let each user manually mark an opportunity as useful feedback for future searches, independently of its application status.
- Make the AI assistant central to job discovery and interpretation. Assemble profile context, criteria, and search instructions into an effective search prompt.
- Prioritize connecting an eligible existing ChatGPT plan through supported browser authorization for local personal use, without requiring a separately paid API. Investigate supported Codex integration. Consent, plan eligibility, and usage limits apply.
- Let each user configure an LLM provider and model, including OpenAI and Gemini, using supported provider authentication. Availability of account sign-in and plan use for each provider remains to be verified; API credentials are an optional alternative, not a mandatory path.
- Explain matching with source evidence, distinguishing extracted facts, inferences, and unknowns; let users correct interpretations.
- Saved opportunities and their status are private to each user by default. Users can explicitly share individual opportunities with other users of the application and add an optional personal note.
- Recipients can find shared opportunities in a “Shared with me” section.

## Journeys
<!-- open -->
- A person creates an account, builds a profile, uploads resumes, selects an official resume, and adds search instructions.
- A person starts a search using links or web discovery and reviews relevant opportunities and their match explanations.
- A person adjusts a personal minimum fit threshold for the search.
- A person selects an available LLM provider and model and configures its supported credentials.
- An eligible user authorizes the app in a browser to use the user's existing ChatGPT plan; the app prepares search context and invokes a supported assistant integration.
- A person reviews profile tags and marks the professional criteria that searches must match.
- A person selects AND or OR between individual mandatory professional tags.
- A person creates visual groups of tags to express combinations such as `.NET AND (Angular OR backend)`.
- A person opens the original job portal or LinkedIn post to verify the opportunity and apply there.
- A person saves an opportunity and marks its status for later follow-up.
- A person marks an opportunity as useful to indicate that the search worked for them.
- A person explicitly shares an individual opportunity with another user and can include a personal note. The recipient finds it in “Shared with me”.
- A person with an independent installation can share an opportunity by link with a person using another installation.
- A person exports and imports their profile into another installation, preserving the profile's related information.

## Invariants
<!-- open -->
- **INV-1 — Profile isolation:** The application shall restrict each user's profile and resumes to that user.
- **INV-2 — Official resume:** The application shall preserve one official active resume per profile.
- **INV-3 — Geographic eligibility:** The application shall include an opportunity in confirmed matches only when it permits work from the user's country of residence.
- **INV-6 — Unknown eligibility:** IF an opportunity's geographic eligibility is unknown, THEN the application shall display it separately as eligibility to be confirmed.
- **INV-7 — Persistent data:** The application shall retain PostgreSQL data when containers stop, restart, or are recreated, provided the persistent volume is retained.
- **INV-8 — Private tracking:** The application shall restrict each user's saved opportunities and tracking statuses to that user by default.
- **INV-9 — Explicit sharing:** The application shall share an individual opportunity with another user only after an explicit user action.
- **INV-10 — Sharing privacy:** The application shall not share the sender's profile or tracking status when sharing an opportunity.
- **INV-11 — Partial fit:** The application shall not require a complete profile match to identify an opportunity as potentially relevant.
- **INV-12 — Application destination:** The application shall direct users to the original source to apply.
- **INV-13 — Verification honesty:** IF source availability or eligibility cannot be verified, THEN the application shall identify that status as unconfirmed.
- **INV-14 — Personal threshold:** The application shall allow each user to configure a minimum fit threshold.
- **INV-15 — User-controlled criteria:** The application shall allow each user to select mandatory professional tags for searches.
- **INV-16 — Criteria combination:** The application shall let users choose AND or OR between individual mandatory professional tags.
- **INV-17 — Visual groups:** The application shall let users group professional tags without manually typing expressions.
- **INV-18 — Explicit technology alternatives:** IF an opportunity specifically requires a different technology without accepting alternatives, THEN the application shall exclude it when the user's mandatory technology criterion is unmet.
- **INV-19 — Unconfirmed criteria:** IF a source neither confirms nor contradicts mandatory professional criteria, THEN the application shall show the opportunity separately as criteria to be confirmed.
- **INV-20 — Provider selection:** The application shall let each user select an available LLM provider and model.
- **INV-21 — Credential isolation:** The application shall restrict each user's provider credentials to that user.
- **INV-22 — Destination identifiers:** The destination database shall assign its own internal identifiers to imported profile records.
- **INV-23 — Migration relationships:** The destination application shall preserve relationships among profile records during import.
- **INV-24 — Export credentials:** The application shall exclude provider credentials and login sessions from profile exports.
- **INV-25 — Individual AI accounts:** The application shall use the requesting user's authorized AI account for that user's AI requests.
- **INV-4 — Evidence:** The application shall distinguish extracted information, user-provided data, and system inferences.
- **INV-5 — Source traceability:** The application shall retain each opportunity's source URL and retrieval date.

## OKRs
<!-- open -->
The owner considers a search useful when it finds a relevant real opportunity, including a LinkedIn feed post, explains the match, and links to the source. Users can manually mark useful opportunities. Quantitative measures and thresholds remain to be agreed.

## Shared nouns and seams
<!-- open -->
User, profile, resume, search instruction, search, and opportunity are shared concepts. External job sources and AI capabilities are integration seams; providers and access are undecided.

## Capabilities Matrix
<!-- open -->
To be agreed after the capability and epic boundaries settle.

## Epic map
<!-- open -->
Provisional capabilities: account and private profile; resume management; search preferences and instructions; discovery and analysis of opportunities; saved opportunities and status tracking; sharing individual opportunities. Their delivery boundaries and first release remain open.

## Deferred decisions and risks
<!-- open -->
- Verify feasible access to LinkedIn job listings and posts before committing to an integration.
- Select job sources and verify provider APIs, model availability, authentication, data handling, and costs before implementing external integrations.
- Validate the official ChatGPT plan authorization flow and Codex integration for this local application; confirm eligibility, usage limits, and web-search capabilities. Verify equivalent account-based access independently for other providers.
- Design link-based sharing across independent installations, including delivery of an optional note and any import into “Shared with me”; account for installations that are not publicly reachable.
- Define the migration package contents, authorization, and conflict handling. Revisit automatic synchronization if users need ongoing changes replicated between installations.
- Agree on measurable success criteria for the first release.
- Decide how fit is measured, explained, and handled when there is insufficient information for a reliable score.
- Define source-specific checks for availability and how often they run; a source may prevent automated verification.
- Decide how deeply visual groups of professional criteria may be nested.

# Traducción al español

## Problema y usuarios
Jobfinder es una aplicación personal para el dueño del proyecto y sus amigos. Ayuda a cada persona a encontrar empleo relevante mediante un perfil profesional privado, hojas de vida en PDF e instrucciones de búsqueda. No es un producto para la venta.

## Alcance y exclusiones
### Primera versión

- Crear una cuenta y un perfil privado.
- Subir hojas de vida en PDF, seleccionar la oficial y configurar instrucciones y criterios profesionales.
- Conectar un proveedor de IA compatible.
- Buscar en la web y analizar enlaces proporcionados, con explicaciones de encaje y enlaces a las fuentes originales.
- Guardar ofertas y hacer seguimiento de su estado.

### Entregas posteriores

- Compartir ofertas con otros usuarios y entre instalaciones.
- Exportar e importar manualmente perfiles entre instalaciones.

### Alcance y restricciones del producto

- Cada persona puede crear una cuenta y mantener un perfil.
- Un perfil puede tener varias hojas de vida vigentes en PDF; una es oficial y las demás aportan contexto.
- Los usuarios pueden proporcionar comentarios, instrucciones y enlaces, o solicitar una búsqueda web.
- La búsqueda incluye enlaces proporcionados por el usuario y descubrimiento automático. Se desean empleos y publicaciones de LinkedIn como fuentes; falta verificar el acceso viable.
- Investigar la autorización opcional de LinkedIn por usuario mediante permisos admitidos; una sesión del navegador o un inicio de sesión por sí solos no establecen acceso al muro ni a la búsqueda de empleos. Conservar el enlace original para que el usuario abra la publicación y postule en la fuente.
- Identificar ofertas con potencial de encaje parcial, incluidas aquellas para las que una persona pueda adaptarse; no exigir una coincidencia perfecta. Cada usuario puede configurar un umbral mínimo de encaje, posiblemente con una barra deslizante.
- Permitir que los usuarios revisen las etiquetas profesionales derivadas de sus hojas de vida y marquen algunas como criterios obligatorios de búsqueda, por ejemplo .NET, Angular, full-stack o backend. Los criterios obligatorios son independientes del umbral general de encaje.
- Cuando una búsqueda tenga más de una etiqueta profesional obligatoria, permitir que el usuario elija AND u OR entre etiquetas individuales.
- Permitir que los usuarios agrupen visualmente las etiquetas profesionales y combinen grupos con AND u OR sin escribir expresiones ni paréntesis.
- Para criterios tecnológicos obligatorios, excluir una oferta cuando exija específicamente una tecnología diferente y no acepte alternativas. Si la fuente admite explícitamente tecnologías similares, podrá seguir siendo elegible para el análisis; explicar la evidencia y la incertidumbre.
- Si la fuente no confirma ni contradice los criterios profesionales obligatorios, mostrar la oferta por separado como criterios por confirmar para que el usuario pueda solicitar más información en la fuente.
- Mostrar evidencia de la existencia y vigencia de una oferta cuando la fuente permita verificarla, y enlazar directamente a la oferta original o a la publicación de LinkedIn.
- Jobfinder es un buscador de empleo, no un portal de postulación. Los usuarios postulan en la fuente original.
- Es obligatorio que la oferta permita trabajar desde el país de residencia del usuario. Modalidad, ubicación, jornada, contrato, idioma y otras preferencias son filtros opcionales.
- La aplicación es de uso personal y no está destinada a la venta.
- Dirección técnica confirmada: frontend Angular; backend Python y FastAPI; monolito modular; arquitectura limpia y SOLID; base de datos PostgreSQL.
- Proporcionar Docker Compose para que los amigos puedan descargar y ejecutar el proyecto localmente con un motor de contenedores compatible, incluido Rancher cuando corresponda. Conservar los datos de PostgreSQL entre reinicios y recreaciones de contenedores mediante un volumen.
- Admitir una instalación compartida con cuentas de usuario separadas y una instalación independiente con su propia base de datos para cada persona que lo desee.
- En una instalación compartida, cada usuario conecta y utiliza su propia cuenta y modelo de proveedor de IA; los usuarios no comparten por defecto una cuenta ni una autorización de IA.
- Permitir compartir una oferta con usuarios de la misma instalación y compartirla mediante enlace entre instalaciones independientes; falta diseñar el mecanismo entre instalaciones.
- Permitir que un usuario exporte e importe manualmente un perfil completo entre instalaciones independientes como una migración. El destino crea sus propios identificadores internos y conserva las relaciones entre los registros importados. La sincronización automática continua queda aplazada.
- No incluir credenciales de proveedores ni sesiones de inicio en las exportaciones del perfil; los usuarios vuelven a conectar los proveedores en el destino.
- Los usuarios pueden guardar ofertas y marcar su estado, por ejemplo: me interesa, postulé o descartada.
- Permitir que cada usuario marque manualmente una oferta como útil para orientar búsquedas futuras, independientemente de su estado de postulación.
- Hacer que el asistente de IA sea central para descubrir e interpretar ofertas. Preparar un prompt de búsqueda con el contexto del perfil, los criterios y las instrucciones.
- Priorizar la conexión de un plan de ChatGPT existente y elegible mediante autorización admitida en el navegador para uso personal local, sin exigir una API de pago adicional. Investigar la integración admitida de Codex. Aplican el consentimiento, la elegibilidad del plan y sus límites de uso.
- Permitir que cada usuario configure un proveedor y modelo de IA, incluidos OpenAI y Gemini, mediante la autenticación admitida. Falta verificar la disponibilidad de acceso con cuenta y uso de planes para cada proveedor; las credenciales de API son una alternativa opcional, no un requisito obligatorio.
- Explicar el encaje con evidencia de la fuente, distinguiendo hechos extraídos, inferencias e información desconocida; permitir que los usuarios corrijan interpretaciones.
- Las ofertas guardadas y sus estados son privados para cada usuario por defecto. Los usuarios pueden compartir explícitamente ofertas individuales con otros usuarios de la aplicación y añadir una nota personal opcional.
- Los destinatarios pueden encontrar las ofertas compartidas en una sección «Compartidas conmigo».

## Recorridos
- Una persona crea una cuenta, construye su perfil, sube hojas de vida, selecciona una oficial y añade instrucciones de búsqueda.
- Una persona inicia una búsqueda mediante enlaces o descubrimiento web y revisa ofertas relevantes y las explicaciones de compatibilidad.
- Una persona ajusta un umbral mínimo de encaje personal para la búsqueda.
- Una persona selecciona un proveedor y modelo de IA disponible y configura sus credenciales admitidas.
- Un usuario elegible autoriza en el navegador el uso de su plan de ChatGPT existente; la app prepara el contexto de búsqueda y utiliza una integración de asistente admitida.
- Una persona revisa las etiquetas de su perfil y marca los criterios profesionales que las búsquedas deben cumplir.
- Una persona selecciona AND u OR entre etiquetas profesionales obligatorias individuales.
- Una persona crea grupos visuales de etiquetas para expresar combinaciones como `.NET AND (Angular OR backend)`.
- Una persona abre el portal de empleo original o la publicación de LinkedIn para verificar la oferta y postular allí.
- Una persona guarda una oferta y marca su estado para darle seguimiento.
- Una persona marca una oferta como útil para indicar que la búsqueda le funcionó.
- Una persona comparte explícitamente una oferta individual con otro usuario y puede incluir una nota personal. El destinatario la encuentra en «Compartidas conmigo».
- Una persona con una instalación independiente puede compartir una oferta mediante enlace con alguien que usa otra instalación.
- Una persona exporta e importa su perfil en otra instalación, conservando la información relacionada del perfil.

## Reglas comunes
- La aplicación restringirá el perfil y las hojas de vida de cada usuario a ese usuario.
- La aplicación conservará una hoja de vida oficial activa por perfil.
- La aplicación incluirá una oferta entre las coincidencias confirmadas solo cuando permita trabajar desde el país de residencia del usuario.
- Si se desconoce la elegibilidad geográfica de una oferta, la aplicación la mostrará por separado como elegibilidad por confirmar.
- La aplicación conservará los datos de PostgreSQL cuando los contenedores se detengan, reinicien o recreen, siempre que se conserve el volumen persistente.
- La aplicación restringirá por defecto las ofertas guardadas y los estados de seguimiento de cada usuario a ese usuario.
- La aplicación compartirá una oferta individual con otro usuario solo después de una acción explícita del usuario.
- La aplicación no compartirá el perfil ni el estado de seguimiento de quien envía la oferta al compartirla.
- La aplicación no exigirá una coincidencia completa del perfil para identificar una oferta como potencialmente relevante.
- La aplicación dirigirá a los usuarios a la fuente original para postular.
- Si no se puede verificar la vigencia o la elegibilidad desde la fuente, la aplicación indicará que ese estado está sin confirmar.
- La aplicación permitirá que cada usuario configure un umbral mínimo de encaje.
- La aplicación permitirá que cada usuario seleccione etiquetas profesionales obligatorias para sus búsquedas.
- La aplicación permitirá elegir AND u OR entre etiquetas profesionales obligatorias individuales.
- La aplicación permitirá agrupar etiquetas profesionales sin escribir expresiones manualmente.
- Si una oferta exige específicamente una tecnología diferente sin aceptar alternativas, la aplicación la excluirá cuando no cumpla el criterio tecnológico obligatorio del usuario.
- Si la fuente no confirma ni contradice los criterios profesionales obligatorios, la aplicación mostrará la oferta por separado como criterios por confirmar.
- La aplicación permitirá que cada usuario seleccione un proveedor y modelo de IA disponible.
- La aplicación restringirá las credenciales de proveedor de cada usuario a ese usuario.
- La base de datos de destino asignará sus propios identificadores internos a los registros del perfil importado.
- La aplicación de destino conservará las relaciones entre los registros del perfil durante la importación.
- La aplicación excluirá las credenciales de proveedores y las sesiones de inicio de las exportaciones del perfil.
- La aplicación utilizará la cuenta de IA autorizada del usuario solicitante para sus solicitudes de IA.
- La aplicación distinguirá información extraída, datos proporcionados por el usuario e inferencias del sistema.
- La aplicación conservará la URL de origen y la fecha de consulta de cada oferta.

## Medidas, conceptos y entregas
El dueño considera útil una búsqueda cuando encuentra una oferta real relevante, incluida una publicación del muro de LinkedIn, explica el encaje y enlaza a la fuente. Los usuarios pueden marcar manualmente las ofertas útiles. Las medidas cuantitativas y sus umbrales están pendientes de acuerdo. Los conceptos compartidos incluyen usuario, perfil, hoja de vida, instrucción, búsqueda y oferta. Las fuentes de empleo y la IA son puntos de integración. Las capacidades y entregas son provisionales: cuenta y perfil privado; gestión de hojas de vida; preferencias e instrucciones; descubrimiento y análisis de ofertas; ofertas guardadas y seguimiento de estado; y compartir ofertas individuales.

## Decisiones pendientes y riesgos
- Verificar el acceso viable a empleos y publicaciones de LinkedIn antes de comprometer una integración.
- Elegir fuentes de empleo y verificar las API, disponibilidad de modelos, autenticación, tratamiento de datos y costos de los proveedores antes de implementar integraciones externas.
- Validar el flujo oficial de autorización del plan de ChatGPT y la integración de Codex para esta aplicación local; confirmar elegibilidad, límites de uso y capacidades de búsqueda web. Verificar por separado el acceso equivalente mediante cuenta para otros proveedores.
- Diseñar el intercambio mediante enlace entre instalaciones independientes, incluida la entrega de una nota opcional y su posible importación a «Compartidas conmigo»; considerar instalaciones que no sean accesibles públicamente.
- Definir el contenido del paquete de migración, la autorización y el manejo de conflictos. Retomar la sincronización automática si los usuarios necesitan replicar cambios continuos entre instalaciones.
- Acordar criterios de éxito medibles para la primera versión.
- Decidir cómo se mide y explica el encaje, y cómo tratar las ofertas sin información suficiente para una puntuación confiable.
- Definir las comprobaciones de vigencia por fuente y su frecuencia; una fuente podría impedir la verificación automática.
- Decidir qué profundidad de anidamiento permitir en los grupos visuales de criterios profesionales.
