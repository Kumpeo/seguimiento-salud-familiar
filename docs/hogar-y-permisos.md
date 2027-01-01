# Hogar, permisos, anulación y exportación

El hogar se administra desde la web, en **Mi hogar**, una vez iniciada la sesión. El servidor decide cada permiso y registra cada acción, permitida o denegada, en `household_audit`.

## Alta inicial

El operador crea el hogar una sola vez en el servidor (ver [servidor-macbook.md](servidor-macbook.md), paso 7):

```bash
python -m apps.api.cuentas hogar --familia familia-tapia
```

El comando pide usuario, nombre y contraseña de uno o dos adultos. Cada adulto queda con su cuenta, rol de administración, su propio expediente y todos los permisos sobre el expediente del otro. Falla si el hogar o un usuario ya existen.

Las cuentas son propias de la app (`apps/api/accounts.py`): contraseña con argon2 de al menos 12 caracteres, sesión de 12 horas, bloqueo de 15 minutos tras 10 intentos fallidos y código TOTP opcional que cada persona activa en **Mi cuenta**. El operador puede fijar una contraseña nueva (`cuentas clave`) o quitar el código (`cuentas sin-codigo`).

## Qué puede hacer cada cuenta

| Acción | Quién | Regla |
|---|---|---|
| Crear expediente de adulto | Administración del hogar | Requiere una cuenta titular del hogar sin otro expediente. |
| Crear expediente de menor | Administración del hogar | Requiere fecha de nacimiento. Todas las cuentas que administran el hogar (en el MVP, ambos adultos) quedan como representantes con todas las facultades hasta que cumpla 18 años. |
| Delegar un expediente de adulto | Su titular | El titular decide qué facultades entrega, con vencimiento opcional. Al crear el hogar, cada adulto recibe todas sobre el expediente del otro. |
| Otorgar facultades sobre un menor | Administración del hogar o quien tenga **Administrar permisos** | Cualquier facultad. El vencimiento nunca supera los 18 años. |
| Revocar | Quien puede otorgar | Efecto inmediato en la siguiente consulta. |
| Anular o corregir | Titular o representante con **Registrar** | El registro queda en `<tabla>_all` con fecha, cuenta, motivo y, si corrige, el ID del registro correcto. Deja de aparecer en listas, informes y exportaciones. |
| Consultar auditoría | Titular o quien tenga **Auditoría** | Muestra lecturas, creaciones, anulaciones, permisos y exportaciones del expediente. |
| Exportar | Titular o quien tenga **Informes y exportación** | Descarga un JSON con los registros vigentes y los metadatos de documentos, sin claves de almacenamiento. |

## Diseño de la anulación

La migración `091_households_and_voids.sql` renombra cada tabla clínica a `<tabla>_all`, le agrega `voided_at`, `voided_by`, `void_reason` y `replaced_by`, y crea una vista con el nombre original que excluye lo anulado. Así todas las consultas existentes ignoran lo anulado sin cambios. El respaldo lee `documents_all` para conservar también los originales anulados.

## Pruebas

`apps/api/test_households_db.py` recorre el ciclo completo con PostgreSQL. Se ejecuta con `SALUD_TEST_DSN` apuntando a una base desechable, y en la CI completa mediante `households.yml`.
