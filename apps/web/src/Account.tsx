import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Session } from './session'

type Props = { session: Session; onChanged: (session: Session) => void; onUnauthorized: () => void }

async function call(session: Session, path: string, body?: unknown): Promise<Response> {
  return fetch(path, {
    method: 'POST', cache: 'no-store', redirect: 'error',
    headers: { Authorization: 'Bearer ' + session.token, ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(15000),
  })
}

async function detail(response: Response, fallback: string): Promise<string> {
  const body: unknown = await response.json().catch(() => null)
  return typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string'
    ? body.detail : fallback
}

export function Account({ session, onChanged, onUnauthorized }: Props) {
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [password, setPassword] = useState({ actual: '', nueva: '', repetida: '' })
  const [setup, setSetup] = useState<{ secreto: string; uri: string } | null>(null)
  const [code, setCode] = useState('')
  const [disable, setDisable] = useState({ clave: '', codigo: '' })

  async function run(action: () => Promise<Response>, ok: string, done: () => void, fallback: string) {
    setBusy(true)
    setStatus('')
    try {
      const response = await action()
      if (response.status === 401) { onUnauthorized(); return }
      if (!response.ok) { setStatus(await detail(response, fallback)); return }
      done()
      setStatus(ok)
    } catch {
      setStatus(fallback)
    } finally {
      setBusy(false)
    }
  }

  function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (password.nueva !== password.repetida) { setStatus('Las contraseñas nuevas no coinciden.'); return }
    void run(() => call(session, '/api/v1/sesion/clave', { actual: password.actual, nueva: password.nueva }),
      'Contraseña cambiada. Las otras sesiones abiertas se cerraron.',
      () => setPassword({ actual: '', nueva: '', repetida: '' }), 'No se pudo cambiar la contraseña.')
  }

  async function startTotp() {
    setBusy(true)
    setStatus('')
    try {
      const response = await call(session, '/api/v1/sesion/totp')
      if (response.status === 401) { onUnauthorized(); return }
      const body: unknown = await response.json()
      if (!response.ok || typeof body !== 'object' || body === null || !('secreto' in body) || !('uri' in body) ||
          typeof body.secreto !== 'string' || typeof body.uri !== 'string' || !body.uri.startsWith('otpauth://')) {
        throw new Error('respuesta')
      }
      setSetup({ secreto: body.secreto, uri: body.uri })
    } catch {
      setStatus('No se pudo preparar el código.')
    } finally {
      setBusy(false)
    }
  }

  function confirmTotp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void run(() => call(session, '/api/v1/sesion/totp/confirmar', { codigo: code }),
      'Código activado. Desde ahora se pedirá al entrar.',
      () => { setSetup(null); setCode(''); onChanged({ ...session, totp: true }) }, 'Código incorrecto.')
  }

  function disableTotp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void run(() => call(session, '/api/v1/sesion/totp/desactivar', disable),
      'Código desactivado.',
      () => { setDisable({ clave: '', codigo: '' }); onChanged({ ...session, totp: false }) },
      'Contraseña o código incorrectos.')
  }

  return (
    <section aria-labelledby="account-title">
      <h2 id="account-title">Mi cuenta</h2>
      <form onSubmit={changePassword}>
        <h3>Cambiar contraseña</h3>
        <label htmlFor="pw-actual">Contraseña actual</label>
        <input id="pw-actual" type="password" autoComplete="current-password" required disabled={busy}
          value={password.actual} onChange={event => setPassword({ ...password, actual: event.target.value })} />
        <label htmlFor="pw-nueva">Contraseña nueva (mínimo 12 caracteres)</label>
        <input id="pw-nueva" type="password" autoComplete="new-password" required minLength={12} maxLength={128}
          disabled={busy} value={password.nueva} onChange={event => setPassword({ ...password, nueva: event.target.value })} />
        <label htmlFor="pw-repetida">Repite la contraseña nueva</label>
        <input id="pw-repetida" type="password" autoComplete="new-password" required minLength={12} maxLength={128}
          disabled={busy} value={password.repetida} onChange={event => setPassword({ ...password, repetida: event.target.value })} />
        <button type="submit" disabled={busy}>Cambiar contraseña</button>
      </form>

      <h3>Código de verificación (opcional)</h3>
      {!session.totp && !setup && <>
        <p>Agrega un código de 6 dígitos de una app como Google Authenticator o Microsoft Authenticator.</p>
        <button type="button" disabled={busy} onClick={() => { void startTotp() }}>Activar código</button>
      </>}
      {!session.totp && setup && (
        <form onSubmit={confirmTotp}>
          <p>En el teléfono, <a href={setup.uri}>abre este enlace</a> o agrega una cuenta nueva en la app con esta clave:</p>
          <p className="record-id"><code>{setup.secreto.replace(/(.{4})/g, '$1 ').trim()}</code></p>
          <label htmlFor="totp-code">Código que muestra la app</label>
          <input id="totp-code" inputMode="numeric" autoComplete="one-time-code" required maxLength={7}
            disabled={busy} value={code} onChange={event => setCode(event.target.value)} />
          <button type="submit" disabled={busy}>Confirmar</button>
          <button type="button" disabled={busy} onClick={() => setSetup(null)}>Cancelar</button>
        </form>
      )}
      {session.totp && (
        <form onSubmit={disableTotp}>
          <p>El código está activo.</p>
          <label htmlFor="totp-off-pw">Contraseña</label>
          <input id="totp-off-pw" type="password" autoComplete="current-password" required disabled={busy}
            value={disable.clave} onChange={event => setDisable({ ...disable, clave: event.target.value })} />
          <label htmlFor="totp-off-code">Código actual</label>
          <input id="totp-off-code" inputMode="numeric" autoComplete="one-time-code" required maxLength={7}
            disabled={busy} value={disable.codigo} onChange={event => setDisable({ ...disable, codigo: event.target.value })} />
          <button type="submit" disabled={busy}>Desactivar código</button>
        </form>
      )}
      <p role="status">{status}</p>
    </section>
  )
}
