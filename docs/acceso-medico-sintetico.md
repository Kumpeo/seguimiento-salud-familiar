# Acceso médico nominal condicionado (F5)

> **Oculto en el MVP.** Sus rutas no se publican. Dependía del correo verificado de Keycloak, que el MVP ya no usa; para activarlo habrá que ligar la invitación a una cuenta propia de la app.

Trazabilidad: RF-13, US-05, SG-02/03 y CP-11.
El módulo `medical_shares.py` ofrece una API opcional de invitaciones pendientes,
activación por identidad OIDC nominal y correo verificado, lectura de un
subconjunto explícito de encuentros y revocación. No envía correos ni crea cuentas.

El piloto puede incluir el router al disponer de un emisor de identidad
sintético configurado. Debe pasar el TokenVerifier existente como autenticador,
lookup_record acotado al expediente, y verifier.verified_recipient como
verificador nominal. No registrar el router automáticamente en el despliegue:
mantenerlo condicionado a una configuración explícita del entorno sintético.
No habilitar cuentas médicas reales ni publicar un enlace de invitación.

Rutas del incremento:
- POST /api/v1/expedientes/{patient_id}/shares (permiso SHARE)
- POST /api/v1/expedientes/{patient_id}/shares/{share_id}/revoke (permiso SHARE)
- POST /api/v1/shares/{share_id}/activate (correo verificado por el proveedor)
- GET /api/v1/shares/{share_id}/encounters (sujeto activado, vigente, no revocado)

El cuerpo de creación recibe recipient_email, expires_at y encounter_ids.
Cada encuentro debe pertenecer al expediente; la selección no concede acceso
a otros recursos. La revocación se aplica en toda consulta posterior a su
confirmación. Auditoría separada registra actor, acción, recurso, resultado y
momento, sin correo ni notas clínicas.

CI prueba el flujo con identidades ficticias y PostgreSQL aislado. Pendientes:
integración real con el proveedor de identidad, selección en la interfaz, el
alcance explícito de informes PDF y decisión sobre canal de invitación nominal
antes de la habilitación de accesos externos. El alcance de este incremento
se limita a la lectura de encuentros seleccionados, sin original documental
ni permiso para generar informes.
