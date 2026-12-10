# Jobfinder: first delivery

Create a private account, save profile context, upload PDF resumes, and explicitly select an official resume. Accounts may have no official resume. Search, AI, job sources, sharing, resume deletion and automatic extraction are not implemented.

## Run locally

Install Docker with Compose and start the engine. From the repository root run `docker compose up --build`, then open http://localhost:8080. Register, then sign in. Upload PDFs up to 10 MB and use **Make official** to select one. The default database password is for local development only. For a different local password, set `POSTGRES_PASSWORD` before first startup; use URL-safe characters. A changed password does not update an existing PostgreSQL volume automatically.

The application binds to localhost and uses an HTTP-only, same-site session cookie. This configuration is intended for local use. Before exposing it to a network, configure HTTPS, secure cookies (`COOKIE_SECURE=true` on the backend), restricted access, strong database credentials, and production security controls.

## Verify and persist

Run backend tests from `backend` with `python -m pip install -r requirements.txt` and `python -m pytest`. Run frontend checks from `frontend` with `npm install`, `npm run build`, and `npm test` (Chrome or Chromium is required). To verify isolation, create two accounts and check that each sees only its own profile and resumes. Select two resumes in succession and confirm only the last selected one is official. Test invalid and oversized uploads. To verify persistence, run `docker compose down`, then `docker compose up --build` and sign in again; the profile and PDF should remain. `docker compose down -v` deletes both named volumes and their contents.

PostgreSQL data and private PDFs live in separate named volumes, `postgres_data` and `resume_data`. Volumes are not backups: back up and restore both together. No PDF text is extracted. PDF structure is checked with a parser; this is not a malware scan. Uploaded files remain private and are served through authenticated ownership checks.

# Traducción al español

Esta entrega permite crear una cuenta privada, guardar el contexto del perfil, subir hojas de vida en PDF y seleccionar explícitamente una oficial. Una cuenta puede no tener hoja de vida oficial. La búsqueda, IA, fuentes de empleo, intercambio, eliminación y extracción automática no están implementados.

## Inicio local

Instala Docker con Compose e inicia el motor. Desde la raíz ejecuta `docker compose up --build` y abre http://localhost:8080. Regístrate e inicia sesión. Sube archivos PDF de hasta 10 MB y usa **Elegir como oficial**. La contraseña predeterminada de la base de datos es solo para desarrollo local. Para cambiarla, define `POSTGRES_PASSWORD` antes del primer inicio con caracteres seguros para URL. Cambiarla no actualiza automáticamente un volumen existente de PostgreSQL.

La aplicación escucha únicamente en localhost y usa una cookie de sesión HTTP-only y same-site. Esta configuración es para uso local. Antes de exponerla a una red configura HTTPS, cookies seguras (`COOKIE_SECURE=true` en el backend), acceso restringido, credenciales robustas y controles de seguridad de producción.

## Verificación y persistencia

En `backend`, ejecuta `python -m pip install -r requirements.txt` y `python -m pytest`. En `frontend`, ejecuta `npm install`, `npm run build` y `npm test` (requiere Chrome o Chromium). Para verificar el aislamiento, crea dos cuentas y comprueba que cada una solo vea su propio perfil y sus PDF. Selecciona dos hojas de vida sucesivamente y confirma que solo la última sea oficial. Prueba archivos inválidos y demasiado grandes. Para verificar persistencia, ejecuta `docker compose down`, luego `docker compose up --build` e inicia sesión de nuevo; el perfil y el PDF deben permanecer. `docker compose down -v` elimina ambos volúmenes y su contenido.

Los datos de PostgreSQL y los PDF privados están en volúmenes separados, `postgres_data` y `resume_data`. Los volúmenes no son copias de seguridad: respalda y restaura ambos juntos. No se extrae texto del PDF. La estructura del PDF se comprueba con un analizador; esto no es un análisis de malware. Los archivos se sirven mediante comprobaciones autenticadas de propiedad.
