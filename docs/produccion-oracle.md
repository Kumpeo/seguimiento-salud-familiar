# Puesta en marcha en Oracle Cloud Always Free

Todo el sistema corre en una sola VM Arm gratuita en Santiago, con Docker Compose:

| Servicio | Función |
|---|---|
| Caddy | HTTPS automático con Let's Encrypt, encabezados de seguridad y bloqueo público de la consola de Keycloak. |
| App | React y FastAPI (imagen `Dockerfile.pilot`), con ClamAV y OCR. |
| Keycloak | Identidad con MFA. Realm `salud-familiar` sin cuentas de prueba. |
| PostgreSQL 17 | Bases `salud` y `keycloak`. |
| freshclam | Actualiza las firmas de ClamAV cada 2 horas. |
| migrate | Aplica las migraciones al iniciar. |

Los archivos están en `infra/oracle/`. El ensayo de este procedimiento se hizo fuera de Docker el 15 de diciembre de 2026. Cubrió Keycloak 26.8.2 detrás de Caddy, el inicio de sesión con TOTP, el registro, el PDF y la auditoría. También el respaldo cifrado a dos destinos y su restauración en un PostgreSQL nuevo, con verificación de los originales.

## 1. Crear la VM (consola de Oracle)

1. **Compute → Instances → Create instance** en la región Chile Central (Santiago).
2. Imagen **Ubuntu 24.04**. Shape **VM.Standard.A1.Flex** con 2 OCPU y 12 GB de RAM, el máximo gratuito.
3. Volumen de arranque de **100 GB**. El límite gratuito es 200 GB en total. Oracle cifra los volúmenes en reposo.
4. Sube tu llave SSH pública. No uses contraseña.
5. En la **subred → Security List**, agrega reglas de entrada para TCP 80, TCP 443 y UDP 443 desde `0.0.0.0/0`.
6. Anota la IP pública.

## 2. Nombres de dominio

Con dominio propio, crea dos registros A hacia la IP: uno para la aplicación (`salud.tudominio.cl`) y otro para la identidad (`id.tudominio.cl`).

Sin dominio, usa sslip.io, gratuito y sin registro. Con la IP `203.0.113.10` los nombres son `salud.203-0-113-10.sslip.io` e `id.203-0-113-10.sslip.io`.

## 3. Preparar el servidor

```bash
ssh ubuntu@IP
sudo install -d -m 755 /srv/salud
sudo git clone https://github.com/Kumpeo/seguimiento-salud-familiar.git /srv/salud/app
sudo /srv/salud/app/infra/oracle/instalar.sh
```

El repositorio es privado. Para clonarlo, usa un token de GitHub de solo lectura limitado a este repositorio, o una deploy key.

`instalar.sh` hace lo siguiente:
- Instala Docker, age, rclone y las actualizaciones automáticas.
- Abre los puertos 80 y 443 en iptables.
- Deja SSH solo con llave.
- Crea las carpetas de `/srv/salud` y el temporizador de respaldo.

## 4. Configuración y secretos

```bash
sudo nano /srv/salud/config/salud.env
```

Completa los nombres, un correo para Let's Encrypt y contraseñas largas (`openssl rand -hex 32`). El archivo queda con permisos 600 y nunca va a Git.

**Clave de respaldo.** Genérala en tu computador, no en el servidor:

```bash
age-keygen -o salud-respaldo-privada.txt   # guárdala en tu gestor de contraseñas y una copia impresa
age-keygen -y salud-respaldo-privada.txt   # copia la línea age1... que muestra
```

En el servidor, pega esa línea `age1...` en `/srv/salud/config/respaldo.pub`. Sin la clave privada no se puede restaurar ningún respaldo.

**Destinos de respaldo.** Crea `/srv/salud/config/rclone.conf` (permisos 600) con dos destinos compatibles con S3:

```ini
[oci]
type = s3
provider = Other
endpoint = https://<namespace>.compat.objectstorage.sa-santiago-1.oraclecloud.com
region = sa-santiago-1
access_key_id = <Customer Secret Key>
secret_access_key = <secreto>

[r2]
type = s3
provider = Cloudflare
endpoint = https://<cuenta>.r2.cloudflarestorage.com
access_key_id = <token R2>
secret_access_key = <secreto>
```

Después crea `/srv/salud/config/respaldo.env` con una sola línea:

```bash
SALUD_RESPALDO_DESTINOS="oci:seguimiento-salud-familiar r2:salud-respaldos"
```

Cada bucket debe ser privado. En OCI, la Customer Secret Key se crea en tu perfil de usuario.

## 5. Iniciar

```bash
cd /srv/salud/app
sudo docker compose --env-file /srv/salud/config/salud.env -f infra/oracle/compose.yaml up -d --build
sudo docker compose --env-file /srv/salud/config/salud.env -f infra/oracle/compose.yaml ps
```

La primera compilación en Arm tarda entre 10 y 20 minutos. Comprueba `https://SALUD_APP_HOST/api/v1/ready`: debe responder `{"status":"ok"}`.

## 6. Keycloak

La consola administrativa no se publica en Internet. Desde tu computador, abre un túnel SSH:

```bash
ssh -L 8081:127.0.0.1:8081 ubuntu@IP
```

Luego abre http://127.0.0.1:8081/admin/ con la cuenta de arranque de `salud.env` y sigue estos pasos:

1. **Master → Users:** crea tu cuenta administrativa definitiva y asígnale el rol `admin`. Inicia sesión con ella y elimina la cuenta `arranque`.
2. Borra `KC_BOOTSTRAP_ADMIN_PASSWORD` de `salud.env`.
3. **Realm `salud-familiar` → Realm settings → Email:** configura SMTP para la recuperación de cuentas. Puede ser Gmail con una contraseña de aplicación.
4. Activa **Forgot password** en **Login**.
5. **Users → Create user** para cada adulto, con correo verificado, una contraseña temporal y las acciones requeridas **Update Password** y **Configure OTP**.
6. Copia el **ID** de cada usuario.

## 7. Alta del hogar

Con el ID de Keycloak de quien administrará el hogar:

```bash
sudo docker compose --env-file /srv/salud/config/salud.env -f infra/oracle/compose.yaml \
  run --rm migrate python -m apps.api.bootstrap_household \
  --family familia --admin-subject <ID> --admin-name "George" --record-id george
```

Desde ese momento, el resto se administra en la web, en **Mi hogar**: integrantes, expedientes de los menores y permisos. Ver [hogar-y-permisos.md](hogar-y-permisos.md).

## 8. Respaldos

```bash
sudo systemctl enable --now salud-respaldo.timer
sudo systemctl start salud-respaldo.service      # primer respaldo manual
sudo journalctl -u salud-respaldo.service -n 20
```

El respaldo corre a diario a las 03:30. Guarda 7 copias locales y 30 días en cada destino, todo cifrado con age. Con la capa gratuita de 10 GB de Object Storage, 30 respaldos completos caben mientras cada uno pese menos de unos 300 MB. Para cambiar el plazo, agrega `SALUD_RESPALDO_DIAS_REMOTOS` en `respaldo.env`.

**Ensayo de restauración (requisito de la Puerta B).** En una VM nueva, o en la misma con otras carpetas:

1. Ejecuta los pasos 3 a 5, pero levanta solo `postgres`.
2. Ejecuta `infra/oracle/restaurar.sh <paquete> <clave privada>`.
3. Ejecuta `docker compose up -d`.

El script verifica el hash del paquete y de cada original.

## 9. Operación

- **Actualizar:** `cd /srv/salud/app && sudo git pull && sudo docker compose --env-file /srv/salud/config/salud.env -f infra/oracle/compose.yaml up -d --build`.
- **Monitoreo:** configura un monitor HTTP gratuito (por ejemplo UptimeRobot) sobre `/api/v1/ready`.
- **Inactividad:** Oracle puede recuperar VMs gratuitas con menos de 20% de uso durante 7 días. Si llega un aviso, la VM se recrea desde los respaldos con esta misma guía.
- **Firmas de ClamAV:** la app rechaza documentos si las firmas tienen más de 7 días. Revisa `docker compose logs freshclam` si aparecen errores 503 al subir documentos.
