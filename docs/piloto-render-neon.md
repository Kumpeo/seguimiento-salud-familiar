# Piloto sintético en Render y Neon

Render sirve React y FastAPI bajo la misma URL por HTTPS. Neon aloja PostgreSQL en Oregon para las pruebas sintéticas. Este entorno es solo para demostraciones con datos ficticios: el plan gratuito de Render no conserva archivos entre reinicios. El alojamiento elegido para datos reales es una VM de Oracle Cloud Always Free.

## Configuración del servicio

| Parámetro | Valor |
|---|---|
| Repositorio | `Kumpeo/seguimiento-salud-familiar` |
| Rama | `main`. Si el servicio todavía apunta a `piloto-northflank`, cambiarlo en Render. |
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
- [Conexión PostgreSQL](https://seguimiento-salud-familiar.onrender.com/api/v1/ready). En la demo ejecuta `SELECT 1` con `SALUD_PILOT_DATABASE_URL`. Con `SALUD_INTEGRATED_PILOT=1` usa `SALUD_RECORDS_DSN` y comprueba que puede leer la tabla `records`. Ambos modos pueden responder `{"status":"ok"}`. Para confirmar el modo integrado, comprueba también la ruta protegida indicada más abajo.
- [Prueba del contenedor](https://github.com/Kumpeo/seguimiento-salud-familiar/actions/runs/44217235915). GitHub Actions verifica con PostgreSQL temporal, separado del piloto de Neon.

## Operación

Cambiar el secreto desde Environment de Render, desplegar y comprobar que el servicio esté Live antes de consultar el endpoint de PostgreSQL. Registrar solo el resultado, sin copiar credenciales a Git ni a las evidencias.

Alcance F0: demostración técnica con datos ficticios. La incorporación de datos reales requiere aprobación de la Puerta B.

## Activar el piloto integrado con expedientes ficticios

1. Preparar una base Neon dedicada `salud_pilot_synthetic`. Inyectar el DSN con `sslmode=verify-full` mediante un canal seguro como `SALUD_RECORDS_DSN`. Confirmar el host exacto en `SALUD_SYNTHETIC_NEON_HOST`.
2. Arrancar el servicio separado de Keycloak según la configuración indicada abajo. La imagen ya incluye el realm ficticio. Asignar contraseñas temporales a las cuentas ficticias y obtener sus identificadores OIDC para `SALUD_LOCAL_SUBJECT_A` y `SALUD_LOCAL_SUBJECT_B`.
3. Ejecutar `python -m infra.local.seed --neon` con esas variables desde un entorno autorizado. Carga cuatro expedientes ficticios y sus encuentros. El comando no forma parte del arranque de Render.
4. Configurar `SALUD_INTEGRATED_PILOT=1`, `SALUD_RECORDS_DSN`, `SALUD_OIDC_ISSUER` y `SALUD_OIDC_MFA_ACR=2` en el servicio. Proporcionar el mismo emisor como argumento de compilación `VITE_SALUD_OIDC_ISSUER`. El emisor incluye `/realms/salud-familiar-piloto`. Construir y desplegar el commit de la rama verificado en CI.
5. Confirmar HTTP 200 en `/api/v1/ready`. En modo integrado comprueba acceso de lectura a la tabla de expedientes. Iniciar sesión con `adulto-a` y completar MFA. Confirmar acceso a `adulto-ficticio-a` y `menor-ficticio-a` y que `adulto-ficticio-b` aparece como no disponible. Volver al expediente propio y abrir **Informes → Resumen → Generar y descargar PDF**. Abrir el archivo y cotejar el identificador ficticio y su encuentro de prueba. En el candidato que incorpora el cambio de cuenta, pulsa **Cambiar de cuenta**, completa la salida del proveedor e inicia sesión como `adulto-b` con MFA en la misma ventana. Verifica que la vista anterior se haya borrado, comprueba el acceso a sus expedientes y su PDF, y confirma el rechazo del expediente adulto A.

Antes de iniciar sesión, ejecutar `python -m infra.verificar_piloto_remoto --app https://seguimiento-salud-familiar.onrender.com --issuer https://HOST-IDENTIDAD/realms/salud-familiar-piloto` con el host de identidad del piloto. El comando comprueba la API, la base configurada, el emisor y la respuesta 401 Bearer de la ruta de expedientes con un identificador ficticio. Si `/api/v1/health` y `/api/v1/ready` responden correctamente pero la ruta ficticia devuelve HTTP 404, la instancia publicada todavía no acredita el modo integrado. Comprueba en Render el SHA desplegado y la configuración `SALUD_INTEGRATED_PILOT` antes de iniciar la prueba autenticada del paso 5.

Si `/api/v1/ready` devuelve HTTP 503 en modo integrado, comprueba que `SALUD_RECORDS_DSN` apunta a la base sintética y que las migraciones terminaron. El rechazo de una consulta sin sesión también usa esa base para registrar la auditoría. Si la ruta protegida devuelve HTTP 503 con «Auditoría temporalmente no disponible», comprueba la tabla `record_read_audit` y que el rol de la aplicación pueda insertar en ella. Una prueba de lectura satisfactoria en `/api/v1/ready` no acredita ese permiso. Para esta comprobación, un rol ficticio de PostgreSQL con `SELECT` sobre `records` e `INSERT` sobre las columnas `actor_subject`, `record_id` y `outcome` de `record_read_audit` fue suficiente. El identificador automático de la fila no requirió `USAGE` sobre la secuencia. Estos permisos cubren el diagnóstico sin sesión. Los flujos autenticados se validan por separado. Repite el diagnóstico después de recuperar la disponibilidad. [Ensayo local con PostgreSQL temporal](https://github.com/Kumpeo/seguimiento-salud-familiar/pull/63#issuecomment-7579476109).

En el servicio de Render, abre [**Deploys**](https://render.com/docs/deploys), selecciona el despliegue marcado **Live** y registra su SHA junto con los resultados y los pendientes. Si hay un despliegue más reciente en curso o fallido, usa el SHA del que sigue sirviendo tráfico. Excluye identificadores de sesión y secretos. Registrar el resultado del PDF de cada cuenta sin adjuntar los archivos generados. Para el ensayo remoto de adjuntos y OCR, prepara el almacenamiento privado y comprueba que las firmas del antivirus estén vigentes. Configura `SALUD_SYNTHETIC_OCR=1` en la API y `VITE_SALUD_SYNTHETIC_OCR=1` como argumento de compilación de la aplicación web antes de construir el contenedor. Con la imagen construida para el SHA candidato, ejecuta `docker run --rm --entrypoint tesseract IMAGEN_DEL_PILOTO --list-langs`, sustituyendo `IMAGEN_DEL_PILOTO` por la referencia de esa imagen. Confirma que la lista contiene `spa`. Sigue el [ensayo documental](documentos-piloto.md#ensayo-de-ocr-con-revisión-humana) para verificar la carga, la corrección manual y la recuperación del texto confirmado. Registra por separado qué resultados se obtuvieron en Render y cuáles se verificaron en CI.

### Evidencia previa al despliegue

- [Prueba local con Chromium, Keycloak y PostgreSQL](https://github.com/Kumpeo/seguimiento-salud-familiar/pull/70#issuecomment-7517903769). Se verificaron MFA, cambio de cuenta en la misma ventana, aislamiento de expedientes y descarga del PDF de ambas cuentas ficticias.
- [Prueba de integración de la web](https://github.com/Kumpeo/seguimiento-salud-familiar/pull/71#issuecomment-7541938749). Se verificaron la cronología y el cierre de sesión del proveedor con respuestas simuladas.

Para la aceptación en Render, repetir los pasos contra el SHA desplegado y registrar los resultados en GitHub.

### Servicio de identidad del piloto

- Crear un Web Service separado para Keycloak. Usar la rama `main`, el contexto en la raíz y el Dockerfile `infra/identity/Dockerfile.render`. La compilación equivalente es `docker build -f infra/identity/Dockerfile.render .`.
- En **Settings → Health Checks** de ese servicio, usar `/realms/salud-familiar-piloto/.well-known/openid-configuration`. Así Render comprueba que el realm importado responde antes de dirigir tráfico.
- Configurar `PORT=8080` en Render y `KC_HTTP_PORT=8080` en Keycloak para que ambos usen el mismo puerto HTTP interno.
- Configurar `KC_HOSTNAME` con la URL HTTPS de identidad y `KC_DB_URL`, `KC_DB_USERNAME` y `KC_DB_PASSWORD` para un PostgreSQL dedicado a Keycloak. Para Neon, usar `jdbc:postgresql://HOST-DIRECTO:5432/BASE-DE-IDENTIDAD?sslmode=verify-full` en `KC_DB_URL`. Introducir el usuario y la contraseña por separado desde el panel.
- Si el proxy termina TLS, habilitar `KC_HTTP_ENABLED=true` solo detrás del proxy. Configurar `KC_PROXY_HEADERS` según los encabezados que el proxy sobrescribe y limitar los proxies de confianza. Restringir el acceso administrativo. Consultar [la guía de proxy de Keycloak](https://www.keycloak.org/server/reverseproxy.html).
- Para el primer arranque con la base de identidad vacía, definir `KC_BOOTSTRAP_ADMIN_USERNAME` y `KC_BOOTSTRAP_ADMIN_PASSWORD` en el entorno de ese servicio. Usar la cuenta temporal para preparar las cuentas ficticias desde un canal administrativo restringido. Al terminar, eliminar la cuenta temporal y retirar las variables de arranque. Si se requiere conservar acceso administrativo, comprobar primero una cuenta administrativa de reemplazo. [Administración inicial de Keycloak](https://www.keycloak.org/server/bootstrap-admin-recovery).
- Verificar `/realms/salud-familiar-piloto/.well-known/openid-configuration` y comprobar que el campo `issuer` coincide exactamente con el emisor que usan la API y el frontend. El arranque y este contrato se comprobaron con PostgreSQL temporal en [CI](https://github.com/Kumpeo/seguimiento-salud-familiar/actions/runs/46874725972).
