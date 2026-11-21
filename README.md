# Seguimiento de Salud Familiar

Base de desarrollo local F0, historia US-001. La aplicación muestra el estado de conexión de la interfaz React con FastAPI. PostgreSQL está definido para desarrollo en Compose. El contrato disponible es `GET /api/v1/health`, con respuesta `{"status":"ok","environment":"local"}`.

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
`SALUD_OIDC_ISSUER` y `SALUD_OIDC_MFA_ACR` en el entorno. Configura en Keycloak una
audiencia `salud-familiar-api` para el cliente `salud-familiar-web` y un flujo
que emita el ACR configurado únicamente después del segundo factor. Usa los
sujetos OIDC de las cuentas ficticias al poblar expedientes y permisos.

Desde la raíz del repositorio, aplica las migraciones y arranca la fábrica del piloto.

```powershell
.\.venv\Scripts\python -m apps.api.migrate_records
.\.venv\Scripts\python -m uvicorn apps.api.main:create_pilot_app --factory --host 127.0.0.1 --port 8000
```

La prueba de arranque usa tokens firmados de prueba para verificar el requisito
de audiencia y ACR. La prueba de identidad usa el realm local de CI para
verificar la inscripción, el desafío TOTP, permisos y auditoría con PostgreSQL.
La configuración del flujo que emite el ACR específico debe verificarse en el
proveedor elegido antes de habilitar este arranque en un entorno remoto.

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
