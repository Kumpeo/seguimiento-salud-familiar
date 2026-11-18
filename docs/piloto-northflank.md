# Piloto F0 en Northflank

El contenedor sirve React y FastAPI bajo la misma URL. Usar un proyecto independiente, dentro del plan gratuito y con datos ficticios. PostgreSQL se probará por separado.

1. Crear el proyecto `salud-familiar-piloto` si la cuota gratuita lo permite.
2. Crear un servicio combinado para este repositorio. Elegir el contexto raíz y la ruta `Dockerfile.pilot`.
3. Configurar el puerto HTTP 8000. Definir `SALUD_PILOT_HOSTS` con el dominio exacto asignado por Northflank, sin protocolo ni puerto. Usar un chequeo TCP para el arranque del contenedor.
4. Tras revisar la Puerta A, probar la URL HTTPS desde una conexión móvil. Pulsar **Comprobar conexión** y verificar **API disponible**. Confirmar que `/api/v1/health` responde `{"status":"ok","environment":"pilot"}`.
