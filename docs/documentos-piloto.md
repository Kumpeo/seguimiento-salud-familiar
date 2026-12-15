# Originales documentales del piloto sintético

RF-05, SG-06, SG-07, SG-12: habilitar almacenamiento privado solo en el entorno sintético.

- `SALUD_DOCUMENT_STORAGE_DIR`: directorio existente, privado y fuera de la raíz web. Debe estar en un volumen cifrado y accesible exclusivamente al proceso de API.
- `SALUD_CLAMAV_DATABASE_DIR`: ruta opcional a firmas oficiales actualizadas y legibles por la API. Montar el directorio en modo de solo lectura para la API y actualizar las firmas mediante un proceso separado. Si se omite, ClamAV usa su directorio predeterminado.
- `SALUD_DOCUMENT_MAX_BYTES`: límite de archivo (predeterminado 10485760 bytes). Configurar también el límite del proxy.
- El entorno de ejecución debe proveer `file` (libmagic) y `clamscan` con firmas vigentes. Se exigen firmas oficiales de máximo siete días. Se rechazan documentos cifrados y análisis que exceden los límites, además de herramientas ausentes, errores y tiempos agotados. Queda pendiente instalar/verificar estas dependencias en el servicio remoto de pruebas y verificar el volumen cifrado.

## API v1 del piloto

- `POST /api/v1/expedientes/{id}/documentos` recibe bytes del archivo, no multipart. El tipo se declara en `Content-Type` (PDF, PNG, JPEG), la procedencia en `X-Document-Source` y la fecha opcional en `X-Document-Date` (ISO). Exige permiso de escritura por expediente. Devuelve los metadatos con ID, hash y tamaño, sin clave de almacén.
- `GET /api/v1/expedientes/{id}/documentos/{docId}/descarga` exige acceso al original (DOCUMENT), verifica que la fila pertenezca al expediente, comprueba el tamaño y hash antes de exponer bytes, registra el acceso y devuelve el archivo como adjunto sin caché.
- Respuesta 503 cuando el almacén o validación no está disponible; 413 cuando excede el límite; 400 para archivo rechazado; errores de visibilidad indistinguibles mediante 404.

Las pruebas locales sustituyen el proceso de antivirus y las conexiones de datos; la persistencia del archivo es real en directorio temporal. El flujo de metadatos se comprueba adicionalmente con PostgreSQL en CI. Se requiere el ensayo completo con escáner, volumen cifrado y base de datos del piloto antes de la Puerta B. Una interrupción del proceso entre archivo y transacción puede dejar un objeto huérfano; la reconciliación es una tarea operativa pendiente.


## Preparación local (Linux/WSL, entorno exclusivamente ficticio)

En una distribución Debian o Ubuntu con los repositorios oficiales disponibles, instala las herramientas de validación y actualiza la base de firmas con el actualizador oficial de ClamAV. Usa una ubicación privada de desarrollo en un volumen cifrado. Ejecuta la API y el escáner con el mismo usuario dedicado, y configura la actualización periódica de firmas fuera de la API.

```bash
sudo apt-get update
sudo apt-get install -y file clamav clamav-freshclam
# Ejecutar freshclam de forma manual únicamente si su servicio no está activo.
sudo freshclam
file --version
clamscan --version
# En la ubicación privada cifrada elegida para la prueba:
mkdir -m 700 piloto-originales
export SALUD_DOCUMENT_STORAGE_DIR="$(realpath piloto-originales)"
export SALUD_DOCUMENT_MAX_BYTES=10485760
```

Para verificar con un PDF ordinario de contenido exclusivamente ficticio que hayas creado para esta prueba:

```bash
python - <<'PY'
from apps.api.document_validation import validate_document
with open("ejemplo-ficticio.pdf", "rb") as sample:
    assert validate_document(sample, "application/pdf")
PY
```

El rechazo de un tipo declarado que no coincide con los bytes y la indisponibilidad del antivirus se verifican mediante pruebas automatizadas. El despliegue local no autoriza utilizar datos reales.

## Ensayo de OCR con revisión humana

- Activa `SALUD_SYNTHETIC_OCR=1` en la API y `VITE_SALUD_SYNTHETIC_OCR=1` al compilar el frontend. La imagen del piloto incluye Tesseract y el modelo en español. Para ejecutar la API fuera del contenedor, instala Tesseract y el modelo `spa`.
- En **Documentos**, carga un PNG o JPEG ficticio de hasta 5 MiB. Selecciona **Extraer texto**, compara el texto provisional con el original y corrígelo en pantalla.
- Pulsa **Confirmar y guardar revisión** para registrar el texto, su origen, el autor y la fecha. Se requiere permiso sobre el documento y permiso de escritura en el expediente.
- Selecciona **Ver revisión guardada** para comprobar que se recupera la versión confirmada y que corresponde al original.

El [ensayo de navegador con MFA, ClamAV y PostgreSQL temporal](https://github.com/Kumpeo/seguimiento-salud-familiar/actions/runs/47339689739) carga una imagen ficticia desde la interfaz, verifica que la vista previa no se guarde y comprueba la confirmación y recuperación de la revisión. Queda repetir el ensayo en Render con la base dedicada de Neon y el almacenamiento privado del piloto.

## Ensayo independiente del bucket privado en OCI

Este ensayo usa un bucket existente, dedicado al piloto, en Chile Central (Santiago). La aplicación sigue usando el almacenamiento descrito arriba. Una prueba satisfactoria de OCI acredita el bucket y el acceso del operador, y la integración con la aplicación requiere su propia prueba.

1. En **Storage → Object Storage & Archive Storage → Buckets**, seleccionar el compartimento del piloto. Abrir el bucket y comprobar que su visibilidad sea **Private**.
2. Crear localmente un archivo de texto pequeño con contenido ficticio, por ejemplo `Prueba sintética de almacenamiento de Salud Familiar`. Elegir un nombre de objeto único y subir el archivo desde la página del bucket.
3. Descargar ese mismo objeto desde el panel y comparar el SHA-256 del original y de la descarga. Guarda la descarga con un nombre distinto en la misma carpeta local, sin sobrescribir el original. Luego compara ambos archivos desde esa carpeta en PowerShell:

   ```powershell
   $original = Get-FileHash -LiteralPath '.\ejemplo-ficticio.txt' -Algorithm SHA256 -ErrorAction Stop
   $descarga = Get-FileHash -LiteralPath '.\ejemplo-ficticio-descargado.txt' -Algorithm SHA256 -ErrorAction Stop
   if ($original.Hash -ne $descarga.Hash) { throw 'La descarga difiere del archivo original.' }
   'Coinciden los SHA-256 del original y la descarga.'
   ```

   Ajusta los nombres a los dos archivos de la prueba. Registra la coincidencia solo después de ejecutar la comparación.

4. Registrar región, visibilidad, resultado de la carga y descarga y coincidencia del hash. Excluir credenciales, enlaces de acceso y datos personales del registro. Eliminar el objeto de prueba únicamente si se creó para este ensayo y puede identificarse con certeza.

[Documentación de Oracle sobre buckets](https://docs.oracle.com/en-us/iaas/Content/Object/Tasks/managingbuckets_topic-To_get_a_list_of_buckets_concept.htm).
