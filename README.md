# Seguimiento de Salud Familiar

Aplicación para registrar y consultar el historial de salud de una familia: encuentros médicos, documentos, exámenes, medicación, mediciones e informes PDF. Cada expediente tiene permisos propios y todo acceso queda auditado.

**Estado:** MVP liviano listo para instalar en el MacBook Air 2017 de la casa con Ubuntu Server, por ahora con datos ficticios. Lo usan dos adultos que ingresan la información de los cuatro integrantes del hogar. El uso de datos reales requiere aprobar la [Puerta A](docs/puerta-a.md) y la [Puerta B](docs/puerta-b.md).

**Cómo funciona:** React + FastAPI + PostgreSQL en Docker Compose. Login propio con contraseña y código opcional. Acceso solo por Tailscale (HTTPS, sin abrir puertos). Cada documento queda guardado en el servidor y con una copia legible en OneDrive; además hay un respaldo diario cifrado en OneDrive. Se instala en el teléfono como app (PWA). Usa unos 0,5 GB de RAM y cuesta $0.

## Guías

- [Servidor en el MacBook Air 2017](docs/servidor-macbook.md). Ubuntu con disco cifrado, Tailscale, OneDrive, cuentas del hogar, operación y restauración.
- [Hogar, permisos, anulación y exportación](docs/hogar-y-permisos.md). Alta del hogar, cuentas y reglas de cada permiso.
- [Documentos y OCR](docs/documentos.md). Validación por contenido, copia legible en OneDrive y OCR con revisión humana.
- [Piloto en línea en Render y Neon](docs/piloto-render-neon.md). Demostración con datos ficticios en internet, un solo servicio gratuito.
- [Desarrollo local](docs/desarrollo-local.md). Levantar la app y correr las pruebas en un computador de desarrollo.
- [Revisión de arquitectura y permisos](docs/puerta-a.md). Matriz de permisos, amenazas y decisiones (ADR).
- [Puerta B](docs/puerta-b.md). Controles y evidencia para empezar a usar datos reales.
- [Acceso médico nominal](docs/acceso-medico-sintetico.md). Oculto en el MVP.

## Pruebas

```bash
python -m ruff check apps/api
SALUD_TEST_DSN=<base desechable> python -m pytest -q apps/api
npm --prefix apps/web ci && npm --prefix apps/web run build
```

### Integración continua

GitHub Actions tiene dos niveles para no superar la cuota gratuita de un repositorio privado:

- **Rápido.** Lint, pruebas unitarias y build web en cada PR y en cada push a `main`. También se revisan los enlaces de la documentación y el OCR cuando cambian esos archivos.
- **Completo.** Pruebas con PostgreSQL y el ensayo de punta a punta en navegador sobre la imagen Docker (`pilot.yml`). Se ejecuta al poner la etiqueta `ci-completa` en un PR, a mano desde la pestaña Actions y cada lunes sobre `main`.

Dependabot avisa cada semana de versiones nuevas de Python, npm, Docker y Actions.

## Fases

- **F0.** Preparación local, contrato de salud, pruebas, CI inicial y revisión de permisos, amenazas e infraestructura.
- **F1.** Identidad y MFA, expedientes separados, representación y auditoría.
- **F2 a F4.** Encuentros, archivos privados, cronología, exámenes, prescripción y uso declarado, mediciones e informes PDF.
- **F5 y F6.** Acceso médico condicionado, respaldo, restauración y verificación de seguridad.
- **V2.** OCR e IA con revisión humana, y grabación y transcripción consentidas.
- **MVP liviano (dic-2026).** Login propio en vez de Keycloak, validación de archivos por contenido en vez de antivirus, copia legible en OneDrive y servidor en el MacBook de la casa.

## Glosario

| Término | Significado |
|---|---|
| F0 a F6, V2 | Fases de desarrollo. V2 agrupa las funciones posteriores al piloto. |
| Puerta A | Aprobación de la arquitectura, los permisos y los controles mínimos. |
| Puerta B | Aprobación para usar datos reales, con evidencia de restauración y de pruebas de seguridad. |
| ADR | Registro de una decisión de arquitectura, numerado en `docs/puerta-a.md`. |
| RF, RNF | Requisito funcional y requisito no funcional de la especificación. |
| US | Historia de usuario. |
| SG | Requisito de seguridad. |
| CP | Caso de prueba de seguridad (CP-01 a CP-18). |
| Expediente | Registro de salud de una persona, separado de su cuenta de acceso. |
| Datos sintéticos o ficticios | Datos inventados para pruebas. Hasta aprobar la Puerta B no se cargan datos reales. |
| MVP liviano | Versión mínima para dos adultos en un servidor de la casa (especificación v1.1). |
