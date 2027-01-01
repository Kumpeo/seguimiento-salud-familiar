// Ensayo de punta a punta contra la app real (API + PostgreSQL + web compilada).
// Requiere un hogar creado con `python -m apps.api.cuentas hogar` (o setup_household) con:
//   ana / "clave de ensayo uno"  y  beto / "clave de ensayo dos"
// Uso: SALUD_URL=http://127.0.0.1:8000 SALUD_ESPEJO=/ruta/espejo node apps/web/e2e/ensayo.mjs
import { createHmac } from 'node:crypto'
import { readdirSync } from 'node:fs'
import { join } from 'node:path'
import { createRequire } from 'node:module'

// require (y no import) para encontrar también una instalación global de Playwright.
const { chromium } = createRequire(import.meta.url)('playwright')

const base = process.env.SALUD_URL ?? 'http://127.0.0.1:8000'
const mirror = process.env.SALUD_ESPEJO ?? ''
const passwords = { ana: 'clave de ensayo uno', beto: 'clave de ensayo dos' }

function check(condition, message) {
  if (!condition) throw new Error('Falló: ' + message)
  console.log('ok -', message)
}

function totp(secret, offset = 0) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  let bits = ''
  for (const char of secret.replace(/\s/g, '')) bits += alphabet.indexOf(char).toString(2).padStart(5, '0')
  const key = Buffer.from(bits.match(/.{8}/g).map(byte => parseInt(byte, 2)))
  const step = Buffer.alloc(8)
  step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + offset))
  const mac = createHmac('sha1', key).update(step).digest()
  const start = mac[mac.length - 1] & 0x0f
  return String((mac.readUInt32BE(start) & 0x7fffffff) % 1000000).padStart(6, '0')
}

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
const errors = []
page.on('pageerror', error => errors.push(error.message))

async function login(user, code = '') {
  await page.getByLabel('Usuario').fill(user)
  await page.getByLabel('Contraseña', { exact: true }).fill(passwords[user])
  if (code) await page.getByLabel(/Código de verificación/).fill(code)
  await page.getByRole('button', { name: 'Ingresar' }).click()
}

await page.goto(base + '/')
check(await page.title() === 'Salud Familiar', 'la portada carga')
const manifest = await (await page.request.get(base + '/manifest.webmanifest')).json()
check(manifest.display === 'standalone', 'manifiesto PWA disponible')
check((await page.request.get(base + '/sw.js')).ok(), 'service worker disponible')

await login('ana', '')
await page.getByLabel('Contraseña', { exact: true }).waitFor({ state: 'detached' })
check(await page.getByRole('heading', { name: 'Hola, Ana Ensayo' }).isVisible(), 'Ana inicia sesión')
const household = page.getByRole('region', { name: 'Mi hogar' })
await household.getByText('Beto Ensayo').first().waitFor()
check(true, 'Ana ve el expediente de Beto')

// Hijo nuevo desde la web.
await household.getByLabel('Nombre de la persona').fill('Hija Ensayo')
await household.getByLabel('Identificador (minúsculas, números y guiones)').fill('hija-ensayo')
await household.getByLabel('Tipo').selectOption({ label: 'Menor de edad' })
await household.getByLabel('Fecha de nacimiento').fill('2016-04-10')
await household.getByRole('button', { name: 'Crear', exact: true }).click()
await household.getByText('Hija Ensayo').first().waitFor()
check(true, 'Ana crea el expediente de su hija')

// Abrir el expediente de la hija y registrar una visita.
await page.getByLabel('Identificador del expediente').fill('hija-ensayo')
await page.getByRole('button', { name: 'Consultar encuentros' }).click()
const workspace = page.getByRole('region', { name: 'Expediente autorizado' })
await workspace.waitFor()
const visit = workspace.getByRole('region', { name: 'Nuevo encuentro' })
await visit.getByLabel('Fecha y hora del encuentro').fill('2026-12-01T10:30')
await visit.getByLabel('Especialidad').fill('Pediatría')
await visit.getByRole('button', { name: 'Guardar registro' }).click()
await visit.getByRole('status').filter({ hasText: 'Registro guardado.' }).waitFor()
check(true, 'Ana registra una visita a pediatría')

// Alergia en el módulo de antecedentes.
await workspace.getByRole('button', { name: 'Alergias y vacunas', exact: true }).click()
const allergies = workspace.getByRole('region', { name: 'Alergias', exact: true })
await allergies.getByLabel(/Sustancia o alérgeno/).fill('Penicilina')
await allergies.getByLabel('Gravedad').selectOption('grave')
await allergies.getByRole('button', { name: 'Guardar registro' }).click()
await allergies.getByRole('status').filter({ hasText: 'Registro guardado.' }).waitFor()
check(await allergies.getByText('Penicilina').first().isVisible(), 'Ana registra una alergia')

// Documento con descripción con tildes: queda la copia legible para OneDrive.
await workspace.getByRole('button', { name: 'Documentos', exact: true }).click()
const docs = workspace.getByRole('region', { name: 'Documentos', exact: true })
await docs.getByLabel(/Archivo \(PDF/).setInputFiles({
  name: 'informe.pdf', mimeType: 'application/pdf',
  buffer: Buffer.from('%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n'),
})
await docs.getByLabel(/Descripción/).fill('Pediatría - control sano')
await docs.getByLabel('Fecha original (opcional)').fill('2026-12-01')
await docs.getByRole('button', { name: 'Cargar documento' }).click()
await docs.getByRole('status').filter({ hasText: 'Documento registrado.' }).waitFor()
check(true, 'Ana sube un PDF')
await docs.getByLabel(/Archivo \(PDF/).setInputFiles({
  name: 'falso.pdf', mimeType: 'application/pdf', buffer: Buffer.from('<html>no soy un pdf</html>'),
})
await docs.getByRole('button', { name: 'Cargar documento' }).click()
await docs.getByRole('status').filter({ hasNotText: 'Enviando' }).waitFor()
check(!(await docs.getByRole('status').textContent()).includes('registrado'), 'un archivo falso se rechaza')
if (mirror) {
  const files = readdirSync(join(mirror, 'Hija Ensayo'))
  check(files.length === 1 && /^2026-12-01 Pediatría - control sano \[[0-9a-f]{8}\]\.pdf$/.test(files[0]),
    'copia legible: Hija Ensayo/' + files[0])
}

// Código de verificación opcional.
await page.getByRole('button', { name: 'Mi cuenta' }).click()
const account = page.getByRole('region', { name: 'Mi cuenta' })
await account.getByRole('button', { name: 'Activar código' }).click()
const secret = (await account.locator('code').textContent()).replace(/\s/g, '')
await account.getByLabel('Código que muestra la app').fill(totp(secret))
await account.getByRole('button', { name: 'Confirmar' }).click()
await account.getByText('Código activado').waitFor()
check(true, 'Ana activa el código de verificación')
await page.getByRole('button', { name: 'Cerrar sesión' }).click()

await login('ana')
await page.getByText('Falta el código de verificación').waitFor()
check(true, 'sin código no entra')
// El código usado al activar no se acepta otra vez: se usa el del paso siguiente.
await new Promise(resolve => setTimeout(resolve, 30000 - (Date.now() % 30000) + 200))
await login('ana', totp(secret))
await page.getByRole('heading', { name: 'Hola, Ana Ensayo' }).waitFor()
check(true, 'con código entra')
await page.reload()
await page.getByRole('heading', { name: 'Hola, Ana Ensayo' }).waitFor()
check(true, 'la sesión se mantiene al recargar')
await page.getByRole('button', { name: 'Cerrar sesión' }).click()

// Beto también puede ingresar datos en el expediente de la hija.
await login('beto')
await page.getByRole('heading', { name: 'Hola, Beto Ensayo' }).waitFor()
await page.getByLabel('Identificador del expediente').fill('hija-ensayo')
await page.getByRole('button', { name: 'Consultar encuentros' }).click()
await page.getByText('Pediatría').first().waitFor()
check(true, 'Beto ve la visita registrada por Ana')
check(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'sin desborde horizontal en el teléfono')

// Bloqueo tras 10 intentos fallidos.
await page.getByRole('button', { name: 'Cerrar sesión' }).click()
for (let attempt = 0; attempt < 10; attempt++) {
  const response = await page.request.post(base + '/api/v1/sesion', { data: { usuario: 'beto', clave: 'equivocada' } })
  check(response.status() === 401, 'intento fallido ' + (attempt + 1))
}
const locked = await page.request.post(base + '/api/v1/sesion', { data: { usuario: 'beto', clave: passwords.beto } })
check(locked.status() === 429, 'la cuenta se bloquea 15 minutos')

check(errors.length === 0, 'sin errores de JavaScript' + (errors.length ? ': ' + errors.join('; ') : ''))
await browser.close()
console.log('Ensayo completo.')
