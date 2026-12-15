# Puerta B · evidencia para usar datos reales

La Puerta B se aprueba cuando la instalación real (en el computador de la casa, o en Oracle) cumple cada control de esta lista. La columna de automatización indica qué ya se prueba en la CI completa (etiqueta `ci-completa`). Lo que falta solo puede comprobarse en el servidor real.

**Estado:** pendiente de la instalación real. Para el computador de la casa, las rutas y comandos equivalentes están en [produccion-casa.md](produccion-casa.md).

| Aprobación | Responsable | Fecha |
|---|---|---|
| Puerta B | George | Pendiente |

## Controles

| Control | Casos | Evidencia automatizada | Comprobar en la VM |
|---|---|---|---|
| Aislamiento entre familias y expedientes | CP-01, CP-02, CP-05, CP-18 | `test_access_policy.py`, `test_households_db.py`, `identity.yml` (navegador con dos cuentas) | Con dos cuentas reales, una no ve los expedientes de la otra. |
| Sesión, MFA y revocación | CP-12, CP-13 | `identity.yml` (Keycloak real con TOTP), `test_households_db.py` (revocación inmediata) | Cada adulto inscribe TOTP. Cerrar sesión y cambiar de cuenta funciona. |
| Documentos: validación, cuarentena y descarga privada | CP-08, CP-09 | `documents.yml`, `clamav.yml`, `test_document_*.py` | Subir un PDF ficticio y descargarlo. Las firmas de ClamAV tienen menos de 7 días. |
| Auditoría sin contenido clínico | CP-15 | `resource-audit.yml`, `test_households_db.py` | La pantalla de auditoría muestra lecturas, cambios y exportaciones. |
| Informes PDF y exportación | CP-10, CP-13 | `test_observations_reports.py`, `test_households_db.py` | Generar un informe y una exportación de un expediente ficticio. |
| Respaldo cifrado y restauración | CP-14 | `synthetic-backup.yml` (módulo del piloto) | Ejecutar `respaldo.sh`, confirmar la copia en OCI y R2, y restaurar con `restaurar.sh` en una VM o carpeta nueva. |
| Exposición del servidor | Amenazas de la Puerta A | Ninguna | Ver la comprobación externa más abajo. |
| Acceso médico | CP-11 | `medical-shares.yml` | No aplica: desactivado por ADR-003. |

## Comprobación externa del servidor

Desde tu computador, con los nombres reales:

```bash
python -m infra.verificar_piloto_remoto --app https://SALUD_APP_HOST --issuer https://SALUD_ID_HOST/realms/salud-familiar
curl -sI https://SALUD_APP_HOST/ | grep -i -E "strict-transport|content-security|x-frame"
curl -s -o /dev/null -w "%{http_code}\n" https://SALUD_ID_HOST/admin/        # debe ser 404
nc -vz -w 3 IP 5432; nc -vz -w 3 IP 8081; nc -vz -w 3 IP 8080                 # todos deben fallar
```

El verificador comprueba la API, la base, el emisor de identidad y el rechazo sin sesión.

## Registro

Para cada control, anota la fecha, el SHA desplegado (`git rev-parse HEAD` en `/srv/salud/app`) y el resultado. No incluyas contraseñas, tokens ni datos personales. Cuando todo esté cumplido, completa la tabla de aprobación y empieza a importar los datos reales de a poco.
