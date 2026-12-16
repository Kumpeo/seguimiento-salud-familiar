# Puerta A · revisión para aprobación

Base: propuesta 0.3.1 y especificaciones 01–09. Las fases F0 a F6 y el OCR de V2 están construidos y probados solo con datos ficticios.

**Estado:** lista para aprobación. Las decisiones de alojamiento, identidad, CI y portal médico se tomaron el 15 de diciembre de 2026. Falta que George apruebe la arquitectura, la matriz y los controles de este documento.

| Aprobación | Responsable | Fecha |
|---|---|---|
| Puerta A | George | Pendiente |

## Matriz de permisos del piloto

| Recurso o acción | Adulto titular | Otro adulto | Representante de menor | Médico invitado | Operador |
|---|---|---|---|---|---|
| Leer historial | Propio | Delegación explícita con alcance | Representación vigente y alcance | No disponible en la puesta en marcha (ADR-003) | Denegado |
| Crear | Propio | Denegado en piloto | Representación vigente con facultad de edición | Denegado | Denegado |
| Corregir un registro | Propio, con versión anterior conservada y auditada | Denegado | Con facultad de edición, auditado | Denegado | Denegado |
| Anular un registro | Propio, como anulación auditada, sin borrado físico | Denegado | Con facultad de edición, como anulación auditada | Denegado | Denegado |
| Ver archivo original | Propio | Denegado por defecto | Alcance explícito | No disponible | Denegado |
| Generar informe PDF | Propio | Denegado | Si tiene facultad | Denegado. Recibe el PDF que entrega el titular | Denegado |
| Exportar el expediente completo | Propio | Denegado | Si tiene facultad | Denegado | Denegado |
| Compartir o revocar | Propio | Denegado | Sujeto a facultad y revisión | Denegado | Denegado |
| Consultar auditoría | Propio | Denegado | Si tiene facultad | Denegado | Metadatos operativos mínimos |
| Administrar hogar y cuentas | Adulto titular del hogar | Denegado | Denegado | Denegado | Alta inicial y recuperación de cuentas, auditadas |

El servidor aplica denegación por defecto y verifica hogar, paciente, recurso, alcance, vigencia y revocación en cada operación protegida. La pertenencia al mismo hogar no otorga acceso automático. Las cuentas y los expedientes tienen identidades separadas. El piloto contempla dos adultos y dos menores.

**Mayoría de edad.** Cuando un menor cumple 18 años, la representación vence ese día. El expediente queda sin titular activo hasta que la persona crea su cuenta y lo reclama. Los antiguos representantes solo conservan el acceso que la persona les delegue.

## Flujos y amenazas a comprobar

| Flujo | Riesgo | Control previsto y evidencia |
|---|---|---|
| Navegador → entrada HTTPS → API | Suplantación, abuso de sesión | MFA, sesiones revocables, CSRF, límites de intentos. Pruebas de revocación y CP-12/13. |
| Navegador → interfaz | Inyección de código (XSS) que use la sesión | React sin HTML sin escapar, Content-Security-Policy estricta y token solo en memoria. Revisión de encabezados en el servidor real. |
| API → PostgreSQL | Lectura cruzada, modificación de vínculos | Consultas acotadas por paciente, autorización por recurso y claves foráneas compuestas donde hay relaciones clínicas. CP-01/02/05/18. |
| API → almacén privado | Divulgación, archivos peligrosos | Validación por contenido (firma del archivo y PDF sin elementos activos), cuarentena, hash y descarga autenticada, sin almacenamiento público. Sin antivirus en el MVP: solo suben archivos los dos adultos del hogar. CP-08/09. |
| API → OCR | Exposición del texto extraído o texto erróneo guardado como válido | OCR local sin servicios externos. Vista previa sin guardar y confirmación humana con autor y fecha. |
| API → auditoría | Repudio o exposición en registros | Auditoría de accesos con actor, recurso, acción y resultado, sin contenido clínico. CP-15. |
| API → informe | Divulgación y atribución incorrecta | PDF privado con procedencia y campos ausentes identificados. CP-10/13. |
| Usuario → login | Adivinar contraseñas o robar la sesión | Contraseñas argon2 de 12+ caracteres, bloqueo de 15 min tras 10 fallos, sesión de 12 h guardada solo como hash, código TOTP opcional y app accesible solo dentro de Tailscale. |
| Código → dependencias | Paquete vulnerable o malicioso | Versiones fijadas (`requirements.txt`, `package-lock.json`, `npm ci`) y avisos automáticos de dependencias. |
| Servidor → Internet | Intrusión en el servidor | Ningún puerto abierto hacia internet (Tailscale sale hacia afuera), SSH solo desde la red de la casa, firewall, disco cifrado con LUKS y actualizaciones automáticas de seguridad. |
| Datos y archivos → copia externa | Pérdida, alteración, exposición | Cifrado antes de copiar, separación de claves y restauración con verificación de integridad. CP-14. |

## Decisiones para el piloto

| Decisión | Resolución | Pendiente |
|---|---|---|
| ADR-001 Alojamiento | **Decidido (16-dic-2026).** MacBook Air 2017 de la casa con Ubuntu Server 24.04, disco cifrado (LUKS), Docker Compose y Tailscale privado (HTTPS `*.ts.net`, sin puertos abiertos). Oracle quedó sin capacidad gratuita; se retiraron sus archivos. | Comprobar en el equipo real el arranque tras un corte de luz y la mudanza desde los respaldos. |
| ADR-002 Capacidad | Calcular espacio de originales, crecimiento y copias versionadas a partir del inventario. El MacBook tiene 128 o 256 GB de disco. | Estimar cantidad, tamaño total y formatos. |
| ADR-003 Portal médico | **Decidido.** Solo PDF manual en la puesta en marcha. El módulo F5 se mantiene desactivado. | Evaluar su activación después del piloto. |
| ADR-004 Invitaciones y recuperación | **Decidido.** Sin correo: el operador fija una contraseña nueva o quita el código con `apps.api.cuentas`. Sin invitaciones médicas por ahora (ADR-003). | Ninguno para el MVP. |
| ADR-005 Identidad | **Decidido (16-dic-2026).** Login propio de la app (usuario, contraseña argon2, sesión de 12 h y TOTP opcional). Reemplaza a Keycloak, que consumía ~1 GB de RAM para dos usuarios. | Validar en los teléfonos de la familia. |
| ADR-006 a 008 Archivos y nube | **Decidido (16-dic-2026).** Disco cifrado como almacén principal. Copia legible de cada documento en `OneDrive personal/Salud Familiar/<Paciente>/` y respaldo diario cifrado con age en `Salud Familiar/_respaldos` (30 días). Nunca en cuentas institucionales. | Ensayar la restauración antes de cargar datos reales. |
| ADR-009 Representación | Crear permisos explícitos, revocables y revisables, con vencimiento a la mayoría de edad. | Validar la transición con un caso de prueba. |
| ADR-010 Compartición | Invitaciones nominales, autenticadas, limitadas y revocables. Postergada por ADR-003. | Ninguno para la puesta en marcha. |
| ADR-011 Integración continua | **Decidido.** Repositorio privado con CI en dos niveles: rápido en cada PR y completo con la etiqueta `ci-completa` o cada semana. | Confirmar el consumo mensual de minutos. |

Para cerrar la Puerta A se requiere aprobar la arquitectura, la matriz y los controles mínimos de este documento. La Puerta B requiere evidencia de restauración en el servidor y resultados de CP-01 a CP-18 antes de importar datos reales.
