# Piloto F0 en Render y Neon

Render sirve React y FastAPI bajo la misma URL por HTTPS. Neon aloja PostgreSQL en Oregon para las pruebas sintéticas. El proyecto de Northflank separado quedó descartado por el límite de proyectos gratuitos del equipo.

## Configuración del servicio

| Parámetro | Valor |
|---|---|
| Repositorio | `Kumpeo/seguimiento-salud-familiar` |
| Rama | `piloto-northflank` |
| Dockerfile | `./Dockerfile.pilot`, contexto en la raíz |
| Región de Render | Oregon |
| Región de Neon | AWS US West 2 (Oregon) |
| Plan | Gratuito en ambos servicios |
| Despliegues | Manuales, después de verificar GitHub Actions |
| Host autorizado | `SALUD_PILOT_HOSTS=seguimiento-salud-familiar.onrender.com` |
| Base de datos | `SALUD_PILOT_DATABASE_URL`, configurada como secreto en Render, con TLS |

## Comprobaciones

- [Interfaz HTTPS](https://seguimiento-salud-familiar.onrender.com/). El botón **Comprobar conexión** comprueba la API.
- [Salud del servicio](https://seguimiento-salud-familiar.onrender.com/api/v1/health). Comprobación de arranque usada por Render.
- [Conexión PostgreSQL](https://seguimiento-salud-familiar.onrender.com/api/v1/ready). Consulta `SELECT 1`; devuelve `{"status":"ok"}` cuando la base configurada responde.
- [Prueba del contenedor](https://github.com/Kumpeo/seguimiento-salud-familiar/actions/runs/44217235915). GitHub Actions verifica con PostgreSQL temporal, separado del piloto de Neon.

## Operación

Cambiar el secreto desde Environment de Render, desplegar y comprobar que el servicio esté Live antes de consultar el endpoint de PostgreSQL. Registrar solo el resultado, sin copiar credenciales a Git ni a las evidencias.

Alcance F0: demostración técnica con datos ficticios. La incorporación de datos reales requiere aprobación de la Puerta B.

## Activar el piloto integrado con expedientes ficticios

1. Preparar una base Neon dedicada `salud_pilot_synthetic`. Inyectar el DSN con `sslmode=verify-full` mediante un canal seguro como `SALUD_RECORDS_DSN`. Confirmar el host exacto en `SALUD_SYNTHETIC_NEON_HOST`.
2. Generar el realm mediante `python infra/identity/render_pilot_realm.py` e importarlo en la instancia Keycloak del piloto con HTTPS. Asignar contraseñas temporales a las cuentas ficticias y obtener sus identificadores OIDC para `SALUD_LOCAL_SUBJECT_A` y `SALUD_LOCAL_SUBJECT_B`.
3. Ejecutar `python -m infra.local.seed --neon` con esas variables desde un entorno autorizado. Carga cuatro expedientes ficticios y sus encuentros. El comando no forma parte del arranque de Render.
4. Configurar `SALUD_INTEGRATED_PILOT=1`, `SALUD_RECORDS_DSN`, `SALUD_OIDC_ISSUER` y `SALUD_OIDC_MFA_ACR=2` en el servicio. Proporcionar el mismo emisor como argumento de compilación `VITE_SALUD_OIDC_ISSUER`. El emisor incluye `/realms/salud-familiar-piloto`. Construir y desplegar el commit de la rama verificado en CI.
5. Confirmar HTTP 200 en `/api/v1/ready`. En modo integrado comprueba acceso de lectura a la tabla de expedientes. Iniciar sesión con una cuenta ficticia y completar MFA. Confirmar acceso al adulto y al menor de esa familia e indisponibilidad del expediente de la otra familia.

Registrar el SHA desplegado, los resultados y los pendientes sin volcar identificadores de sesión ni secretos. Esta verificación cubre expedientes y acceso. La verificación remota de adjuntos requiere almacenamiento privado y antivirus operativos.
