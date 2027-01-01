# Documentos y OCR

## Carga

En **Documentos** de cada expediente se sube un PDF o una foto (JPEG, PNG o HEIC del iPhone), de hasta 10 MB, con una descripción (por ejemplo "Cardiología - informe") y la fecha del documento.

El servidor:

1. Recibe el archivo en una carpeta temporal y calcula su SHA-256.
2. Lo valida por su **contenido** (`apps/api/document_validation.py`): el tipo declarado debe coincidir con la firma del archivo, la imagen debe estar completa y el PDF no puede traer elementos activos (JavaScript, acciones automáticas, ejecución de programas ni archivos incrustados), que un informe médico no necesita. En el MVP no hay antivirus: los archivos vienen de clínicas y laboratorios conocidos y solo los suben los dos adultos del hogar.
3. Guarda el original con un nombre aleatorio en la carpeta privada (`SALUD_DOCUMENT_STORAGE_DIR`) y su ficha en la base, con auditoría.
4. Si está configurada `SALUD_DOCUMENT_MIRROR_DIR`, deja una **copia legible** en `<Paciente>/<AAAA-MM-DD> <descripción> [<id>].<ext>`. El servicio de respaldo la sube a OneDrive cada 30 minutos. Si la copia falla, el documento igual queda guardado y la carpeta se rehace con `python -m apps.api.document_mirror`.

La descarga desde la app verifica el tamaño y el SHA-256 del original antes de entregarlo.

## OCR con revisión humana (opcional)

Con `SALUD_SYNTHETIC_OCR=1` en la API y `VITE_SALUD_SYNTHETIC_OCR=1` al compilar la web (así viene en `infra/casa`), cada foto PNG o JPEG tiene **Extraer texto**. Tesseract propone un texto que se corrige en pantalla y se guarda con **Confirmar y guardar revisión**, con autor y fecha. La propuesta sin confirmar no se guarda.

## Pruebas

- `apps/api/test_document_transfer.py`: validación por contenido, carga, descarga e integridad.
- `apps/api/test_document_mirror.py`: nombres de la copia legible y tolerancia a fallos.
- `apps/web/e2e/ensayo.mjs`: carga desde el navegador, rechazo de un archivo falso y copia legible.
