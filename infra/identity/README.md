# Keycloak local · F1

El servicio escucha únicamente en loopback y usa cuentas ficticias.

1. Define `SALUD_KEYCLOAK_ADMIN_PASSWORD` en tu entorno local y ejecuta `docker compose -f infra/identity/compose.yaml up -d`.
2. Abre http://127.0.0.1:8080/admin/ y selecciona el realm `salud-familiar-piloto`. Asigna una contraseña temporal distinta a cada cuenta ficticia en **Users → Credentials**. Guarda los valores únicamente en el entorno de prueba.
3. En http://127.0.0.1:8080/realms/salud-familiar-piloto/account/, ingresa con cada cuenta. Verifica que Keycloak exige cambiar la contraseña y registrar TOTP. Cierra sesión y confirma que una nueva sesión pide el código del autenticador.
4. Integra React con el cliente OIDC `salud-familiar-web`, que requiere PKCE S256 y acepta como retorno la raíz de http://127.0.0.1:5173/. Antes de habilitar expedientes, FastAPI debe verificar la identidad y el segundo factor, luego aplicar la política de expediente con permisos obtenidos del servidor.
