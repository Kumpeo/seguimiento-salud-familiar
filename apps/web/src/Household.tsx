import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'

type Member = { oidc_subject: string; display_name: string | null; role: string }
type RecordView = {
  id: string; display_name: string | null; is_minor: boolean; owner_subject: string | null
  birth_date: string | null; permissions: string[]; manageable: boolean
}
type Grant = {
  record_id: string; account_subject: string; scope: string
  starts_at: string; expires_at: string; revoked: boolean
}
type HouseholdView = {
  family_id: string; me: string; role: string; members: Member[]; records: RecordView[]; grants: Grant[]
}
type Props = { token: string; onOpen: (recordId: string) => void; onUnauthorized: () => void }

const scopeLabels: Record<string, string> = {
  read: 'Leer', write: 'Registrar', document: 'Originales', report: 'Informes y exportación',
  share: 'Administrar permisos', audit: 'Auditoría',
}
const dates = new Intl.DateTimeFormat('es-CL', { dateStyle: 'medium', timeZone: 'America/Santiago' })

function isHousehold(value: unknown): value is HouseholdView {
  if (typeof value !== 'object' || value === null) return false
  const row = value as Record<string, unknown>
  return typeof row.family_id === 'string' && typeof row.role === 'string' &&
    Array.isArray(row.members) && Array.isArray(row.records) && Array.isArray(row.grants)
}

function statusText(status: number) {
  if (status === 401) return 'Sesión no disponible. Vuelve a ingresar.'
  if (status === 403) return 'Tu cuenta no tiene permiso para esta acción.'
  if (status === 404) return 'No se encontró el hogar o el expediente para esta cuenta.'
  if (status === 409) return 'Ya existe una cuenta o expediente con esos datos.'
  if (status === 422) return 'Revisa los campos enviados.'
  return 'No se pudo completar la solicitud.'
}

export function Household({ token, onOpen, onUnauthorized }: Props) {
  const [view, setView] = useState<HouseholdView | null>(null)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [member, setMember] = useState({ oidc_subject: '', display_name: '', role: 'member' })
  const [record, setRecord] = useState({ id: '', display_name: '', kind: 'adulto', owner_subject: '', birth_date: '' })
  const [grant, setGrant] = useState({ record_id: '', account_subject: '', scopes: ['read'] as string[], expires_at: '' })

  const unauthorized = useRef(onUnauthorized)
  useEffect(() => { unauthorized.current = onUnauthorized }, [onUnauthorized])

  const call = useCallback(async (url: string, body?: unknown) => {
    const response = await fetch(url, {
      method: body === undefined ? 'GET' : 'POST',
      headers: { Authorization: 'Bearer ' + token, ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(15000),
    })
    if (response.status === 401) unauthorized.current()
    if (!response.ok) throw response.status
    return response.json() as Promise<unknown>
  }, [token])

  const load = useCallback(async () => {
    setBusy(true)
    try {
      const data = await call('/api/v1/hogar')
      if (!isHousehold(data)) throw new Error('Respuesta no válida')
      setView(data)
      setStatus('')
    } catch (error) {
      setView(null)
      setStatus(typeof error === 'number' ? statusText(error) : 'No se pudo consultar el hogar.')
    } finally { setBusy(false) }
  }, [call])

  useEffect(() => { void load() }, [load])

  async function submit(event: FormEvent, url: string, body: unknown, done: string, reset?: () => void) {
    event.preventDefault()
    setBusy(true)
    setStatus('Guardando…')
    try {
      await call(url, body)
      reset?.()
      await load()
      setStatus(done)
    } catch (error) {
      setStatus(typeof error === 'number' ? statusText(error) : 'No se pudo completar la solicitud.')
      setBusy(false)
    }
  }

  async function revoke(recordId: string, account: string) {
    setBusy(true)
    try {
      await call('/api/v1/hogar/permisos/revocar', { record_id: recordId, account_subject: account })
      await load()
      setStatus('Permisos revocados.')
    } catch (error) {
      setStatus(typeof error === 'number' ? statusText(error) : 'No se pudo revocar.')
      setBusy(false)
    }
  }

  const names = new Map(view?.members.map(item => [item.oidc_subject, item.display_name ?? item.oidc_subject]) ?? [])
  const managed = view?.records.filter(item => item.manageable) ?? []
  const selected = managed.find(item => item.id === grant.record_id)
  const activeGrants = (view?.grants ?? []).filter(item => !item.revoked && Date.parse(item.expires_at) > Date.now())
  const grantees = new Map<string, Grant[]>()
  for (const item of activeGrants) {
    const key = item.record_id + '\u0000' + item.account_subject
    grantees.set(key, [...(grantees.get(key) ?? []), item])
  }

  return <section aria-labelledby="household-title" className="household">
    <h2 id="household-title">Mi hogar</h2>
    <p role="status">{status}</p>
    {view && <>
      <h3>Expedientes disponibles</h3>
      {view.records.length === 0 && <p>Todavía no tienes expedientes asignados.</p>}
      <ul className="household-records">
        {view.records.map(item => <li key={item.id}>
          <strong>{item.display_name ?? item.id}</strong>
          <span> · {item.is_minor ? 'Menor' : 'Adulto'}{item.birth_date ? ' · nacimiento ' + dates.format(new Date(item.birth_date + 'T12:00:00')) : ''}</span>
          <p>Permisos: {item.permissions.map(scope => scopeLabels[scope] ?? scope).join(', ') || 'solo administración'}</p>
          {item.permissions.includes('read') &&
            <button type="button" disabled={busy} onClick={() => onOpen(item.id)}>Abrir expediente</button>}
        </li>)}
      </ul>

      {managed.length > 0 && <>
        <h3>Permisos vigentes que administras</h3>
        {grantees.size === 0 && <p>No hay permisos delegados.</p>}
        <ul>
          {[...grantees.values()].map(items => <li key={items[0].record_id + items[0].account_subject}>
            {names.get(items[0].account_subject) ?? items[0].account_subject} en {
              view.records.find(item => item.id === items[0].record_id)?.display_name ?? items[0].record_id}:
            {' '}{items.map(item => scopeLabels[item.scope] ?? item.scope).join(', ')} hasta {
              dates.format(new Date(items[0].expires_at))}
            {' '}<button type="button" disabled={busy}
              onClick={() => revoke(items[0].record_id, items[0].account_subject)}>Revocar</button>
          </li>)}
        </ul>

        <form onSubmit={event => submit(event, '/api/v1/hogar/permisos', {
          record_id: grant.record_id, account_subject: grant.account_subject,
          scopes: selected && !selected.is_minor ? ['read'] : grant.scopes,
          ...(grant.expires_at ? { expires_at: new Date(grant.expires_at + 'T23:59:59').toISOString() } : {}),
        }, 'Permiso otorgado.', () => setGrant({ record_id: '', account_subject: '', scopes: ['read'], expires_at: '' }))}>
          <h3>Otorgar permiso</h3>
          <label htmlFor="grant-record">Expediente</label>
          <select id="grant-record" required value={grant.record_id} disabled={busy}
            onChange={event => setGrant({ ...grant, record_id: event.target.value })}>
            <option value="">Selecciona</option>
            {managed.map(item => <option key={item.id} value={item.id}>{item.display_name ?? item.id}</option>)}
          </select>
          <label htmlFor="grant-account">Integrante</label>
          <select id="grant-account" required value={grant.account_subject} disabled={busy}
            onChange={event => setGrant({ ...grant, account_subject: event.target.value })}>
            <option value="">Selecciona</option>
            {view.members.filter(item => item.oidc_subject !== view.me && item.oidc_subject !== selected?.owner_subject)
              .map(item => <option key={item.oidc_subject} value={item.oidc_subject}>{item.display_name ?? item.oidc_subject}</option>)}
          </select>
          {selected && !selected.is_minor
            ? <p>En un expediente de adulto solo se delega lectura.</p>
            : <fieldset><legend>Facultades</legend>{Object.entries(scopeLabels).map(([scope, label]) =>
              <label key={scope}><input type="checkbox" disabled={busy} checked={grant.scopes.includes(scope)}
                onChange={event => setGrant({ ...grant, scopes: event.target.checked
                  ? [...grant.scopes, scope] : grant.scopes.filter(item => item !== scope) })} /> {label}</label>)}
            </fieldset>}
          <label htmlFor="grant-expires">Vence (opcional; en menores, como máximo a los 18 años)</label>
          <input id="grant-expires" type="date" value={grant.expires_at} disabled={busy}
            onChange={event => setGrant({ ...grant, expires_at: event.target.value })} />
          <button type="submit" disabled={busy || grant.scopes.length === 0}>Otorgar</button>
        </form>
      </>}

      {view.role === 'admin' && <>
        <form onSubmit={event => submit(event, '/api/v1/hogar/miembros', member, 'Integrante agregado.',
          () => setMember({ oidc_subject: '', display_name: '', role: 'member' }))}>
          <h3>Agregar integrante</h3>
          <p>Primero crea su cuenta en Keycloak y copia el ID de usuario.</p>
          <label htmlFor="member-name">Nombre</label>
          <input id="member-name" required maxLength={120} value={member.display_name} disabled={busy}
            onChange={event => setMember({ ...member, display_name: event.target.value })} />
          <label htmlFor="member-subject">ID de usuario en Keycloak</label>
          <input id="member-subject" required maxLength={200} value={member.oidc_subject} disabled={busy}
            onChange={event => setMember({ ...member, oidc_subject: event.target.value.trim() })} />
          <label htmlFor="member-role">Rol</label>
          <select id="member-role" value={member.role} disabled={busy}
            onChange={event => setMember({ ...member, role: event.target.value })}>
            <option value="member">Integrante</option>
            <option value="admin">Administra el hogar</option>
          </select>
          <button type="submit" disabled={busy}>Agregar</button>
        </form>

        <form onSubmit={event => submit(event, '/api/v1/hogar/expedientes', {
          id: record.id, display_name: record.display_name, is_minor: record.kind === 'menor',
          ...(record.kind === 'menor' ? { birth_date: record.birth_date } : { owner_subject: record.owner_subject }),
        }, 'Expediente creado.', () => setRecord({ id: '', display_name: '', kind: 'adulto', owner_subject: '', birth_date: '' }))}>
          <h3>Crear expediente</h3>
          <label htmlFor="record-name">Nombre de la persona</label>
          <input id="record-name" required maxLength={120} value={record.display_name} disabled={busy}
            onChange={event => setRecord({ ...record, display_name: event.target.value })} />
          <label htmlFor="record-id">Identificador (minúsculas, números y guiones)</label>
          <input id="record-id" required pattern="[a-z0-9][a-z0-9\-]{1,62}[a-z0-9]" value={record.id} disabled={busy}
            onChange={event => setRecord({ ...record, id: event.target.value.toLowerCase() })} />
          <label htmlFor="record-kind">Tipo</label>
          <select id="record-kind" value={record.kind} disabled={busy}
            onChange={event => setRecord({ ...record, kind: event.target.value })}>
            <option value="adulto">Adulto con cuenta propia</option>
            <option value="menor">Menor de edad</option>
          </select>
          {record.kind === 'menor' ? <>
            <label htmlFor="record-birth">Fecha de nacimiento</label>
            <input id="record-birth" type="date" required value={record.birth_date} disabled={busy}
              onChange={event => setRecord({ ...record, birth_date: event.target.value })} />
            <p>Quedarás como representante hasta que cumpla 18 años.</p>
          </> : <>
            <label htmlFor="record-owner">Titular</label>
            <select id="record-owner" required value={record.owner_subject} disabled={busy}
              onChange={event => setRecord({ ...record, owner_subject: event.target.value })}>
              <option value="">Selecciona</option>
              {view.members.map(item => <option key={item.oidc_subject} value={item.oidc_subject}>
                {item.display_name ?? item.oidc_subject}</option>)}
            </select>
          </>}
          <button type="submit" disabled={busy}>Crear</button>
        </form>
      </>}
    </>}
  </section>
}
