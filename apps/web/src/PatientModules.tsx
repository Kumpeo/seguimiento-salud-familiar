/// <reference types="vite/client" />

import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'

type Field = {
  key: string
  label: string
  kind?: 'date' | 'datetime-local' | 'number' | 'textarea' | 'select'
  required?: boolean
  options?: readonly string[]
  initial?: string
}

type Definition = {
  title: string
  route: string
  root?: 'patients' | 'expedientes'
  fields: readonly Field[]
}

type Row = Record<string, unknown> & { id: string }
type Props = { patient: string; token: string; onUnauthorized: () => void }
const missing = 'Sin registro'
const dt = (key: string, label: string, required = false): Field => ({ key, label, kind: 'datetime-local', required })
const day = (key: string, label: string): Field => ({ key, label, kind: 'date' })
const select = (key: string, label: string, options: readonly string[], initial?: string): Field => ({
  key, label, kind: 'select', required: true, options, initial,
})
const clinical: Record<string, Definition[]> = {
  encuentros: [{
    title: 'Nuevo encuentro', route: 'encuentros', root: 'expedientes', fields: [
      dt('occurred_at', 'Fecha y hora del encuentro', true),
      { key: 'specialty', label: 'Especialidad' },
      { key: 'practitioner', label: 'Profesional' },
      { key: 'notes', label: 'Notas declaradas', kind: 'textarea' },
    ],
  }],
  examenes: [
    { title: 'Órdenes de exámenes', route: 'exam-orders', fields: [
      dt('ordered_at', 'Fecha y hora de orden', true),
      select('status', 'Estado declarado', ['desconocido', 'solicitado', 'tomado', 'informado', 'cancelado'], 'desconocido'),
      { key: 'encounter_id', label: 'ID de encuentro asociado (opcional)' },
      { key: 'document_id', label: 'ID de documento asociado (opcional)' },
      { key: 'notes', label: 'Notas', kind: 'textarea' },
    ] },
    { title: 'Resultados independientes', route: 'exam-results', fields: [
      { key: 'analyte', label: 'Examen o analito', required: true },
      { key: 'value', label: 'Valor registrado', kind: 'number' },
      { key: 'unit', label: 'Unidad' },
      { key: 'ref_range', label: 'Rango informado por laboratorio' },
      day('performed_at', 'Fecha de toma'), day('reported_at', 'Fecha de resultado'),
      { key: 'document_id', label: 'ID de documento asociado (opcional)' },
      select('source_type', 'Procedencia', ['declarado', 'documental', 'extraído_no_revisado', 'revisado', 'disputado'], 'declarado'),
      select('status', 'Estado', ['desconocido', 'recibido', 'validado_por_usuario', 'corregido'], 'desconocido'),
    ] },
    { title: 'Vínculos entre órdenes y resultados', route: 'exam-links', fields: [
      { key: 'order_id', label: 'ID de la orden', required: true },
      { key: 'result_id', label: 'ID del resultado', required: true },
    ] },
  ],
  medicamentos: [
    { title: 'Indicaciones de medicamentos', route: 'medication-orders', fields: [
      { key: 'drug', label: 'Medicamento indicado', required: true },
      { key: 'dose', label: 'Dosis indicada' },
      { key: 'frequency', label: 'Frecuencia indicada' },
      day('start_date', 'Desde'), day('end_date', 'Hasta'),
      { key: 'source', label: 'Procedencia', initial: 'declarado', required: true },
    ] },
    { title: 'Compras de medicamentos', route: 'medication-acquisitions', fields: [
      { key: 'medication_order_id', label: 'ID de indicación (opcional)' },
      day('acquired_at', 'Fecha de compra'),
      { key: 'status', label: 'Estado declarado', initial: 'desconocido', required: true },
    ] },
    { title: 'Uso declarado de medicamentos', route: 'medication-uses', fields: [
      { key: 'medication_order_id', label: 'ID de indicación (opcional)' },
      day('period_start', 'Desde'), day('period_end', 'Hasta'),
      select('state', 'Estado de uso declarado', ['desconocido', 'no_iniciado', 'en_curso', 'finalizado', 'no_consumido'], 'desconocido'),
      { key: 'reason', label: 'Motivo declarado', kind: 'textarea' },
    ] },
  ],
  antecedentes: [
    { title: 'Alergias', route: 'allergies', fields: [
      { key: 'substance', label: 'Sustancia o alérgeno (o "ninguna")', required: true },
      select('category', 'Tipo', ['medicamento', 'alimento', 'ambiental', 'otra', 'desconocida', 'ninguna_conocida'], 'medicamento'),
      { key: 'reaction', label: 'Reacción', kind: 'textarea' },
      select('severity', 'Gravedad', ['desconocida', 'leve', 'moderada', 'grave'], 'desconocida'),
      select('status', 'Estado', ['activa', 'resuelta', 'descartada'], 'activa'),
      day('noted_on', 'Desde cuándo'),
      select('source', 'Procedencia', ['declarado', 'documental', 'indicado_por_profesional'], 'declarado'),
      { key: 'document_id', label: 'ID de documento asociado (opcional)' },
    ] },
    { title: 'Vacunas', route: 'immunizations', fields: [
      { key: 'vaccine', label: 'Vacuna', required: true },
      { key: 'dose', label: 'Dosis (ej. 1ª, refuerzo)' },
      day('administered_on', 'Fecha de aplicación'),
      { key: 'place', label: 'Lugar' },
      { key: 'lot', label: 'Lote' },
      select('source', 'Procedencia', ['declarado', 'carnet', 'documental'], 'declarado'),
      { key: 'document_id', label: 'ID de documento asociado (opcional)' },
      { key: 'notes', label: 'Notas', kind: 'textarea' },
    ] },
  ],
  mediciones: [
    { title: 'Nueva medición', route: 'observaciones', root: 'expedientes', fields: [
      { key: 'type', label: 'Tipo de medición', required: true },
      { key: 'value', label: 'Valor registrado', kind: 'number', required: true },
      { key: 'unit', label: 'Unidad exacta', required: true },
      dt('measured_at', 'Fecha y hora de medición', true),
      { key: 'method', label: 'Método' },
      { key: 'source_id', label: 'ID de fuente (opcional)' },
    ] },
  ],
}

function recordUrl(props: Props, route: string, root = 'expedientes') {
  return '/api/v1/' + root + '/' + encodeURIComponent(props.patient) + '/' + route
}

class RequestError extends Error {
  constructor(public readonly status: number) { super('No se pudo completar la solicitud') }
}

function errorText(error: unknown) {
  if (error instanceof RequestError) {
    if (error.status === 401) return 'Sesión no disponible. Vuelve a ingresar.'
    if (error.status === 403 || error.status === 404) return 'Recurso no disponible para esta sesión.'
    if (error.status === 413) return 'El archivo supera el tamaño permitido.'
    if (error.status === 400 || error.status === 422) return 'Revisa los campos enviados.'
    if (error.status === 409) return 'Ya existe un registro o hay un conflicto de actualización.'
  }
  return 'No se pudo completar la solicitud.'
}

function useRequest(props: Props) {
  const controller = useRef(new AbortController())
  useEffect(() => {
    const active = controller.current
    return () => active.abort()
  }, [])
  return async (url: string, init: RequestInit = {}) => {
    const headers = new Headers(init.headers)
    headers.set('Authorization', 'Bearer ' + props.token)
    const response = await fetch(url, {
      ...init, headers, cache: 'no-store', redirect: 'error',
      signal: AbortSignal.any([controller.current.signal, AbortSignal.timeout(15000)]),
    })
    if (response.status === 401) props.onUnauthorized()
    if (!response.ok) throw new RequestError(response.status)
    return response
  }
}

function isRow(value: unknown): value is Row {
  return typeof value === 'object' && value !== null && 'id' in value && typeof value.id === 'string'
}

async function rowsFrom(response: Response): Promise<Row[]> {
  const data: unknown = await response.json()
  if (!Array.isArray(data) || !data.every(isRow)) throw new Error('Respuesta no válida')
  return data
}

function display(value: unknown): string {
  if (value === null || value === undefined || value === '') return missing
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  return missing
}

function initialFields(fields: readonly Field[]) {
  return Object.fromEntries(fields.map(field => [field.key, field.initial ?? '']))
}

function FieldInputs({ fields, prefix, values, change, busy }: {
  fields: readonly Field[]; prefix: string; values: Record<string, string>;
  change: (key: string, value: string) => void; busy: boolean;
}) {
  return <div className="clinical-fields">{fields.map(field => {
    const id = prefix + '-' + field.key
    const value = values[field.key] ?? ''
    return <div key={field.key} className="clinical-field">
      <label htmlFor={id}>{field.label}</label>
      {field.kind === 'select' ? (
        <select id={id} value={value} required={field.required} disabled={busy}
          onChange={event => change(field.key, event.target.value)}>
          {field.options?.map(option => <option key={option} value={option}>{option.replace(/_/g, ' ')}</option>)}
        </select>
      ) : field.kind === 'textarea' ? (
        <textarea id={id} value={value} maxLength={10000} required={field.required}
          disabled={busy} onChange={event => change(field.key, event.target.value)} />
      ) : (
        <input id={id} type={field.kind ?? 'text'} value={value} required={field.required}
          step={field.kind === 'number' ? 'any' : undefined} maxLength={200}
          disabled={busy} onChange={event => change(field.key, event.target.value)} />
      )}
    </div>
  })}</div>
}

function RecordList({ rows, fields, action }: {
  rows: Row[]; fields: readonly Field[]; action?: (row: Row) => ReactNode;
}) {
  return <ol className="encounter-list">{rows.map(row => <li key={row.id}>
    <p className="record-id">ID: {row.id}</p>
    <dl>{fields.map(field => <div key={field.key}><dt>{field.label}</dt><dd>{display(row[field.key])}</dd></div>)}</dl>
    {action?.(row)}
  </li>)}</ol>
}

const voidable: Record<string, string> = {
  'exam-orders': 'exam_orders', 'exam-results': 'exam_results', 'medication-orders': 'medication_orders',
  'medication-acquisitions': 'medication_acquisitions', 'medication-uses': 'medication_uses',
  allergies: 'allergies', immunizations: 'immunizations',
}
const voidLabels: Record<string, string> = {
  encounters: 'Encuentro', observations: 'Medición', documents: 'Documento', exam_orders: 'Orden de examen',
  exam_results: 'Resultado de examen', medication_orders: 'Indicación de medicamento',
  medication_acquisitions: 'Compra de medicamento', medication_uses: 'Uso de medicamento',
  allergies: 'Alergia', immunizations: 'Vacuna',
}

function VoidEntry({ props, type, id, onVoided }: {
  props: Props; type: string; id: string; onVoided: () => void;
}) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [replacement, setReplacement] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRequest(props)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      await request(recordUrl(props, 'anulaciones'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ resource_type: type, resource_id: id, reason: reason.trim(),
          ...(replacement.trim() ? { replaced_by: replacement.trim() } : {}) }),
      })
      onVoided()
    } catch (error) { setStatus(errorText(error)) } finally { setBusy(false) }
  }

  if (!open) return <button type="button" onClick={() => setOpen(true)}>Anular o corregir</button>
  return <form onSubmit={submit} className="void-form">
    <p>Para corregir, guarda primero el registro correcto y pega aquí su ID. El registro anulado se conserva en la auditoría.</p>
    <label htmlFor={'void-reason-' + id}>Motivo</label>
    <input id={'void-reason-' + id} required minLength={3} maxLength={500} value={reason} disabled={busy}
      onChange={event => setReason(event.target.value)} />
    <label htmlFor={'void-replacement-' + id}>ID del registro correcto (opcional)</label>
    <input id={'void-replacement-' + id} value={replacement} disabled={busy}
      onChange={event => setReplacement(event.target.value)} />
    <button type="submit" disabled={busy || reason.trim().length < 3}>Confirmar anulación</button>
    <button type="button" disabled={busy} onClick={() => setOpen(false)}>Cancelar</button>
    <p role="status">{status}</p>
  </form>
}

type AuditRow = { occurred_at: string; actor: string; action: string; resource: string | null; outcome: string }
const auditActions: Record<string, string> = {
  void: 'anular registro', export: 'exportar expediente', read_audit: 'consultar auditoría',
  grant: 'otorgar permiso', revoke: 'revocar permiso', create_record: 'crear expediente',
}
const stamp = new Intl.DateTimeFormat('es-CL', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Santiago' })

function AuditExport({ props }: { props: Props }) {
  const [rows, setRows] = useState<AuditRow[]>([])
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [voidType, setVoidType] = useState('encounters')
  const [voidId, setVoidId] = useState('')
  const request = useRequest(props)

  async function loadAudit() {
    setBusy(true)
    setStatus('Consultando auditoría…')
    try {
      const data: unknown = await (await request(recordUrl(props, 'auditoria') + '?limit=200')).json()
      if (!Array.isArray(data)) throw new Error('Respuesta no válida')
      setRows(data as AuditRow[])
      setStatus(data.length ? data.length + ' eventos' : 'No hay eventos.')
    } catch (error) { setStatus(errorText(error)) } finally { setBusy(false) }
  }

  async function exportRecord() {
    setBusy(true)
    setStatus('Preparando exportación…')
    try {
      const response = await request(recordUrl(props, 'exportacion'))
      saveFile(await response.blob(), 'expediente-' + props.patient + '.json')
      setStatus('Exportación descargada.')
    } catch (error) { setStatus(errorText(error)) } finally { setBusy(false) }
  }

  return <>
    <section className="module-card" aria-label="Exportar expediente">
      <h3>Exportar expediente</h3>
      <p>Descarga todos los registros vigentes en un archivo JSON. Los originales se descargan desde Documentos.</p>
      <button type="button" disabled={busy} onClick={exportRecord}>Descargar exportación</button>
    </section>
    <section className="module-card" aria-label="Anular un registro">
      <h3>Anular un registro</h3>
      <p>Usa el ID que aparece en cada registro. Nada se borra: queda oculto y registrado en la auditoría.</p>
      <label htmlFor="void-type">Tipo de registro</label>
      <select id="void-type" value={voidType} onChange={event => { setVoidType(event.target.value); setVoidId('') }}>
        {Object.entries(voidLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      <label htmlFor="void-id">ID del registro</label>
      <input id="void-id" value={voidId} onChange={event => setVoidId(event.target.value.trim())} />
      {/^[0-9a-f-]{36}$/i.test(voidId) && <VoidEntry key={voidType + voidId} props={props} type={voidType} id={voidId}
        onVoided={() => { setVoidId(''); setStatus('Registro anulado.') }} />}
    </section>
    <section className="module-card" aria-label="Auditoría del expediente">
      <h3>Auditoría del expediente</h3>
      <button type="button" disabled={busy} onClick={loadAudit}>Consultar auditoría</button>
      <p role="status">{status}</p>
      {rows.length > 0 && <table className="audit-table">
        <thead><tr><th>Fecha</th><th>Cuenta</th><th>Acción</th><th>Resultado</th></tr></thead>
        <tbody>{rows.map((row, index) => <tr key={index}>
          <td>{stamp.format(new Date(row.occurred_at))}</td><td>{row.actor}</td>
          <td>{auditActions[row.action] ?? row.action}</td>
          <td>{row.outcome === 'allowed' ? 'Permitido' : row.outcome === 'denied' ? 'Denegado' : row.outcome}</td>
        </tr>)}</tbody>
      </table>}
    </section>
  </>
}

function ResourcePanel({ definition, props, list = true }: {
  definition: Definition; props: Props; list?: boolean;
}) {
  const [values, setValues] = useState(() => initialFields(definition.fields))
  const [rows, setRows] = useState<Row[]>([])
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRequest(props)
  const url = recordUrl(props, definition.route, definition.root ?? 'patients')

  async function load() {
    setRows([])
    setBusy(true)
    setStatus('Consultando…')
    try {
      const result = await rowsFrom(await request(url + '?limit=100'))
      setRows(result)
      setStatus(result.length ? result.length + ' registros' : 'No hay registros.')
    } catch (error) {
      setStatus(errorText(error))
    } finally { setBusy(false) }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setStatus('Guardando…')
    try {
      const payload: Record<string, string> = {}
      for (const field of definition.fields) {
        const raw = values[field.key]?.trim()
        if (raw) payload[field.key] = field.kind === 'datetime-local' ? new Date(raw).toISOString() : raw
      }
      const result: unknown = await (await request(url, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      })).json()
      if (!isRow(result)) throw new Error('Respuesta no válida')
      setRows(previous => [result, ...previous.filter(row => row.id !== result.id)])
      setValues(initialFields(definition.fields))
      setStatus('Registro guardado.')
    } catch (error) { setStatus(errorText(error)); setRows([]) }
    finally { setBusy(false) }
  }

  async function unlink(row: Row) {
    setBusy(true)
    try {
      await request(url + '/' + encodeURIComponent(row.id), { method: 'DELETE' })
      setRows(previous => previous.filter(item => item.id !== row.id))
      setStatus('Vínculo revocado.')
    } catch (error) { setStatus(errorText(error)); setRows([]) }
    finally { setBusy(false) }
  }

  return <section className="module-card" aria-label={definition.title}>
    <h3>{definition.title}</h3>
    {list && <button type="button" disabled={busy} onClick={load}>Consultar registros</button>}
    <form onSubmit={save}>
      <FieldInputs fields={definition.fields} prefix={definition.route} values={values} busy={busy}
        change={(key, value) => setValues(previous => ({ ...previous, [key]: value }))} />
      <button type="submit" disabled={busy}>Guardar registro</button>
    </form>
    <p role="status">{status}</p>
    <RecordList rows={rows} fields={definition.route === 'exam-links'
      ? [...definition.fields, { key: 'revoked_at', label: 'Fecha de revocación' }]
      : definition.fields} action={definition.route === 'exam-links'
      ? row => row.revoked_at ? <p>Vínculo revocado</p> :
        <button type="button" disabled={busy} onClick={() => unlink(row)}>Revocar vínculo</button>
      : voidable[definition.route] ? row => <VoidEntry props={props} type={voidable[definition.route]} id={row.id}
        onVoided={() => { setRows(previous => previous.filter(item => item.id !== row.id)); setStatus('Registro anulado.') }} />
      : undefined} />
  </section>
}

function saveFile(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function Documents({ props }: { props: Props }) {
  const [rows, setRows] = useState<Row[]>([])
  const [file, setFile] = useState<File | null>(null)
  const [originalDate, setOriginalDate] = useState('')
  const [description, setDescription] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const [preview, setPreview] = useState<{ id: string; text: string } | null>(null)
  const [saved, setSaved] = useState<{ id: string; text: string } | null>(null)
  const ocrEnabled = import.meta.env.VITE_SALUD_SYNTHETIC_OCR === '1'
  const inputRef = useRef<HTMLInputElement>(null)
  const request = useRequest(props)
  const url = recordUrl(props, 'documentos')
  const fields = [
    { key: 'mime', label: 'Tipo' }, { key: 'size_bytes', label: 'Tamaño en bytes' },
    { key: 'source', label: 'Procedencia' }, { key: 'document_date', label: 'Fecha original' },
    { key: 'verification', label: 'Verificación' },
  ]

  async function load() {
    setRows([])
    setPreview(null)
    setSaved(null)
    setBusy(true)
    try {
      const list = await rowsFrom(await request(url + '?limit=100'))
      setRows(list)
      setStatus(list.length ? list.length + ' documentos' : 'No hay documentos.')
    } catch (error) { setStatus(errorText(error)) }
    finally { setBusy(false) }
  }

  async function upload(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    setBusy(true)
    setStatus('Enviando archivo…')
    try {
      // Algunos navegadores no informan el tipo de las fotos HEIC del iPhone.
      const type = file.type || (/\.hei[cf]$/i.test(file.name) ? 'image/heic' : '')
      if (!['application/pdf', 'image/jpeg', 'image/png', 'image/heic'].includes(type)) {
        setStatus('Selecciona PDF, JPEG, PNG o HEIC.')
        return
      }
      // La descripción da nombre a la copia en OneDrive; va codificada porque lleva tildes.
      const headers: Record<string, string> = {
        'Content-Type': type, 'X-Document-Source': encodeURIComponent(description.trim() || 'documento'),
      }
      if (originalDate) headers['X-Document-Date'] = originalDate
      const result: unknown = await (await request(url, { method: 'POST', headers, body: file })).json()
      if (!isRow(result)) throw new Error('Respuesta no válida')
      setRows(previous => [result, ...previous.filter(row => row.id !== result.id)])
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
      setOriginalDate('')
      setDescription('')
      setStatus('Documento registrado.')
    } catch (error) { setStatus(errorText(error)); setRows([]) }
    finally { setBusy(false) }
  }

  async function download(row: Row) {
    setBusy(true)
    try {
      const blob = await (await request(url + '/' + encodeURIComponent(row.id) + '/descarga')).blob()
      const extension = ({ 'application/pdf': 'pdf', 'image/jpeg': 'jpg', 'image/png': 'png', 'image/heic': 'heic' } as Record<string, string>)[blob.type]
      if (!extension) throw new Error('Tipo de documento inesperado')
      saveFile(blob, 'documento.' + extension)
      setStatus('Descarga solicitada.')
    } catch (error) { setStatus(errorText(error)); setRows([]) }
    finally { setBusy(false) }
  }

  async function previewOcr(row: Row) {
    setPreview(null)
    setSaved(null)
    setBusy(true)
    setStatus('Extrayendo texto…')
    try {
      const response = await request(url + '/' + encodeURIComponent(row.id) + '/ocr/preview', { method: 'POST' })
      const data = await response.json()
      if (data?.source_id !== row.id || data?.status !== 'provisional' || typeof data?.text !== 'string') {
        throw new Error('Respuesta no válida')
      }
      setPreview({ id: row.id, text: data.text })
      setStatus(data.text ? 'Texto listo para revisar.' : 'No se reconoció texto.')
    } catch (error) { setStatus(errorText(error)) }
    finally { setBusy(false) }
  }

  async function loadOcrReview(row: Row) {
    setSaved(null)
    setBusy(true)
    setStatus('Consultando revisión…')
    try {
      const response = await request(url + '/' + encodeURIComponent(row.id) + '/ocr/reviews/latest')
      const data = await response.json()
      if (data?.source_id !== row.id || typeof data?.text !== 'string') throw new Error('Respuesta no válida')
      setSaved({ id: row.id, text: data.text })
      setStatus('Revisión cargada.')
    } catch (error) { setStatus(errorText(error)) }
    finally { setBusy(false) }
  }

  async function confirmOcr(event: FormEvent) {
    event.preventDefault()
    if (!preview || busy || !preview.text.trim()) return
    setBusy(true)
    setStatus('Guardando revisión…')
    try {
      await request(url + '/' + encodeURIComponent(preview.id) + '/ocr/reviews', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: preview.text }),
      })
      setPreview(null)
      setStatus('Revisión guardada.')
    } catch (error) { setStatus(errorText(error)) }
    finally { setBusy(false) }
  }

  return <section className="module-card" aria-label="Documentos">
    <h3>Documentos</h3>
    <button type="button" disabled={busy} onClick={load}>Consultar documentos</button>
    <form onSubmit={upload}>
      <label htmlFor="document-file">Archivo (PDF o foto: JPEG, PNG o HEIC; máximo 10 MB)</label>
      <input ref={inputRef} id="document-file" type="file" required disabled={busy}
        accept="application/pdf,image/jpeg,image/png,image/heic,.heic,.heif" onChange={event => setFile(event.target.files?.[0] ?? null)} />
      <label htmlFor="document-description">Descripción (ej. Cardiología - informe)</label>
      <input id="document-description" maxLength={120} value={description} disabled={busy}
        onChange={event => setDescription(event.target.value)} />
      <label htmlFor="document-date">Fecha original (opcional)</label>
      <input id="document-date" type="date" value={originalDate} disabled={busy}
        onChange={event => setOriginalDate(event.target.value)} />
      <button type="submit" disabled={busy || !file}>Cargar documento</button>
    </form>
    <p role="status">{status}</p>
    <RecordList rows={rows} fields={fields} action={row =>
      <>
        <button type="button" disabled={busy} onClick={() => download(row)}>Descargar archivo</button>
        {ocrEnabled && (row.mime === 'image/png' || row.mime === 'image/jpeg') &&
          <>
            <button type="button" disabled={busy} onClick={() => previewOcr(row)}>Extraer texto</button>
            <button type="button" disabled={busy} onClick={() => loadOcrReview(row)}>Ver revisión guardada</button>
          </>}
      </>} />
    {saved && <section aria-label="Revisión OCR guardada">
      <h4>Revisión guardada</h4>
      <p>Documento de origen {saved.id}</p>
      <pre>{saved.text}</pre>
      <button type="button" onClick={() => setSaved(null)}>Cerrar revisión</button>
    </section>}
    {preview && <section aria-label="Vista previa de OCR">
      <h4>Texto provisional</h4>
      <p>Documento de origen {preview.id}</p>
      <form onSubmit={confirmOcr}>
        <label htmlFor="ocr-review">Texto para revisar</label>
        <textarea id="ocr-review" value={preview.text} required maxLength={20000}
          disabled={busy} onChange={event => setPreview({ ...preview, text: event.target.value })} />
        <button type="submit" disabled={busy || !preview.text.trim() || preview.text.length > 20000}>
          Confirmar y guardar revisión
        </button>
        <button type="button" disabled={busy} onClick={() => setPreview(null)}>Cerrar vista previa</button>
      </form>
    </section>}
  </section>
}

const observationFields = [
  { key: 'measured_at', label: 'Fecha y hora' }, { key: 'value', label: 'Valor' },
  { key: 'unit', label: 'Unidad' }, { key: 'method', label: 'Método' },
  { key: 'source_id', label: 'Fuente' },
]

function SeriesChart({ rows, unit }: { rows: Row[]; unit: string }) {
  const points = rows.flatMap(row => {
    const value = Number(row.value)
    const time = typeof row.measured_at === 'string' ? Date.parse(row.measured_at) : NaN
    return (typeof row.value === 'string' || typeof row.value === 'number') &&
      Number.isFinite(value) && Number.isFinite(time) ? [{ value, time }] : []
  })
  if (points.length < 2) return null
  const min = Math.min(...points.map(point => point.value))
  const max = Math.max(...points.map(point => point.value))
  const start = Math.min(...points.map(point => point.time))
  const end = Math.max(...points.map(point => point.time))
  const x = (time: number) => start === end ? 160 : 15 + (time - start) / (end - start) * 290
  const y = (value: number) => min === max ? 65 : 115 - (value - min) / (max - min) * 100

  return <figure className="series-chart">
    <svg viewBox="0 0 320 130" role="img" aria-label={'Serie cronológica en ' + unit}>
      <title>Serie cronológica de valores registrados</title>
      <path d="M 15 15 V 115 H 305" stroke="#becbc0" fill="none" />
      <polyline points={points.map(point => x(point.time) + ',' + y(point.value)).join(' ')}
        fill="none" stroke="currentColor" strokeWidth="2" />
      {points.map((point, index) => <circle key={index} cx={x(point.time)} cy={y(point.value)} r="3" fill="currentColor">
        <title>{point.value} {unit}</title>
      </circle>)}
    </svg>
    <figcaption>{min}–{max} {unit} · valores registrados, escala de la serie</figcaption>
  </figure>
}

function Dashboard({ props }: { props: Props }) {
  const [type, setType] = useState('')
  const [unit, setUnit] = useState('')
  const [result, setResult] = useState<Record<string, unknown> | null>(null)
  const [rows, setRows] = useState<Row[]>([])
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRequest(props)

  async function load(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setResult(null)
    setRows([])
    try {
      const query = new URLSearchParams({ type: type.trim(), unit: unit.trim(), limit: '500' })
      const data: unknown = await (await request(recordUrl(props, 'dashboard') + '?' + query)).json()
      if (typeof data !== 'object' || data === null || !('series' in data) ||
        !Array.isArray(data.series) || !data.series.every(isRow)) throw new Error('Respuesta no válida')
      setResult(data as Record<string, unknown>)
      setRows(data.series)
      setStatus(data.series.length ? data.series.length + ' mediciones' : 'No hay mediciones.')
    } catch (error) { setStatus(errorText(error)) }
    finally { setBusy(false) }
  }

  function clear() { setResult(null); setRows([]); setStatus('') }

  return <section className="module-card" aria-label="Dashboard descriptivo">
    <h3>Series descriptivas</h3>
    <p>Consulta una serie por tipo y unidad exacta. Los datos no implican una interpretación clínica.</p>
    <form onSubmit={load}>
      <label htmlFor="dashboard-type">Tipo de medición</label>
      <input id="dashboard-type" value={type} required disabled={busy} onChange={event => { setType(event.target.value); clear() }} />
      <label htmlFor="dashboard-unit">Unidad exacta</label>
      <input id="dashboard-unit" value={unit} required disabled={busy} onChange={event => { setUnit(event.target.value); clear() }} />
      <button type="submit" disabled={busy}>Consultar serie</button>
    </form>
    <p role="status">{status}</p>
    {result && <dl className="metrics">
      <div><dt>Mínimo</dt><dd>{display(result.min)}</dd></div>
      <div><dt>Máximo</dt><dd>{display(result.max)}</dd></div>
      <div><dt>Promedio</dt><dd>{display(result.average)}</dd></div>
    </dl>}
    <SeriesChart rows={rows} unit={unit} />
    <RecordList rows={rows} fields={observationFields} />
  </section>
}

function Reports({ props }: { props: Props }) {
  const [kind, setKind] = useState('resumen')
  const [specialty, setSpecialty] = useState('')
  const [observationTypes, setObservationTypes] = useState('')
  const [documentIds, setDocumentIds] = useState('')
  const [preview, setPreview] = useState('')
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)
  const request = useRequest(props)

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  async function generate(event: FormEvent, view = false) {
    event.preventDefault()
    setPreview('')
    setBusy(true)
    setStatus('Generando informe…')
    try {
      const payload: Record<string, string | string[]> = { kind }
      if (kind === 'especialidad') {
        payload.specialty = specialty.trim()
        const types = observationTypes.split(',').map(value => value.trim()).filter(Boolean)
        const docs = documentIds.split(',').map(value => value.trim()).filter(Boolean)
        if (types.length) payload.observation_types = types
        if (docs.length) payload.document_ids = docs
      }
      const response = await request(recordUrl(props, 'informes'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      })
      const blob = await response.blob()
      if (blob.type !== 'application/pdf') throw new Error('Tipo de informe inesperado')
      if (view) setPreview(URL.createObjectURL(blob))
      else saveFile(blob, 'informe-' + kind + '.pdf')
      setStatus('Informe generado.')
    } catch (error) { setStatus(errorText(error)) }
    finally { setBusy(false) }
  }

  return <section className="module-card" aria-label="Informes PDF">
    <h3>Informes PDF</h3>
    <p>Recopilación de datos registrados por el usuario. No sustituye la historia clínica institucional.</p>
    <form onSubmit={event => generate(event, (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'preview')}>
      <label htmlFor="report-kind">Tipo de informe</label>
      <select id="report-kind" value={kind} disabled={busy} onChange={event => { setKind(event.target.value); setPreview('') }}>
        <option value="resumen">Resumen ejecutivo</option><option value="especialidad">Por especialidad</option>
        <option value="completo">Completo</option>
      </select>
      {kind === 'especialidad' && <>
        <label htmlFor="report-specialty">Especialidad</label>
        <input id="report-specialty" value={specialty} required disabled={busy} onChange={event => { setSpecialty(event.target.value); setPreview('') }} />
        <label htmlFor="report-series">Tipos de mediciones a incluir (separados por coma)</label>
        <input id="report-series" value={observationTypes} disabled={busy} onChange={event => { setObservationTypes(event.target.value); setPreview('') }} />
        <label htmlFor="report-documents">IDs de documentos a incluir (separados por coma)</label>
        <input id="report-documents" value={documentIds} disabled={busy} onChange={event => { setDocumentIds(event.target.value); setPreview('') }} />
      </>}
      <button type="submit" disabled={busy}>Generar y descargar PDF</button>
      <button type="submit" value="preview" disabled={busy}>Generar vista previa</button>
    </form>
    <p role="status">{status}</p>
    {preview && <div>
      <iframe className="report-preview" title="Vista previa del informe generado" src={preview} />
      <a href={preview} download={'informe-' + kind + '.pdf'}>Descargar vista previa</a>
    </div>}
  </section>
}

export const moduleLabels = {
  encuentros: 'Encuentros', antecedentes: 'Alergias y vacunas', documentos: 'Documentos', examenes: 'Exámenes',
  medicamentos: 'Medicamentos', mediciones: 'Mediciones', informes: 'Informes',
  historial: 'Auditoría y exportación',
} as const
export type Module = keyof typeof moduleLabels

export function PatientModules({ module, ...props }: Props & { module: Module }) {
  if (module === 'documentos') return <Documents props={props} />
  if (module === 'informes') return <Reports props={props} />
  if (module === 'historial') return <AuditExport props={props} />
  return <>
    {module === 'mediciones' && <Dashboard props={props} />}
    {clinical[module]?.map(definition => <ResourcePanel key={definition.route} definition={definition}
      props={props} list={module !== 'encuentros' && module !== 'mediciones'} />)}
  </>
}
