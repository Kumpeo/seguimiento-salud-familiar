# Seguimiento de Salud Familiar

Aplicación para registrar y consultar el historial de salud de una familia: encuentros médicos, documentos, exámenes, medicación, mediciones e informes PDF. Cada expediente tiene permisos propios y todo acceso queda auditado.

**Estado:** listo para instalar en un computador de la casa (o en Oracle Cloud); por ahora solo con datos ficticios. Las fases F0 a F6 y el OCR de V2 están construidos y probados. El uso de datos reales requiere aprobar la [Puerta A](docs/puerta-a.md) y la Puerta B (ver el glosario).

## Guías

- [Puesta en marcha en un computador de la casa](docs/produccion-casa.md). Docker, Tailscale para HTTPS sin abrir puertos, Keycloak, alta del hogar y respaldos cifrados a OneDrive.
- [Puesta en marcha en Oracle Cloud](docs/produccion-oracle.md), alternativa si hay capacidad gratuita. VM gratuita, HTTPS, Keycloak, alta del hogar, respaldos cifrados y restauración.
- [Piloto local integrado](docs/piloto-local-integrado.md). Arranque con PostgreSQL y Keycloak, cuentas ficticias y prueba de acceso por familia.
- [Piloto sintético en Render y Neon](docs/piloto-render-neon.md). Demostración remota y pasos de aceptación.
- [Documentos y OCR](docs/documentos-piloto.md). Almacenamiento privado, validación con ClamAV y OCR con revisión humana.
- [Hogar, permisos, anulación y exportación](docs/hogar-y-permisos.md). Alta inicial, administración desde la web y reglas de cada permiso.
- [Acceso médico nominal](docs/acceso-medico-sintetico.md). Invitaciones, lectura limitada y revocación (F5).
- [Respaldo y restauración](docs/respaldo-sintetico.md). Respaldo cifrado y ensayo de restauración (F6).
- [Revisión de arquitectura y permisos](docs/puerta-a.md). Matriz de permisos, amenazas y decisiones (ADR).
- [Puerta B](docs/puerta-b.md). Controles y evidencia para empezar a usar datos reales.
- Keycloak local: `infra/identity/README.md`.

## Inicio rápido en Windows

Este arranque solo levanta la API básica y la web, sin identidad ni expedientes. Para probar el sistema completo, sigue el [piloto local integrado](docs/piloto-local-integrado.md).

Se necesita Python 3.13 (la versión que usa la CI) y Node 24. La primera instalación requiere acceso a PyPI y npm.

En una terminal, desde la raíz:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r apps/api/requirements-dev.txt
.\.venv\Scripts\python -m uvicorn main:app --app-dir apps/api --host 127.0.0.1 --port 8000
```

En otra terminal:

```powershell
Set-Location apps/web
npm ci
npm run dev
```

Abre http://127.0.0.1:5173 y pulsa **Comprobar conexión**. Si Vite encuentra el puerto ocupado, muestra en la terminal el puerto que asignó. FastAPI expone OpenAPI en http://127.0.0.1:8000/docs.

El `compose.yaml` de la raíz levanta la misma API básica en un contenedor y un PostgreSQL vacío, que la API no usa. Requiere definir `SALUD_DEV_DB_PASSWORD` con un valor exclusivo de desarrollo.

## Pruebas

```powershell
.\.venv\Scripts\python -m ruff check apps/api
.\.venv\Scripts\python -m pytest -q apps/api
npm --prefix apps/web ci
npm --prefix apps/web run build
```

### Integración continua

GitHub Actions tiene dos niveles para no superar la cuota gratuita de un repositorio privado:

- **Rápido.** Lint, pruebas unitarias y build web en cada PR y en cada push a `main`. También se revisan los enlaces de la documentación y el OCR cuando cambian esos archivos.
- **Completo.** Ensayos con PostgreSQL, Keycloak, navegador, ClamAV, contenedor y restauración. Se ejecuta al poner la etiqueta `ci-completa` en un PR, a mano desde la pestaña Actions y cada lunes sobre `main`.

Pon la etiqueta `ci-completa` antes de fusionar cambios en identidad, permisos, base de datos, documentos, respaldo o despliegue.

## Fases

- **F0.** Preparación local, contrato de salud, pruebas, CI inicial y revisión de permisos, amenazas e infraestructura.
- **F1.** Identidad y MFA, expedientes separados, representación y auditoría.
- **F2 a F4.** Encuentros, archivos privados, cronología, exámenes, prescripción y uso declarado, mediciones e informes PDF.
- **F5 y F6.** Acceso médico condicionado, respaldo, restauración y verificación de seguridad.
- **V2.** OCR e IA con revisión humana, y grabación y transcripción consentidas.

## Glosario

| Término | Significado |
|---|---|
| F0 a F6, V2 | Fases de desarrollo. V2 agrupa las funciones posteriores al piloto. |
| Puerta A | Aprobación de la arquitectura, los permisos y los controles mínimos. |
| Puerta B | Aprobación para usar datos reales, con evidencia de restauración y de pruebas de seguridad. |
| ADR | Registro de una decisión de arquitectura, numerado en `docs/puerta-a.md`. |
| RF, RNF | Requisito funcional y requisito no funcional de la especificación. |
| US | Historia de usuario. |
| SG | Requisito de seguridad. |
| CP | Caso de prueba de seguridad (CP-01 a CP-18). |
| Expediente | Registro de salud de una persona, separado de su cuenta de acceso. |
| Datos sintéticos o ficticios | Datos inventados para pruebas. Ningún entorno actual admite datos reales. |
