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
