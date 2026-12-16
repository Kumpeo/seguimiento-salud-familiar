# Servidor en el MacBook Air 2017 (Ubuntu Server)

Guía para dejar la app funcionando en el MacBook Air 2017 con Ubuntu Server 24.04, disco cifrado y acceso solo para la familia mediante Tailscale. Costo: $0.

## Qué queda funcionando

| Servicio | Para qué | Memoria aprox. |
|---|---|---|
| PostgreSQL | Base de datos de visitas, exámenes, medicamentos y documentos. | 100 MB |
| App | Web (React) y API (FastAPI), con login propio y OCR opcional. | 80 MB |
| Tailscale | HTTPS con nombre `*.ts.net`, solo para los dispositivos de la familia. Sin abrir puertos del router. | 40 MB |
| Respaldo | Cada 30 min sube a OneDrive las copias legibles nuevas; una vez al día, el respaldo cifrado. | 20 MB |

En OneDrive queda la carpeta **Salud Familiar**:

```
Salud Familiar/
  Sofía/2026-03-14 Cardiología - informe [a1b2c3d4].pdf   ← copia legible de cada documento
  _respaldos/salud-20260314T030000Z.tar.age              ← respaldo diario cifrado (30 días)
```

La copia legible nunca se borra desde la app (`rclone copy` solo agrega). El respaldo cifrado contiene la base y los originales; solo se abre con la clave privada que guardas fuera del Mac.

**Ensayo hecho el 16 de diciembre de 2026** (sin Docker ni Tailscale reales, que se prueban en el Mac): login con y sin código, hogar con dos adultos y una hija, visita, PDF con copia legible, rechazo de un archivo falso, bloqueo tras 10 intentos, respaldo, copia a una carpeta que simula OneDrive y restauración en una base nueva.

## 0. Antes de empezar

- **Esto borra macOS del MacBook.** Copia antes lo que quieras conservar.
- Un **pendrive de 8 GB** o más.
- **Internet por cable durante la instalación**, porque el Wi-Fi del Mac necesita un driver que se instala después: un adaptador USB a Ethernet, o compartir internet desde un teléfono Android por USB.
- Una **contraseña de disco** larga que puedas escribir de memoria. Se pide cada vez que el Mac se enciende (por ejemplo, después de un corte de luz).

## 1. Instalar Ubuntu Server con disco cifrado

1. En otro computador, descarga **Ubuntu Server 24.04 LTS** desde https://ubuntu.com/download/server y grábalo en el pendrive con balenaEtcher (https://etcher.balena.io).
2. Con el Mac apagado, conecta el pendrive y el cable de internet. Enciende manteniendo **Option (⌥)** y elige **EFI Boot**.
3. En el instalador:
   - Idioma y teclado: español, distribución **Spanish (Latin American)** o la que tenga el Mac.
   - Red: debe aparecer la conexión por cable con una dirección IP.
   - Almacenamiento: **Use an entire disk**, marca **Set up this disk as an LVM group** y **Encrypt the LVM group with LUKS**. Escribe la contraseña de disco.
   - Perfil: tu nombre, nombre del equipo `salud-mac`, tu usuario y contraseña.
   - Marca **Install OpenSSH server**. No marques ningún "snap" adicional.
4. Al terminar, retira el pendrive y reinicia. Escribe la contraseña de disco y luego entra con tu usuario.

## 2. Preparar el equipo

En el Mac (o por SSH desde otro computador de la casa: `ssh <usuario>@salud-mac.local`):

```bash
sudo apt-get update && sudo apt-get install -y git
sudo git clone https://github.com/Kumpeo/seguimiento-salud-familiar.git /srv/salud/app
sudo bash /srv/salud/app/infra/casa/instalar-ubuntu.sh
```

El repositorio es privado: Git pedirá tu usuario de GitHub y un token (https://github.com/settings/tokens, permiso de solo lectura del repositorio).

El script instala el driver Wi-Fi y pregunta el nombre y la clave de tu red, además de Docker, el control de ventilador y las actualizaciones de seguridad automáticas (sin reinicio automático, porque el disco cifrado pide la clave). También hace que cerrar la tapa no suspenda el equipo, apaga la pantalla al minuto y activa un firewall que no deja entrar nada desde internet (SSH solo desde la red de la casa).

Desconecta el cable, cierra sesión y vuelve a entrar. Deja el Mac **siempre enchufado**; puede quedar con la tapa cerrada.

## 3. Tailscale

1. Crea una cuenta en https://login.tailscale.com (sirve Google o Microsoft). El plan Personal es gratuito.
2. En **DNS**, anota el nombre de tu tailnet (termina en `.ts.net`) y activa **MagicDNS** y **HTTPS Certificates**.
3. En **Settings → Keys**, presiona **Generate auth key** (sin "Reusable" ni "Ephemeral") y cópiala.
4. Instala Tailscale en tu teléfono y en el de tu señora, e invítala en **Users → Invite**.

## 4. Configuración y secretos

```bash
sudo cp /srv/salud/app/infra/casa/env.example /srv/salud/config/salud.env
sudo nano /srv/salud/config/salud.env
```

- `SALUD_HOST=salud.<tu-tailnet>.ts.net`
- `TS_AUTHKEY=` la llave del paso 3 (se puede borrar después del primer arranque).
- `SALUD_DB_PASSWORD=` el resultado de `openssl rand -hex 32`.

**Clave de respaldo.** Genérala, guarda la privada **fuera** del Mac (gestor de contraseñas y una copia impresa) y deja en el Mac solo la pública:

```bash
age-keygen -o ~/salud-respaldo-privada.txt
cat ~/salud-respaldo-privada.txt            # cópiala a tu gestor de contraseñas
age-keygen -y ~/salud-respaldo-privada.txt | sudo tee /srv/salud/config/respaldo.pub
shred -u ~/salud-respaldo-privada.txt
```

Sin esa clave no se puede restaurar ningún respaldo, y quien entre a tu OneDrive no puede leerlos.

## 5. Iniciar

```bash
echo "alias salud='sudo docker compose --env-file /srv/salud/config/salud.env -f /srv/salud/app/infra/casa/compose.yaml'" >> ~/.bashrc
source ~/.bashrc
salud up -d --build
salud ps
```

La primera compilación tarda entre 15 y 30 minutos en este Mac. Luego, desde un teléfono con Tailscale, abre `https://salud.<tu-tailnet>.ts.net/api/v1/ready`: debe responder `{"status":"ok"}`.

## 6. OneDrive

rclone necesita un navegador una sola vez. En tu computador con Windows:

```powershell
winget install Rclone.Rclone
rclone authorize "onedrive"
```

Inicia sesión con tu cuenta **personal** de OneDrive y copia el texto que aparece entre `--->` y `<---`. Después, en el Mac:

```bash
salud run --rm --entrypoint rclone respaldo config --config /config/rclone.conf
```

Responde: `n` (nuevo), nombre `onedrive`, tipo `onedrive`, Enter en lo demás hasta "Use web browser to automatically authenticate?": `n`, pega el texto copiado, elige **OneDrive Personal or Business** y la unidad que aparece, y confirma. Luego `salud restart respaldo`.

No se recomienda la cuenta institucional: son datos de salud familiares y sus políticas probablemente no lo permiten.

## 7. Cuentas del hogar

```bash
salud exec app python -m apps.api.cuentas hogar --familia familia-tapia
```

El comando pide el usuario, el nombre y la contraseña (mínimo 12 caracteres) de cada adulto. Ambos quedan como administradores, con su propio expediente y todos los permisos sobre el del otro, para que cualquiera de los dos pueda ingresar información.

Después, en la web (**Mi hogar → Crear expediente**, tipo "Menor de edad") se agregan los hijos. Ambos adultos quedan como representantes hasta que cumplan 18 años.

**En el teléfono:** abre `https://salud.<tu-tailnet>.ts.net`, entra, y agrega la app a la pantalla de inicio (iPhone: Compartir → Agregar a inicio; Android: menú → Instalar app). Cada uno puede activar el código de verificación en **Mi cuenta** (opcional).

## 8. Operación

| Tarea | Comando o lugar |
|---|---|
| Ver el estado | `salud ps` |
| Último respaldo cifrado | `sudo cat /srv/salud/respaldos/ULTIMO-RESULTADO.txt` (dice `OK` o `ERROR`) |
| Última copia a OneDrive | `sudo cat /srv/salud/respaldos/ULTIMA-COPIA-ONEDRIVE.txt` |
| Detalle de errores | `salud logs --tail 50 respaldo` o `salud logs --tail 50 app` |
| Actualizar la app | `cd /srv/salud/app && sudo git pull && salud up -d --build` |
| Olvidé la contraseña / cuenta bloqueada | `salud exec app python -m apps.api.cuentas clave --usuario <usuario>` |
| Perdí el teléfono con el código | `salud exec app python -m apps.api.cuentas sin-codigo --usuario <usuario>` |
| Rehacer la carpeta legible de OneDrive | `salud exec app python -m apps.api.document_mirror` |
| Después de un corte de luz | Encender el Mac y escribir la contraseña de disco. Todo lo demás arranca solo. |

El respaldo revisa cada 30 minutos si el último tiene más de 23 horas; si el Mac estuvo apagado, respalda apenas vuelve.

## 9. Restaurar (y ensayo obligatorio antes de usar datos reales)

En otro equipo con Docker, o en el mismo con otro nombre de proyecto (`-p salud-prueba`):

1. Haz los pasos 2, 4 y 5 hasta `salud up -d postgres` (solo la base).
2. Descarga de OneDrive el último `salud-*.tar.age` a `/srv/salud/respaldos/` y pon la clave privada en un archivo temporal:

   ```bash
   salud --profile restaurar run --rm -v /ruta/clave.txt:/clave.txt:ro restaurar /datos/respaldos/<paquete>.tar.age /clave.txt
   shred -u /ruta/clave.txt
   salud up -d
   ```

El script verifica el paquete y el hash de cada documento original. Si el MacBook falla, este mismo procedimiento sirve para mudarse a cualquier otro computador con Linux, o más adelante a un servidor en la nube.
