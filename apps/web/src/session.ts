// Sesión propia del MVP: usuario, contraseña y código opcional contra /api/v1/sesion.
// El token se guarda en este navegador hasta que vence (12 horas) o se cierra la sesión.

export type Session = { token: string; expiresAt: number; name: string; user: string; totp: boolean }

const storageKey = 'salud-sesion'

export class LoginError extends Error {
  constructor(message: string, readonly needsCode = false) {
    super(message)
  }
}

function parseSession(body: unknown, token: string): Session | null {
  if (typeof body !== 'object' || body === null) return null
  const row = body as Record<string, unknown>
  const expiresAt = typeof row.expira_en === 'string' ? Date.parse(row.expira_en) : NaN
  if (!Number.isFinite(expiresAt) || typeof row.nombre !== 'string' ||
      typeof row.usuario !== 'string' || typeof row.totp !== 'boolean' || !token) return null
  return { token, expiresAt, name: row.nombre, user: row.usuario, totp: row.totp }
}

function remember(session: Session | null) {
  try {
    if (session) localStorage.setItem(storageKey, JSON.stringify({ token: session.token }))
    else localStorage.removeItem(storageKey)
  } catch {
    // Sin almacenamiento (modo privado): la sesión dura mientras la pestaña esté abierta.
  }
}

export async function login(user: string, password: string, code: string): Promise<Session> {
  const response = await fetch('/api/v1/sesion', {
    method: 'POST', cache: 'no-store', redirect: 'error',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ usuario: user, clave: password, ...(code.trim() ? { codigo: code.trim() } : {}) }),
    signal: AbortSignal.timeout(15000),
  })
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string'
      ? body.detail : 'No se pudo iniciar sesión.'
    throw new LoginError(detail, detail === 'Falta el código de verificación')
  }
  const token = typeof body === 'object' && body !== null && 'token' in body && typeof body.token === 'string'
    ? body.token : ''
  const session = parseSession(body, token)
  if (!session) throw new LoginError('Respuesta de sesión no válida.')
  remember(session)
  return session
}

export async function restoreSession(): Promise<Session | null> {
  let token = ''
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(storageKey) ?? 'null')
    if (typeof saved === 'object' && saved !== null && 'token' in saved && typeof saved.token === 'string') {
      token = saved.token
    }
  } catch {
    return null
  }
  if (!token) return null
  const response = await fetch('/api/v1/sesion', {
    headers: { Authorization: 'Bearer ' + token }, cache: 'no-store', redirect: 'error',
    signal: AbortSignal.timeout(10000),
  }).catch(() => null)
  if (!response) return null
  if (!response.ok) {
    if (response.status === 401) remember(null)
    return null
  }
  return parseSession(await response.json().catch(() => null), token)
}

export async function logout(session: Session | null) {
  remember(null)
  if (!session) return
  await fetch('/api/v1/sesion', {
    method: 'DELETE', headers: { Authorization: 'Bearer ' + session.token },
    cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10000),
  }).catch(() => undefined)
}

export function forget() {
  remember(null)
}
