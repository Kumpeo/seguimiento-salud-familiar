# Piloto F0 en Render y Neon

Render sirve React y FastAPI bajo la misma URL por HTTPS. Neon aloja PostgreSQL en Oregon para las pruebas sintéticas. El proyecto de Northflank separado quedó descartado por el límite de proyectos gratuitos del equipo.

## Configuración del servicio

| Parámetro | Valor |
|---|---|
| Repositorio | `Kumpeo/seguimiento-salud-familiar` |
| Rama | `piloto-northflank` |
| Dockerfile | `./Dockerfile.pilot`, contexto en la raíz |
| Región de Render | Oregon |
| Región de Neon | AWS US West 2 (Oregon) |
| Plan | Gratuito en ambos servicios |
| Despliegues | Manuales, después de verificar GitHub Actions |
| Host autorizado | `SALUD_PILOT_HOSTS=seguimiento-salud-familiar.onrender.com` |
| Base de datos | `SALUD_PILOT_DATABASE_URL`, configurada como secreto en Render, con TLS |

## Comprobaciones

- [Interfaz HTTPS](https://seguimiento-salud-familiar.onrender.com/). El botón **Comprobar conexión** comprueba la API.
- [Salud del servicio](https://seguimiento-salud-familiar.onrender.com/api/v1/health). Comprobación de arranque usada por Render.
- [Conexión PostgreSQL](https://seguimiento-salud-familiar.onrender.com/api/v1/ready). Consulta `SELECT 1`; devuelve `{"status":"ok"}` cuando la base configurada responde.
- [Prueba del contenedor](https://github.com/Kumpeo/seguimiento-salud-familiar/actions/runs/44217235915). GitHub Actions verifica con PostgreSQL temporal, separado del piloto de Neon.

## Operación

Cambiar el secreto desde Environment de Render, desplegar y comprobar que el servicio esté Live antes de consultar el endpoint de PostgreSQL. Registrar solo el resultado, sin copiar credenciales a Git ni a las evidencias.

Alcance F0: demostración técnica con datos ficticios. La incorporación de datos reales requiere aprobación de la Puerta B.
