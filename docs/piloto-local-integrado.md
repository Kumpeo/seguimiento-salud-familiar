# Piloto local integrado con datos ficticios

El navegador, FastAPI, PostgreSQL y Keycloak se prueban localmente sin contratar
infraestructura ni recuperar credenciales de servicios externos. El contenedor
F0 de Render continúa siendo una verificación de conectividad independiente.

## Requisitos

Docker Compose, Python 3.11 o superior y Node 24. Ejecutar desde la raíz del
repositorio, rama `piloto-northflank`. No usar esta configuración con datos reales.

## Levantar servicios en Windows (PowerShell)

Generar contraseñas locales nuevas para la instalación y mantenerlas fuera de
archivos, código y registros. El siguiente paso conserva las variables durante
la sesión de PowerShell. Ejecuta este bloque al crear una instalación nueva.
Si ya tienes contenedores y expedientes ficticios, sigue la sección de
reanudación para reutilizar la configuración existente.

```powershell
$env:SALUD_LOCAL_DB_PASSWORD = python -c "import secrets; print(secrets.token_hex(24))"
$pilotAdminSecret = Read-Host "Contraseña local para la administración de prueba" -AsSecureString
$env:SALUD_KEYCLOAK_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new('', $pilotAdminSecret).Password
Remove-Variable pilotAdminSecret
# Si Windows rechaza el puerto 5433, usa 15433.
$env:SALUD_LOCAL_DB_PORT = '5433'
docker compose -f infra/local/compose.yaml up -d --wait
if ($LASTEXITCODE -ne 0) { throw "Docker Compose no pudo iniciar el piloto." }
python -m venv .venv
.\.venv\Scripts\python -m pip install -r apps/api/requirements-dev.txt
$env:SALUD_RECORDS_DSN = "postgresql://salud_pilot_local:$([Uri]::EscapeDataString($env:SALUD_LOCAL_DB_PASSWORD))@127.0.0.1:$($env:SALUD_LOCAL_DB_PORT)/salud_pilot_local"
$env:SALUD_OIDC_ISSUER = "http://127.0.0.1:8080/realms/salud-familiar-piloto"
$env:SALUD_OIDC_MFA_ACR = "2"
```

Antes de preparar las cuentas, verifica que el realm responda con el comando
de descubrimiento de Keycloak de la sección de reanudación. El primer arranque puede tardar más de 25 segundos mientras Keycloak prepara
su base e importa el realm. Si la conexión se rechaza, espera y vuelve a
comprobar antes de preparar las cuentas ficticias.

El realm importado en http://127.0.0.1:8080 tiene dos cuentas de prueba
`adulto-a` y `adulto-b`. Desde la consola de administración local, asignar
a cada una una contraseña temporal ficticia en **Users → Credentials**.
Abrir **Users → Details** de cada cuenta y copiar el campo **ID** que asignó
Keycloak. En esta instalación es un UUID y también aparece en la URL del
usuario, entre `/users/` y `/settings`. Los nombres `adulto-a` y `adulto-b`
se usan para iniciar sesión. Para la carga inicial, pegar los UUID de Keycloak
y usar exclusivamente cuentas y contraseñas de prueba.

```powershell
$env:SALUD_LOCAL_SUBJECT_A = Read-Host "UUID de Keycloak de adulto-a"
$env:SALUD_LOCAL_SUBJECT_B = Read-Host "UUID de Keycloak de adulto-b"
.\.venv\Scripts\python -m infra.local.seed
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python -m uvicorn apps.api.main:create_pilot_app --factory --host 127.0.0.1 --port 8000 --no-access-log
}
```

La carga inicial rechaza una base distinta de la local, cuentas duplicadas y
una base que ya contiene expedientes. No se ejecuta automáticamente al iniciar
la aplicación. El entorno de desarrollo queda restringido a loopback.

En otra terminal PowerShell:

```powershell
npm --prefix apps/web install
npm --prefix apps/web run dev -- --port 5173 --strictPort
```

Abrir http://127.0.0.1:5173 y completar el cambio de contraseña y la inscripción
TOTP para cada cuenta. Ingresar nuevamente con el segundo factor. Consultar
`adulto-ficticio-a` y `menor-ficticio-a` con adulto A, o los identificadores
terminados en `-b` con adulto B. Se espera una consulta autorizada en la propia
familia y una respuesta de expediente no disponible para la familia ajena.

## Reanudar un piloto existente en Windows

Si la página abre pero muestra **API no disponible**, comprueba primero que
FastAPI esté atendiendo en 8000. Vite sirve la página en 5173 y redirige las
solicitudes de la API a 8000.

Para una instalación ya inicializada con los contenedores `local-postgres-1`
y `local-keycloak-1`, ejecutar desde la raíz del repositorio en una terminal
PowerShell. Este arranque reutiliza el puerto publicado y la contraseña de la
base local del contenedor existente. Mantiene el valor en memoria y conserva
los expedientes y las cuentas ficticias.

```powershell
docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw "Abre Docker Desktop y espera a que arranque el motor Linux." }
docker start local-postgres-1 local-keycloak-1
if ($LASTEXITCODE -ne 0) { throw "No se pudieron iniciar los contenedores del piloto." }

$pilotDbBinding = docker port local-postgres-1 5432/tcp
if ($LASTEXITCODE -ne 0 -or "$pilotDbBinding" -notmatch '^127\.0\.0\.1:(\d+)$') {
    throw "No se encontró un puerto de PostgreSQL publicado en 127.0.0.1."
}
$pilotDbPort = $Matches[1]
$pilotPasswordEntry = docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' local-postgres-1 |
    Where-Object { $_.StartsWith('POSTGRES_PASSWORD=') }
if ($LASTEXITCODE -ne 0 -or -not $pilotPasswordEntry -or $pilotPasswordEntry -eq 'POSTGRES_PASSWORD=') {
    throw "No se encontró la contraseña local de PostgreSQL."
}

try {
    $pilotDbPassword = [Uri]::EscapeDataString($pilotPasswordEntry.Substring('POSTGRES_PASSWORD='.Length))
    $env:SALUD_RECORDS_DSN = "postgresql://salud_pilot_local:${pilotDbPassword}@127.0.0.1:${pilotDbPort}/salud_pilot_local"
    $env:SALUD_OIDC_ISSUER = 'http://127.0.0.1:8080/realms/salud-familiar-piloto'
    $env:SALUD_OIDC_MFA_ACR = '2'
    .\.venv\Scripts\python.exe -m uvicorn apps.api.main:create_pilot_app --factory --host 127.0.0.1 --port 8000 --no-access-log
} finally {
    Remove-Variable pilotPasswordEntry, pilotDbPassword -ErrorAction SilentlyContinue
    Remove-Item Env:SALUD_RECORDS_DSN -ErrorAction SilentlyContinue
}
```

Dejar abierta la terminal de Uvicorn. Desde otra terminal, comprobar
`Invoke-RestMethod http://127.0.0.1:8000/api/v1/health` y esperar
`status = ok`. El estado de FastAPI solo confirma que la API responde. Si el
inicio de sesión todavía falla después de reanudar el piloto, comprueba el
realm de Keycloak en PowerShell:

```powershell
$pilotIssuer = 'http://127.0.0.1:8080/realms/salud-familiar-piloto'
$pilotDiscovery = Invoke-RestMethod -Uri "$pilotIssuer/.well-known/openid-configuration" -TimeoutSec 5 -ErrorAction Stop
if ($pilotDiscovery.issuer -cne $pilotIssuer) { throw 'El emisor de Keycloak no coincide con el piloto local.' }
```

Si el endpoint aún no responde después de aproximadamente un minuto, usa
`docker ps -a --filter 'name=local-keycloak-1'` para comprobar si el contenedor
continúa arrancando o terminó. Si devuelve un `issuer` distinto, revisa el
puerto y la URL configurada antes de intentar iniciar sesión.

Cuando responda el realm, pulsa **Comprobar conexión** en la web, inicia sesión
y consulta un expediente ficticio para verificar el acceso a PostgreSQL.
El comando de carga inicial se reserva para una instalación nueva.

## Verificar acceso y descarga del PDF

1. Iniciar sesión como `adulto-a`. En **Consultar encuentros del piloto**,
   consultar `adulto-ficticio-a` y después `menor-ficticio-a`. Cada consulta
   debe mostrar el encuentro cargado en PostgreSQL.
2. Con la misma sesión, consultar `adulto-ficticio-b`. Debe aparecer
   **Expediente no disponible para esta sesión** y desaparecer el expediente
   que se había mostrado antes.
3. Volver a consultar `adulto-ficticio-a`. En **Expediente autorizado**,
   abrir **Informes**, elegir **Resumen** y pulsar **Generar y descargar PDF**.
   Abrir el archivo y comprobar que identifica el expediente ficticio
   consultado y contiene su encuentro de prueba.
4. Repetir con `adulto-b` en una ventana privada del navegador, para iniciar
   con una sesión de Keycloak separada. Debe abrir sus propios expedientes
   y recibir el mismo rechazo al consultar la familia A.

## Detener el piloto

La CI realiza los ensayos independientes de identidad y restauración. El ensayo
integral local requiere confirmar la navegación y las operaciones disponibles
en el momento de la revisión. El siguiente comando detiene los servicios y conserva sus contenedores y
volúmenes sintéticos. También funciona desde la terminal de reanudación, donde
las claves de Compose pueden no estar definidas.

```powershell
docker stop local-postgres-1 local-keycloak-1
```

No eliminar volúmenes ni sustituirlos por los de un entorno operativo. El
despliegue productivo depende de completar y aprobar la Puerta B.
