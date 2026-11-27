# Respaldo y restauración del piloto sintético

Trazabilidad: US-012, RNF-05, SG-07, SG-10 y CP-14.

El módulo `apps/api/synthetic_backup.py` recibe un volcado lógico PostgreSQL
y documentos en memoria. Genera un paquete cifrado y autenticado con una clave
Fernet entregada externamente y permite comprobar el SHA-256 de cada elemento
antes de devolverlo para restaurar. El formato interno lleva versión 1.
No debe persistirse ni registrarse la clave en código, GitHub o logs.

El ensayo CI `synthetic-backup.yml` genera datos ficticios y una clave efímera,
realiza un volcado PostgreSQL real, escribe una copia cifrada en directorio
temporal, la verifica y restaura a una base nueva en el servicio aislado de
pruebas. Comprueba expedientes, migraciones y el hash y tamaño del documento
recuperado contra los metadatos restaurados. No publica artefactos ni claves.

## Alcance y pendientes

- El tamaño combinado máximo es 16 MiB. Diseñar un formato de streaming
  para volúmenes mayores antes de operar.
- El módulo opera con bytes en memoria y no realiza escrituras de restauración
  por cuenta propia. El entorno receptor debe estar vacío y autorizado.
- Pendiente captura consistente de base y almacenamiento privado, gestión
  segura de las claves y rotación, planificación de copias versionadas,
  retención, segundo destino cifrado y ensayo de recuperación del despliegue.
- La integración de almacenamiento y el procedimiento definitivo de restauración
  deben verificarse junto a los módulos de documentos y el hosting elegido.
  La Puerta B permanece abierta hasta verificar el conjunto de controles.
