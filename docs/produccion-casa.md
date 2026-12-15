# Puesta en marcha en un computador de la casa

Todo el sistema corre en un computador propio con Docker. La entrada es por **Tailscale**, que entrega HTTPS con un nombre `salud.<tu-tailnet>.ts.net` sin abrir puertos del router ni comprar un dominio. Los respaldos van cifrados a **OneDrive**.

| Servicio | Función |
|---|---|
| Tailscale | Red privada de la familia y certificado HTTPS. Publica la app en el puerto 443 y la identidad en el 8443. |
| Caddy | Encabezados de seguridad, CSP y bloqueo de la consola de Keycloak. |
| App | React y FastAPI (imagen `Dockerfile.pilot`), con ClamAV y OCR. |
| Keycloak | Identidad con MFA. Realm `salud-familiar` sin cuentas de prueba. |
| PostgreSQL 17 | Bases `salud` y `keycloak`. |
| freshclam | Actualiza las firmas de ClamAV cada 2 horas. |
| respaldo | Respaldo diario cifrado con age y copiado con rclone a OneDrive. |

Los archivos están en `infra/casa/`. El ensayo se hizo el 15 de diciembre de 2026, fuera de Docker y simulando Tailscale con Caddy. Cubrió el inicio de sesión con TOTP contra Keycloak en el puerto 8443, el registro, el PDF y la auditoría, además del respaldo, la copia y la restauración en un PostgreSQL nuevo.

**Pendiente de probar en el equipo real:** Tailscale, las imágenes Docker y la conexión con OneDrive.

## Requisitos del computador

- **Memoria:** 8 GB de RAM como mínimo; 16 GB es lo ideal. **Disco:** 40 GB libres.
- **Sistema:** Windows 10 u 11 (con WSL2), macOS o Linux.
- **Funcionamiento:** encendido todo el día, sin suspensión. Si se apaga, la app queda caída hasta que vuelva, pero no se pierden datos.
- **Disco cifrado:** BitLocker o Cifrado de dispositivo en Windows, FileVault en Mac, LUKS en Linux.

## 1. Instalar programas (Windows)

En PowerShell:

```powershell
winget install Docker.DockerDesktop Git.Git FiloSottile.age Rclone.Rclone
```

- **Docker Desktop** es gratuito para uso personal. En **Settings → General**, activa **Start Docker Desktop when you sign in**.
- **Memoria para Docker:** si el equipo tiene 8 GB, crea `%UserProfile%\.wslconfig` con estas dos líneas para que Docker pueda usar 6 GB:

  ```ini
  [wsl2]
  memory=6GB
  ```

- **Energía:** en **Configuración → Sistema → Energía**, deja "Suspender" en **Nunca**.

En Mac o Linux, instala Docker (Desktop o Engine), git, age y rclone con el gestor de paquetes. Los comandos que siguen son los mismos, cambiando las rutas `C:/salud/...` por `~/salud/...`.

## 2. Carpetas y código

```powershell
mkdir C:\salud\config, C:\salud\respaldos
git clone https://github.com/Kumpeo/seguimiento-salud-familiar.git C:\salud\app
copy C:\salud\app\infra\casa\env.example C:\salud\config\salud.env
```

El repositorio es privado. Git te pedirá iniciar sesión en GitHub la primera vez.

## 3. Tailscale

1. Crea una cuenta en https://login.tailscale.com (sirve una cuenta de Google o Microsoft). El plan Personal es gratuito para hasta 6 personas.
2. En **DNS**, anota el **nombre de tu tailnet**, que termina en `.ts.net`, y activa **MagicDNS** y **HTTPS Certificates**.
3. En **Settings → Keys**, presiona **Generate auth key**, sin marcar "Reusable" ni "Ephemeral", y cópiala.
4. Instala la app Tailscale en el teléfono o computador de cada adulto que usará la app, e invítalos en **Users → Invite**.

**Acceso público (opcional).** Si alguien no puede instalar Tailscale, cambia `SALUD_ACCESO=publico` en `salud.env`. Con eso Tailscale Funnel publica el mismo nombre en internet, protegido por el login con MFA. La primera vez, la consola de Tailscale pide habilitar Funnel en **Access controls**.

## 4. Configuración y secretos

Edita `C:\salud\config\salud.env`:

- `SALUD_HOST=salud.<tu-tailnet>.ts.net`
- `TS_AUTHKEY=` con la llave del paso 3. Puedes borrarla después del primer arranque.
- Dos contraseñas largas y distintas para las bases, más la contraseña de arranque de Keycloak. El archivo explica cómo generarlas.

**Clave de respaldo.** Genérala y guárdala **fuera** del computador, en tu gestor de contraseñas y en una copia impresa:

```powershell
age-keygen -o salud-respaldo-privada.txt
age-keygen -y salud-respaldo-privada.txt | Out-File -Encoding ascii C:\salud\config\respaldo.pub
```

Después de guardarla, borra `salud-respaldo-privada.txt` del computador. Sin esa clave no se puede restaurar ningún respaldo, y quien solo tenga OneDrive no puede leerlos.

**OneDrive.** Conecta rclone a tu cuenta **personal**:

```powershell
rclone config --config C:\salud\config\rclone.conf
```

Responde: `n` (nuevo), nombre `onedrive`, tipo `onedrive` y Enter en lo demás hasta "Use web browser to automatically authenticate": `y`. Inicia sesión en el navegador, elige **OneDrive Personal** y confirma.

Para una segunda copia, agrega otro destino, por ejemplo un disco externo `E:/salud-respaldos` u otra cuenta personal, y súmalo en `SALUD_RESPALDO_DESTINOS` separado por un espacio. No se recomienda la cuenta institucional: son datos de salud familiares, y sus políticas probablemente no lo permiten aunque vayan cifrados.

## 5. Iniciar

```powershell
cd C:\salud\app
docker compose --env-file C:\salud\config\salud.env -f infra/casa/compose.yaml up -d --build
docker compose --env-file C:\salud\config\salud.env -f infra/casa/compose.yaml ps
```

La primera compilación tarda entre 10 y 20 minutos. Después, desde un dispositivo con Tailscale, abre `https://salud.<tu-tailnet>.ts.net/api/v1/ready`. Debe responder `{"status":"ok"}`.

Al reiniciar el computador, Docker Desktop levanta todo solo, porque los servicios usan `restart: unless-stopped`. En Windows, Docker Desktop arranca al iniciar sesión, así que el equipo debe quedar con la sesión iniciada, aunque esté bloqueado.

## 6. Keycloak

La consola administrativa solo se abre en el mismo computador: http://127.0.0.1:8081/admin/, con la cuenta de arranque de `salud.env`.

1. **Master → Users:** crea tu cuenta administrativa definitiva y asígnale el rol `admin`. Inicia sesión con ella y elimina la cuenta `arranque`.
2. Borra `KC_BOOTSTRAP_ADMIN_PASSWORD` de `salud.env`.
3. **Realm `salud-familiar` → Realm settings → Email:** configura SMTP para la recuperación de cuentas. Puede ser Gmail con una contraseña de aplicación.
4. Activa **Forgot password** en **Login**.
5. **Users → Create user** para cada adulto, con correo verificado, una contraseña temporal y las acciones requeridas **Update Password** y **Configure OTP**.
6. Copia el **ID** de cada usuario.

## 7. Alta del hogar

```powershell
docker compose --env-file C:\salud\config\salud.env -f infra/casa/compose.yaml `
  run --rm migrate python -m apps.api.bootstrap_household `
  --family familia --admin-subject <ID> --admin-name "George" --record-id george
```

Desde ese momento, el resto se administra en la web, en **Mi hogar**. Ver [hogar-y-permisos.md](hogar-y-permisos.md).

## 8. Respaldos

El servicio `respaldo` revisa cada 30 minutos. Si el último respaldo tiene más de 23 horas, crea uno nuevo, así que también funciona si el computador estuvo apagado.

- **Contenido:** las bases `salud` y `keycloak` más los documentos, cifrado con age.
- **Copias:** guarda 7 en `C:\salud\respaldos` y 30 días en OneDrive.
- **Estado:** `C:\salud\respaldos\ULTIMO-RESULTADO.txt` dice `OK` o `ERROR`. Para ver el detalle: `docker compose ... logs respaldo`.

**Ensayo de restauración (requisito de la Puerta B).** Hazlo en otro computador, o en el mismo con otro nombre de proyecto (`-p salud-prueba`):

1. Ejecuta los pasos 2 a 4 y levanta solo la base: `docker compose ... up -d postgres`.
2. Copia el paquete `.tar.age` a la carpeta de respaldos y la clave privada a una ruta temporal. Luego:

   ```powershell
   docker compose --env-file C:\salud\config\salud.env -f infra/casa/compose.yaml --profile restaurar `
     run --rm -v C:/ruta/clave.txt:/clave.txt:ro restaurar /datos/respaldos/<paquete>.tar.age /clave.txt
   ```

3. Borra la clave temporal y ejecuta `docker compose ... up -d`.

El script verifica el hash del paquete y de cada documento original.

## 9. Operación

- **Actualizar:** `cd C:\salud\app; git pull; docker compose --env-file C:\salud\config\salud.env -f infra/casa/compose.yaml up -d --build`.
- **Firmas de ClamAV:** la app rechaza documentos si las firmas tienen más de 7 días. Si aparecen errores 503 al subir documentos, revisa `docker compose ... logs freshclam`.
- **Mudanza:** si el computador falla, se reinstala en otro con esta guía y se restaura el último respaldo de OneDrive. También sirve para pasar más adelante a un servidor en la nube; la guía [produccion-oracle.md](produccion-oracle.md) sigue disponible.
