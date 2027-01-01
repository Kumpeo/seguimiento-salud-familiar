import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Account } from './Account'
import { forget, login, LoginError, logout, restoreSession } from './session'
import { Household } from './Household'
import { moduleLabels, PatientModules } from './PatientModules'
import type { Module } from './PatientModules'
import type { Session } from './session'

type Encounter = {
  id: string
  occurred_at: string
  specialty: string | null
  practitioner: string | null
  notes: string | null
}

function isEncounter(item: unknown): item is Encounter {
  if (typeof item !== 'object' || item === null) return false
  const row = item as Record<string, unknown>
  return typeof row.id === 'string' &&
    typeof row.occurred_at === 'string' && Number.isFinite(Date.parse(row.occurred_at)) &&
    ['specialty', 'practitioner', 'notes'].every(key => row[key] === null || typeof row[key] === 'string')
}

const dates = new Intl.DateTimeFormat('es-CL', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Santiago',
})

export function EncounterHistory() {
  const [session, setSession] = useState<Session | null>(null)
  const [patient, setPatient] = useState('')
  const [activePatient, setActivePatient] = useState('')
  const [module, setModule] = useState<Module>('encuentros')
  const [rows, setRows] = useState<Encounter[]>([])
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [credentials, setCredentials] = useState({ user: '', password: '', code: '' })
  const [needsCode, setNeedsCode] = useState(false)
  const [showAccount, setShowAccount] = useState(false)

  useEffect(() => {
    let active = true
    restoreSession().then(result => {
      if (active && result) setSession(result)
    }).catch(() => undefined)
    return () => { active = false }
  }, [])

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setStatus('Ingresando…')
    try {
      const result = await login(credentials.user, credentials.password, credentials.code)
      setCredentials({ user: '', password: '', code: '' })
      setNeedsCode(false)
      setSession(result)
      setStatus('Hola, ' + result.name + '. Elige un expediente de tu hogar.')
    } catch (error) {
      if (error instanceof LoginError && error.needsCode) setNeedsCode(true)
      setStatus(error instanceof Error && error.message ? error.message : 'No se pudo iniciar sesión.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    if (!session) return
    const timer = window.setTimeout(() => {
      clearSession('Sesión vencida. Vuelve a ingresar.')
    }, Math.min(2 ** 31 - 1, Math.max(0, session.expiresAt - Date.now())))
    return () => window.clearTimeout(timer)
  }, [session])

  async function readHistory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await openRecord(patient.trim())
  }

  async function openRecord(id: string) {
    setPatient(id)
    if (!session || busy || !id) return
    setRows([])
    setActivePatient('')
    setBusy(true)
    setStatus('Consultando expediente…')
    try {
      if (Date.now() >= session.expiresAt) throw new Error('Sesión vencida')
      const response = await fetch('/api/v1/expedientes/' + encodeURIComponent(id) + '/encuentros?limit=100', {
        headers: { Authorization: 'Bearer ' + session.token },
        cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(10000),
      })
      if (response.status === 401) {
        clearSession('Sesión vencida. Vuelve a ingresar.')
        return
      }
      if (response.status === 404) {
        setStatus('Expediente no disponible para esta sesión.')
        return
      }
      if (!response.ok) throw new Error('Consulta no disponible')
      const body: unknown = await response.json()
      if (!Array.isArray(body) || !body.every(isEncounter)) throw new Error('Respuesta no válida')
      if (Date.now() >= session.expiresAt) return
      setRows(body)
      setActivePatient(id)
      setModule('encuentros')
      setStatus(body.length === 0 ? 'No hay encuentros registrados.' :
        body.length === 1 ? '1 encuentro registrado' : `${body.length} encuentros registrados`)
    } catch {
      setStatus('No se pudo consultar el expediente.')
    } finally {
      setBusy(false)
    }
  }

  function clearSession(message = 'Sesión cerrada.') {
    forget()
    setSession(null)
    setRows([])
    setPatient('')
    setActivePatient('')
    setShowAccount(false)
    setStatus(message)
  }

  function signOut() {
    void logout(session)
    clearSession()
  }

  return (
    <>
    <section aria-labelledby="history-title">
      <h2 id="history-title">{session ? 'Hola, ' + session.name : 'Ingresar'}</h2>
      {!session && (
        <form onSubmit={signIn}>
          <label htmlFor="login-user">Usuario</label>
          <input id="login-user" autoComplete="username" autoCapitalize="none" required maxLength={64}
            disabled={busy} value={credentials.user}
            onChange={event => setCredentials({ ...credentials, user: event.target.value })} />
          <label htmlFor="login-password">Contraseña</label>
          <input id="login-password" type="password" autoComplete="current-password" required maxLength={256}
            disabled={busy} value={credentials.password}
            onChange={event => setCredentials({ ...credentials, password: event.target.value })} />
          <label htmlFor="login-code">Código de verificación {needsCode ? '' : '(solo si lo activaste)'}</label>
          <input id="login-code" inputMode="numeric" autoComplete="one-time-code" maxLength={7}
            required={needsCode} disabled={busy} value={credentials.code}
            onChange={event => setCredentials({ ...credentials, code: event.target.value })} />
          <button type="submit" disabled={busy}>Ingresar</button>
        </form>
      )}
      {session && (
        <form onSubmit={readHistory}>
          <label htmlFor="patient-id">Identificador del expediente</label>
          <input id="patient-id" required maxLength={128} disabled={busy} value={patient} onChange={event => { setPatient(event.target.value); setActivePatient(''); setRows([]); setStatus('') }} />
          <button type="submit" disabled={busy || !patient.trim()}>Consultar encuentros</button>
          <button type="button" disabled={busy} aria-pressed={showAccount} onClick={() => setShowAccount(!showAccount)}>Mi cuenta</button>
          <button type="button" disabled={busy} onClick={signOut}>Cerrar sesión</button>
        </form>
      )}
      <p role="status">{status}</p>
      {session && module === 'encuentros' && rows.length > 0 && (
        <ol className="encounter-list">
          {rows.map(row => (
            <li key={row.id}>
              <time dateTime={row.occurred_at}>{dates.format(new Date(row.occurred_at))}</time>
              <h3>{row.specialty ?? 'Especialidad sin registro'}</h3>
              <p>Profesional: {row.practitioner ?? 'Sin registro'}</p>
              <p>Notas: {row.notes ?? 'Sin registro'}</p>
              <p className="record-id">ID: {row.id}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
    {session && showAccount && <Account session={session} onChanged={setSession} onUnauthorized={() => clearSession('Sesión vencida. Vuelve a ingresar.')} />}
    {session && <Household token={session.token} onOpen={id => { void openRecord(id) }} onUnauthorized={() => clearSession('Sesión vencida. Vuelve a ingresar.')} />}
    {session && activePatient && (
      <section aria-labelledby="modules-title" className="patient-workspace">
        <h2 id="modules-title">Expediente autorizado</h2>
        <p className="active-patient"><strong>Paciente activo:</strong> {activePatient}</p>
        <nav aria-label="Módulos del expediente" className="module-nav">
          {(Object.keys(moduleLabels) as Module[]).map(key => (
            <button type="button" key={key} aria-pressed={module === key} onClick={() => setModule(key)}>
              {moduleLabels[key]}
            </button>
          ))}
        </nav>
        <PatientModules key={activePatient + ':' + module} module={module}
          patient={activePatient} token={session.token} onUnauthorized={() => clearSession('Sesión vencida. Vuelve a ingresar.')} />
      </section>
    )}
    </>
  )
}
