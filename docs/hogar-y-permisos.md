# Hogar, permisos, anulación y exportación

El hogar se administra desde la web, en **Mi hogar**, una vez iniciada la sesión. El servidor decide cada permiso y registra cada acción, permitida o denegada, en `household_audit`.

## Alta inicial

El operador crea el hogar una sola vez, con la cuenta de Keycloak de la persona que lo administrará:

```powershell
$env:SALUD_RECORDS_DSN = "<DSN de la base>"
.\.venv\Scripts\python -m apps.api.migrate_records
.\.venv\Scripts\python -m apps.api.bootstrap_household --family familia-1 --admin-subject <ID de Keycloak> --admin-name "Nombre" --record-id adulto-1
```

El comando crea la familia, la membresía con rol de administración y el expediente de adulto de esa persona. Falla si el hogar, la cuenta o el expediente ya existen.

## Qué puede hacer cada cuenta

| Acción | Quién | Regla |
|---|---|---|
| Agregar integrante | Administración del hogar | La cuenta debe existir en Keycloak y no pertenecer a otro hogar. |
| Crear expediente de adulto | Administración del hogar | Requiere una cuenta titular del hogar sin otro expediente. |
| Crear expediente de menor | Administración del hogar | Requiere fecha de nacimiento. Quien lo crea queda como representante con todas las facultades hasta que cumpla 18 años. |
| Delegar un expediente de adulto | Su titular | Solo lectura, con vencimiento opcional. |
| Otorgar facultades sobre un menor | Administración del hogar o quien tenga **Administrar permisos** | Cualquier facultad. El vencimiento nunca supera los 18 años. |
| Revocar | Quien puede otorgar | Efecto inmediato en la siguiente consulta. |
| Anular o corregir | Titular o representante con **Registrar** | El registro queda en `<tabla>_all` con fecha, cuenta, motivo y, si corrige, el ID del registro correcto. Deja de aparecer en listas, informes y exportaciones. |
| Consultar auditoría | Titular o quien tenga **Auditoría** | Muestra lecturas, creaciones, anulaciones, permisos y exportaciones del expediente. |
| Exportar | Titular o quien tenga **Informes y exportación** | Descarga un JSON con los registros vigentes y los metadatos de documentos, sin claves de almacenamiento. |

## Diseño de la anulación

La migración `091_households_and_voids.sql` renombra cada tabla clínica a `<tabla>_all`, le agrega `voided_at`, `voided_by`, `void_reason` y `replaced_by`, y crea una vista con el nombre original que excluye lo anulado. Así todas las consultas existentes ignoran lo anulado sin cambios. El respaldo lee `documents_all` para conservar también los originales anulados.

## Pruebas

`apps/api/test_households_db.py` recorre el ciclo completo con PostgreSQL. Se ejecuta con `SALUD_TEST_DSN` apuntando a una base desechable, y en la CI completa mediante `households.yml`.
