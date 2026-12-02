# Seguimiento de Salud Familiar

Aplicación para registrar y consultar el historial de salud familiar. La rama `piloto-northflank` reúne el piloto integrado para pruebas con datos ficticios.

- [Piloto integrado local](docs/piloto-local-integrado.md). Arranque con PostgreSQL y Keycloak, cuentas ficticias y prueba de acceso por familia.
- [Piloto remoto en Render y Neon](docs/piloto-northflank.md). Activación del modo integrado y pasos de aceptación remota.
- [Evidencia de la carga sintética](https://github.com/Kumpeo/seguimiento-salud-familiar/actions/runs/46910010160). Cuatro expedientes y cuatro encuentros en PostgreSQL temporal, con rechazo de una carga repetida.

## Ejecutar en Windows

Se necesita Python 3.11 o superior y Node 24. La primera instalación requiere acceso a PyPI y npm.

En una terminal, desde la raíz:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r apps/api/requirements-dev.txt
.\.venv\Scripts\python -m uvicorn main:app --app-dir apps/api --host 127.0.0.1 --port 8000
```

En otra terminal:

```powershell
Set-Location apps/web
npm install
npm run dev
```

Abre http://127.0.0.1:5173 y pulsa **Comprobar conexión**. Si Vite encuentra el puerto ocupado, muestra en la terminal el puerto que asignó. FastAPI expone OpenAPI en http://127.0.0.1:8000/docs.

Para iniciar la API con PostgreSQL local como alternativa, arranca Docker, define `SALUD_DEV_DB_PASSWORD` en el entorno con un valor exclusivo de desarrollo y ejecuta `docker compose up --build`. Solo se publica la API en loopback. El endpoint de salud comprueba la API y el servicio PostgreSQL queda preparado para las migraciones del siguiente hito.

## Arranque local del piloto de expedientes

El arranque de F1 usa una base exclusivamente sintética. Define `SALUD_RECORDS_DSN`,
`SALUD_OIDC_ISSUER` y `SALUD_OIDC_MFA_ACR` en el entorno. El realm local incluido configura la audiencia `salud-familiar-api` y el nivel
de autenticación `2` para el flujo con TOTP. Usa los sujetos OIDC de las cuentas
ficticias al poblar expedientes y permisos.

Desde la raíz del repositorio, aplica las migraciones y arranca la fábrica del piloto.

```powershell
.\.venv\Scripts\python -m apps.api.migrate_records
.\.venv\Scripts\python -m uvicorn apps.api.main:create_pilot_app --factory --host 127.0.0.1 --port 8000
```

Para solicitar acceso a los expedientes, el cliente web debe iniciar OIDC
con `acr_values=2`. La primera inscripción usa el nivel `1`; después de
inscribirse, inicia una sesión nueva con el nivel `2`.

## Pruebas

```powershell
.\.venv\Scripts\python -m ruff check apps/api
.\.venv\Scripts\python -m pytest -q apps/api
npm --prefix apps/web run build
```

El flujo de GitHub Actions ejecuta estas comprobaciones al incorporarse el código a un repositorio. Generar y conservar el lockfile de npm con la primera instalación exitosa.

## Alcance del hito

- F0. Preparación local, contrato de salud, pruebas, CI inicial y revisión de permisos, amenazas e infraestructura.
- F1. Identidad y MFA, expedientes separados, representación y auditoría tras la aprobación de la Puerta A.
- F2–F4. Encuentros, archivos privados, cronología, exámenes independientes, prescripción y uso declarado, mediciones e informes PDF.
- F5–F6. Acceso médico condicionado, respaldo, restauración y verificación de seguridad antes de operar con datos reales.
- V2. OCR e IA con revisión humana, grabación y transcripción consentidas.

[Revisión de arquitectura y permisos](docs/puerta-a.md)
