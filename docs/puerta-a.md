# Puerta A · revisión para aprobación

Base: propuesta 0.3.1 y especificaciones 01–09. El entorno F0 es local y admite exclusivamente pruebas sintéticas. Estado de la revisión: pendiente.

## Matriz de permisos del piloto

| Recurso o acción | Adulto titular | Otro adulto | Representante de menor | Médico invitado | Operador |
|---|---|---|---|---|---|
| Leer historial | Propio | Delegación explícita con alcance | Representación vigente y alcance | Lectura nominal de subconjunto con vencimiento, en fase posterior | Denegado |
| Crear o editar | Propio | Denegado en piloto | Representación vigente con facultad de edición | Denegado | Denegado |
| Ver archivo original | Propio | Denegado por defecto | Alcance explícito | Alcance explícito si se habilita | Denegado |
| Generar informe PDF | Propio | Denegado | Si tiene facultad | Denegado por defecto | Denegado |
| Compartir o revocar | Propio | Denegado | Sujeto a facultad y revisión | Denegado | Denegado |
| Consultar auditoría | Propio | Denegado | Si tiene facultad | Denegado | Metadatos operativos mínimos |

El servidor aplica denegación por defecto y verifica hogar, paciente, recurso, alcance, vigencia y revocación en cada operación protegida. La pertenencia al mismo hogar no otorga acceso automático. Las cuentas y los expedientes tienen identidades separadas. El piloto contempla dos adultos y dos menores.

## Flujos y amenazas a comprobar

| Flujo | Riesgo | Control previsto y evidencia |
|---|---|---|
| Navegador → entrada HTTPS → API | Suplantación, abuso de sesión | MFA, sesiones revocables, CSRF, límites de intentos. Pruebas de revocación y CP-12/13. |
| API → PostgreSQL | Lectura cruzada, modificación de vínculos | Consultas acotadas por paciente, autorización por recurso y claves foráneas compuestas donde hay relaciones clínicas. CP-01/02/05/18. |
| API → almacén privado | Divulgación, archivos peligrosos | Validación, cuarentena, hash y descarga autenticada, sin almacenamiento público. CP-08/09. |
| API → auditoría | Repudio o exposición en registros | Auditoría de accesos con actor, recurso, acción y resultado, sin contenido clínico. CP-15. |
| API → informe | Divulgación y atribución incorrecta | PDF privado con procedencia y campos ausentes identificados. CP-10/13. |
| Invitación → profesional | Elevación o acceso residual | Autenticación nominal, alcance de solo lectura, vencimiento y revocación inmediata. CP-11. |
| Datos y archivos → copia externa | Pérdida, alteración, exposición | Cifrado antes de copiar, separación de claves y restauración con verificación de integridad. CP-14. |

## Decisiones para el piloto

| Decisión | Propuesta para revisar | Pendiente |
|---|---|---|
| ADR-001 Alojamiento | Para acceso remoto sin VPN, evaluar VPS y servidor doméstico detrás de proxy HTTPS, sin puerto público de PostgreSQL. | Confirmar si hay equipo disponible 24/7 o presupuesto para VPS. Comparar conectividad entrante, disponibilidad, mantenimiento, respaldos y costo. |
| ADR-002 Capacidad | Calcular espacio de originales, crecimiento y copias versionadas a partir del inventario. | Estimar cantidad, tamaño total y formatos. |
| ADR-003 Portal médico | PDF manual primero. Validar el flujo nominal y la revocación antes de activar el acceso en línea. | Decidir si se activa al concluir el piloto o en un hito posterior. |
| ADR-004 Invitaciones y recuperación | Separar recuperación de adultos del intercambio médico. Evaluar activación nominal manual para el piloto y correo transaccional si se requiere. | Elegir canal antes de construir invitaciones. |
| ADR-005 Identidad | Evaluar OIDC con MFA y validar expiración, revocación y recuperación con los dispositivos familiares. | Probar integración real y seleccionar proveedor. |
| ADR-006 a 008 Archivos y nube | Volumen privado cifrado como almacén principal. Importación manual desde OneDrive, con iCloud/OneDrive evaluados como posibles destinos de copias cifradas. | Verificar integridad y restauración antes de conectar nubes. |
| ADR-009 Representación | Crear permisos explícitos, revocables y revisables. | Validar condiciones para menores y transición al cambiar la representación. |
| ADR-010 Compartición | Invitaciones nominales, autenticadas, limitadas y revocables. | Validar permisos de acceso y expiración antes de activar el portal. |

Para cerrar la Puerta A se requiere aprobar la arquitectura y los controles mínimos, resolver alojamiento e identidad y revisar la matriz. La Puerta B requiere evidencia de restauración y resultados de seguridad antes de importar datos reales.
