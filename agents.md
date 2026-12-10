<!-- bmad:context -->
<!-- Verified 2026-12-09 against 728d7c0. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->
<!-- Verificado el 2026-12-09 frente a 728d7c0. Gestionado por bmad-project-context; las ediciones dentro de este bloque se reemplazan al actualizarlo. Conserva fuera de los marcadores lo que quieras preservar. -->

## jobfinder

An application for discovering and ranking job opportunities according to each user's professional profile. Each user will have a profile with PDF resumes, one marked as official and other current resumes providing additional context. Searches must also consider comments and explicit instructions added by the user to the profile.

Aplicación para descubrir y ordenar ofertas laborales según el perfil profesional de cada usuario. Cada usuario tendrá un perfil con hojas de vida en PDF, una marcada como oficial y otras vigentes como contexto adicional. Las búsquedas también deben considerar comentarios e instrucciones explícitas que el usuario agregue al perfil.

## Policy

- Treat resumes, extracted data, comments, and search instructions as sensitive personal data; do not expose them across users or log them in plain text.
- Associate every resume, profile, comment, instruction, search result, and search decision with an authenticated user.
- Maintain exactly one active official resume per profile; other current resumes are contextual material and never replace the official resume without an explicit user action.
- Keep information extracted from PDFs, user-edited data, and system inferences visibly distinct.
- Do not invent requirements, experience, location, salary, or preferences when evaluating an opportunity; flag uncertainty and explain the reasons for the match.
- Retain each opportunity's URL and retrieval date to trace its source and currency.

### Traducción al español

- Trata el CV, sus datos extraídos, comentarios e instrucciones de búsqueda como datos personales sensibles; no los expongas entre usuarios ni los registres en texto plano.
- Asocia todo CV, perfil, comentario, instrucción, resultado y decisión de búsqueda a un usuario autenticado.
- Conserva exactamente un CV oficial activo por perfil; los demás CV vigentes son material de contexto y nunca sustituyen al oficial sin una acción explícita del usuario.
- Mantén una distinción visible entre información extraída del PDF, datos editados por el usuario e inferencias del sistema.
- No inventes requisitos, experiencia, ubicación, salario ni preferencias al evaluar una oferta; señala incertidumbres y explica las razones de compatibilidad.
- Conserva la URL y la fecha de consulta de cada oferta para poder rastrear su fuente y vigencia.

## Where things are

- Agent instructions are in `agents.md`.
- For all work on the project's BMad context, read and follow `.agents/skills/bmad-project-context/SKILL.md` and `.agents/skills/bmad-project-context/references/template.md` before acting.
- Document product decisions, the data model, job sources, and ranking criteria before implementing external integrations.

### Traducción al español

- El contexto de trabajo de los agentes vive en `agents.md`.
- Para todo trabajo sobre el contexto BMad del proyecto, lee y sigue `.agents/skills/bmad-project-context/SKILL.md` y `.agents/skills/bmad-project-context/references/template.md` antes de actuar.
- Documenta decisiones de producto, modelo de datos, fuentes de ofertas y criterios de ranking antes de implementar integraciones externas.

## Conventions that differ from defaults

- Model the official resume as an explicit profile relationship, not as the most recently uploaded file.
- Version and retain metadata for each resume: owner, status, upload date, effective date, origin, and whether it is official.
- Use comments and instructions as separate, editable search signals; do not mix them with or overwrite the original resume content.
- Provide matching results with a score, an explanation of matches and gaps, and the opportunity's source information.
- Design job-source integrations as interchangeable adapters; do not couple matching logic to a specific portal.

### Traducción al español

- Modela el CV oficial como una relación explícita del perfil, no como «el último archivo subido».
- Versiona y conserva metadatos de cada CV: propietario, estado, fecha de carga, fecha de vigencia, origen y si es oficial.
- Usa los comentarios e instrucciones como señales separadas y editables para la búsqueda; no los mezcles ni sobrescribas el contenido original del CV.
- Entrega el resultado de matching con puntaje, explicación de coincidencias, brechas y los datos de origen de la oferta.
- Diseña las integraciones de fuentes de empleo como adaptadores intercambiables; no acoples la lógica de matching a un portal específico.

<!-- /bmad:context -->

## Language policy / Política de idioma

- English is the official language of all project files and generated artifacts. Provide a Spanish translation alongside the English content.
- Write development code, identifiers, and code comments in English. Keep Spanish translations in documentation or localization resources rather than translating identifiers.

- El inglés es el idioma oficial de todos los archivos del proyecto y artefactos generados. Incluye una traducción al español junto al contenido en inglés.
- Escribe el código de desarrollo, los identificadores y los comentarios de código en inglés. Mantén las traducciones al español en la documentación o en recursos de localización, sin traducir los identificadores.
