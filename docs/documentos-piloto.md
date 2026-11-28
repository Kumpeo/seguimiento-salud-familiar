# Originales documentales del piloto sintético

RF-05, SG-06, SG-07, SG-12: habilitar almacenamiento privado solo en el entorno sintético.

- `SALUD_DOCUMENT_STORAGE_DIR`: directorio existente, privado y fuera de la raíz web. Debe estar en un volumen cifrado y accesible exclusivamente al proceso de API.
- `SALUD_DOCUMENT_MAX_BYTES`: límite de archivo (predeterminado 10485760 bytes). Configurar también el límite del proxy.
- El entorno de ejecución debe proveer `file` (libmagic) y `clamscan` con firmas vigentes. Si faltan, vencen las operaciones o el análisis no finaliza correctamente, la carga se rechaza. Queda pendiente instalar/verificar estas dependencias en el servicio remoto de pruebas y verificar el volumen cifrado.

## API v1 del piloto

- `POST /api/v1/expedientes/{id}/documentos` recibe bytes del archivo, no multipart. El tipo se declara en `Content-Type` (PDF, PNG, JPEG), la procedencia en `X-Document-Source` y la fecha opcional en `X-Document-Date` (ISO). Exige permiso de escritura por expediente. Devuelve los metadatos con ID, hash y tamaño, sin clave de almacén.
- `GET /api/v1/expedientes/{id}/documentos/{docId}/descarga` exige acceso al original (DOCUMENT), verifica que la fila pertenezca al expediente, comprueba el tamaño y hash antes de exponer bytes, registra el acceso y devuelve el archivo como adjunto sin caché.
- Respuesta 503 cuando el almacén o validación no está disponible; 413 cuando excede el límite; 400 para archivo rechazado; errores de visibilidad indistinguibles mediante 404.

Las pruebas locales sustituyen el proceso de antivirus y las conexiones de datos; la persistencia del archivo es real en directorio temporal. El flujo de metadatos se comprueba adicionalmente con PostgreSQL en CI. Se requiere el ensayo completo con escáner, volumen cifrado y base de datos del piloto antes de la Puerta B. Una interrupción del proceso entre archivo y transacción puede dejar un objeto huérfano; la reconciliación es una tarea operativa pendiente.
