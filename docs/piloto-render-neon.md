# Piloto en línea en Render y Neon

Render sirve la app (React y FastAPI en una sola imagen) por HTTPS y Neon aloja PostgreSQL. Ambos en plan gratuito. Con el login propio del MVP ya no hace falta un segundo servicio de identidad: es **un solo servicio** más la base.

**Solo para datos ficticios.** La dirección es pública (cualquiera puede ver la pantalla de ingreso), los servidores están en Estados Unidos y el plan gratuito de Render **borra los archivos subidos en cada reinicio o despliegue**. Los registros en Neon sí se conservan. Los datos reales van en el servidor de la casa ([servidor-macbook.md](servidor-macbook.md)).

Limitaciones del plan gratuito: la app se duerme tras 15 minutos sin uso y tarda cerca de un minuto en despertar; Neon también suspende la base y la reactiva sola.

## Configuración del servicio en Render

| Parámetro | Valor |
|---|---|
| Repositorio y rama | `Kumpeo/seguimiento-salud-familiar`, rama `main` |
| Dockerfile | `./Dockerfile.pilot`, contexto en la raíz |
| Argumento de compilación | `VITE_SALUD_SYNTHETIC_OCR=1` (opcional, muestra "Extraer texto") |
| Health check | `/api/v1/health` |
| Despliegues | Manuales, después de ver la CI en verde |

Variables de entorno (**Environment**):

| Variable | Valor |
|---|---|
| `SALUD_PILOT_HOSTS` | `seguimiento-salud-familiar.onrender.com` |
| `SALUD_INTEGRATED_PILOT` | `1` |
| `SALUD_MIGRATE_ON_START` | `1` (aplica las migraciones al arrancar; Render gratuito no tiene consola) |
| `SALUD_RECORDS_DSN` | Cadena de conexión de Neon con `sslmode=require`, como secreto |
| `SALUD_DOCUMENT_STORAGE_DIR` | `/tmp` (se borra en cada reinicio) |
| `SALUD_SYNTHETIC_OCR` | `1` (opcional) |

Las variables de la versión anterior (`SALUD_OIDC_ISSUER`, `SALUD_OIDC_MFA_ACR`, `SALUD_OIDC_JWKS_URL`, `SALUD_PILOT_DATABASE_URL` y `VITE_SALUD_OIDC_ISSUER`) ya no se usan: se pueden borrar. El servicio de Keycloak en Render, si existe, se puede suspender o eliminar.

## Base en Neon

Usa una base **nueva y vacía** (por ejemplo `salud_piloto`), no la de la versión anterior, que tiene expedientes ligados a cuentas de Keycloak. En Neon: **Databases → New database**, y copia la cadena de conexión desde **Connection details**.

## Cuentas

Las cuentas se crean una vez desde tu computador, con Python 3.13 y el repositorio clonado:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r apps/api/requirements.txt
$env:SALUD_RECORDS_DSN = Read-Host "Cadena de conexión de Neon"
.\.venv\Scripts\python -m apps.api.migrate_records
.\.venv\Scripts\python -m apps.api.cuentas hogar --familia familia-piloto
```

El último comando pide usuario, nombre y contraseña de cada adulto, como en el servidor de la casa. Usa contraseñas distintas de las que tendrá el servidor real.

## Comprobación

1. `https://seguimiento-salud-familiar.onrender.com/api/v1/ready` responde `{"status":"ok"}`.
2. `https://seguimiento-salud-familiar.onrender.com/api/v1/hogar` responde 401 sin sesión.
3. Entra con cada cuenta, crea un expediente ficticio, registra una visita y una alergia y genera el PDF.
4. En **Deploys**, anota el SHA del despliegue marcado **Live** junto con el resultado.
