# Puerta B · evidencia para usar datos reales

La Puerta B se aprueba cuando la instalación real en el MacBook cumple cada control de esta lista. La columna de automatización indica qué ya se prueba en la CI completa (etiqueta `ci-completa`). Lo que falta solo puede comprobarse en el servidor real.

**Estado:** pendiente de la instalación real. La guía es [servidor-macbook.md](servidor-macbook.md).

| Aprobación | Responsable | Fecha |
|---|---|---|
| Puerta B | George | Pendiente |

## Controles

| Control | Casos | Evidencia automatizada | Comprobar en el servidor |
|---|---|---|---|
| Aislamiento entre familias y expedientes | CP-01, CP-02, CP-05, CP-18 | `test_access_policy.py`, `test_households_db.py`, `pilot.yml` (navegador con dos cuentas) | Con dos cuentas reales, una no ve los expedientes de la otra. |
| Sesión, código y revocación | CP-12, CP-13 | `test_accounts_db.py` (bloqueo, vencimiento, TOTP), `pilot.yml` (navegador), `test_households_db.py` (revocación inmediata) | Cada adulto entra desde su teléfono; quien quiera activa el código. Cerrar sesión funciona. |
| Documentos: validación, cuarentena y descarga privada | CP-08, CP-09 | `documents.yml`, `test_document_*.py`, `pilot.yml` | Subir un PDF ficticio, descargarlo y verlo en OneDrive. |
| Auditoría sin contenido clínico | CP-15 | `resource-audit.yml`, `test_households_db.py` | La pantalla de auditoría muestra lecturas, cambios y exportaciones. |
| Informes PDF y exportación | CP-10, CP-13 | `test_observations_reports.py`, `test_households_db.py` | Generar un informe y una exportación de un expediente ficticio. |
| Respaldo cifrado y restauración | CP-14 | Ensayo manual del 16-dic-2026 (respaldo, copia y restauración) | Ver `OK` en `ULTIMO-RESULTADO.txt`, el paquete en OneDrive, y restaurar con el perfil `restaurar` en otro proyecto (`-p salud-prueba`). |
| Exposición del servidor | Amenazas de la Puerta A | Ninguna | Ver la comprobación externa más abajo. |
| Acceso médico | CP-11 | `medical-shares.yml` | No aplica: desactivado por ADR-003. |

## Comprobación externa del servidor

Desde un computador con Tailscale:

```bash
curl -s https://salud.<tailnet>.ts.net/api/v1/ready                       # {"status":"ok"}
curl -sI https://salud.<tailnet>.ts.net/ | grep -i -E "strict-transport|content-security|x-frame"
curl -s -o /dev/null -w "%{http_code}\n" https://salud.<tailnet>.ts.net/api/v1/hogar   # 401
```

Desde un teléfono **sin** Tailscale (datos móviles), la dirección no debe abrir. Desde otro computador de la casa, `nc -vz -w 3 salud-mac.local 5432` y `nc -vz -w 3 salud-mac.local 8000` deben fallar.

## Registro

Para cada control, anota la fecha, el SHA desplegado (`git rev-parse HEAD` en `/srv/salud/app`) y el resultado. No incluyas contraseñas, tokens ni datos personales. Cuando todo esté cumplido, completa la tabla de aprobación y empieza a importar los datos reales de a poco.
