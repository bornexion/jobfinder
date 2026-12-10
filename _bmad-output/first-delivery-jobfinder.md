---
title: Jobfinder First Delivery
status: draft
sources:
  - prd-jobfinder.md
  - architecture-jobfinder.md
---

# Jobfinder First Delivery

## Goal

Deliver the first end-to-end foundation: a person creates an account, signs in, manages a private profile, uploads PDF resumes, and chooses an official resume. This is the first step toward the wider first version, not the complete job-search product.

## Scope

- Provide a local Docker Compose setup for Angular, FastAPI, PostgreSQL, and persistent resume storage.
- Register and authenticate users; restrict each profile and its resumes to its owner.
- Allow the user to set their country of residence and save profile comments and search instructions.
- Upload and list multiple PDFs. Mark one resume official and allow the user to change it explicitly.
- Preserve database records and uploaded files across container stops and recreation when their volumes are retained.
- Provide English-first documentation with a Spanish translation.

## Agreed behavior

- A new account can exist without a resume. Once a user designates an official resume, the profile has at most one official resume at a time. Searching requires an official resume; search itself is outside this delivery.
- The user chooses the official resume explicitly instead of automatically promoting the latest upload.
- Resume deletion and replacement behavior remains open until the interaction is designed.

## Verification

- Create two users and demonstrate that neither can access the other's profile or PDFs.
- Upload multiple PDFs, select an official one, then change the selection and verify that there is no second official resume.
- Reject invalid uploads and verify that credentials and resume content do not appear in application logs.
- Restart and recreate containers while retaining the database and file volumes, then verify that the profile and files remain available.
- Verify the Angular and backend tests and the documented Compose startup on an available container runtime.

## Later work

Search, AI-provider authorization, job sources, matching, saved offers, sharing, and profile migration remain in the product roadmap. Validate ChatGPT-plan and LinkedIn access separately before promising those integrations.

# Traducción al español

## Objetivo

Entregar la primera base de extremo a extremo: una persona crea una cuenta, inicia sesión, administra un perfil privado, sube hojas de vida en PDF y elige una oficial. Este es el primer paso hacia la primera versión completa, no el buscador terminado.

## Alcance

- Proporcionar Docker Compose local para Angular, FastAPI, PostgreSQL y almacenamiento persistente de hojas de vida.
- Registrar y autenticar usuarios; restringir cada perfil y sus hojas de vida a su propietario.
- Permitir establecer el país de residencia y guardar comentarios e instrucciones de búsqueda.
- Subir y listar varios PDF. Marcar una hoja de vida como oficial y permitir cambiarla explícitamente.
- Conservar los registros y archivos al detener o recrear contenedores, siempre que se mantengan los volúmenes.
- Proporcionar documentación en inglés con traducción al español.

## Comportamiento propuesto pendiente de confirmación

- Una cuenta nueva puede existir sin hoja de vida. Una vez se elija una oficial, el perfil tendrá como máximo una a la vez. Para buscar se necesitará una hoja de vida oficial; la búsqueda queda fuera de esta entrega.
- El usuario elige explícitamente la hoja de vida oficial en vez de promover automáticamente la última subida.
- El comportamiento al eliminar o reemplazar una hoja de vida queda pendiente del diseño de la interacción.

## Verificación

- Crear dos usuarios y demostrar que ninguno puede acceder al perfil ni a los PDF del otro.
- Subir varios PDF, seleccionar uno oficial y cambiarlo; verificar que no exista otro oficial simultáneo.
- Rechazar cargas inválidas y verificar que las credenciales y el contenido de las hojas de vida no aparezcan en los registros de la aplicación.
- Reiniciar y recrear los contenedores conservando los volúmenes de base de datos y archivos; verificar que el perfil y los archivos sigan disponibles.
- Verificar las pruebas de Angular y del backend, y el arranque documentado de Compose en un motor de contenedores disponible.

## Trabajo posterior

La búsqueda, la autorización de proveedores de IA, las fuentes de empleo, el cálculo de encaje, las ofertas guardadas, el intercambio y la migración de perfiles permanecen en la hoja de ruta. Validar por separado el acceso al plan de ChatGPT y a LinkedIn antes de comprometer esas integraciones.
