# Respaldo y restauración del piloto sintético

Trazabilidad: US-012, RNF-05, SG-07, SG-10 y CP-14.

El módulo `apps/api/synthetic_backup.py` cifra un volcado lógico PostgreSQL
y documentos con una clave Fernet externa. Verifica los SHA-256 y usa un
formato interno con versión 1. Nunca registrar ni almacenar la clave en Git.

`snapshot_backup.capture_snapshot` exporta una instantánea de PostgreSQL
(REPEATABLE READ, READ ONLY), obtiene el manifest de documentos de esa misma
instantánea y entrega el identificador al encargado del volcado. El volcado
debe usar `pg_dump --snapshot`. El almacén contiene originales inmutables
con claves UUID. Se leen exclusivamente los originales que figuran en el
manifest, verificando su hash, longitud y el límite combinado. El proceso
falla si un original falta o no coincide. Pausar eliminación y modificación
de archivos durante la captura; incorporar esta condición al procedimiento
operativo antes de habilitarlo.

Tras autenticar y descifrar el paquete, restaurar el volcado en una base nueva,
sin acceso a entornos operativos. `snapshot_backup.restore_documents` valida
las claves, el conjunto completo, el hash y la longitud contra los metadatos
de esa base antes de crear un directorio de originales nuevo. Un destino existente no se sobrescribe. Si falla una escritura, el proceso
intenta retirar los archivos recién creados y conserva el error de escritura.
Si alguna eliminación falla, registra una nota genérica y puede quedar un
resto en el destino. En ese caso, mantén el destino aislado y usa otro
para repetir la prueba. Si el ensayo falla, descarta la base aislada según
el procedimiento autorizado y restaura desde una base nueva.

El ensayo CI usa PostgreSQL 17, dos archivos ficticios y una clave efímera.
Registra un alta adicional mientras se captura la instantánea y verifica que
no figure en la restauración. Comprueba expedientes, migraciones, hash del
original recuperado y rechazo ante originales inconsistentes y ante un
destino existente. No publica artefactos ni claves.

El ensayo local CP-14 con PostgreSQL temporal combinó el código de
los PR #67 y #68. Las pruebas unitarias verificaron el límite del paquete. La prueba cubrió un alta
concurrente, el SHA-256 del original y el rechazo de originales ausentes o
alterados y de un destino existente. [Evidencia del ensayo local](https://github.com/Kumpeo/seguimiento-salud-familiar/pull/68#issuecomment-7547370885).

## Alcance y pendientes

- El volcado y los documentos tienen un límite combinado de 16 MiB antes
  de codificarlos. El paquete cifrado tiene un límite de 48 MiB, incluidos
  el manifiesto y la expansión de la codificación y el cifrado. Si el paquete
  supera ese límite, la generación falla antes de entregarlo y el lector
  también lo rechaza. Diseñar un formato de streaming para volúmenes mayores
  antes de operar con conjuntos que superen el límite. En el piloto, usar solo
  conjuntos ficticios que quepan en ambos límites.
- Pendiente orquestación operativa de copias versionadas, segundo destino
  cifrado, retención, gestión de claves y rotación segura.
- El ensayo integrado local se prepara en [piloto-local-integrado.md](piloto-local-integrado.md).
- Probar restauración de todas las funciones finales en el alojamiento elegido.
  La Puerta B permanece abierta hasta verificar el conjunto de controles y
  obtener la aprobación de uso de datos reales.
