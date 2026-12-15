import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { EncounterHistory } from './EncounterHistory'
import { EncounterPreview } from './EncounterPreview'
import './styles.css'

function App() {
  const [status, setStatus] = useState('Pendiente de verificación')
  const [checking, setChecking] = useState(false)

  async function checkApi() {
    setChecking(true)
    setStatus('Comprobando conexión…')
    try {
      const response = await fetch('/api/v1/health', { signal: AbortSignal.timeout(5000) })
      if (!response.ok) throw new Error('Servicio no disponible')
      const health: unknown = await response.json()
      const available = typeof health === 'object' && health !== null
        && 'status' in health && health.status === 'ok'
        && 'environment' in health && (health.environment === 'local' || health.environment === 'pilot')
      setStatus(available ? 'API disponible' : 'Respuesta inesperada de la API')
    } catch {
      setStatus('API no disponible')
    } finally {
      setChecking(false)
    }
  }

  return (
    <main>
      <header>
        <p>Entorno de pruebas</p>
        <h1>Seguimiento de<br />Salud Familiar</h1>
        <p>Base técnica para verificar la conexión con el sistema.</p>
      </header>
      <section aria-labelledby="status-title">
        <h2 id="status-title">Conexión con la API</h2>
        <p role="status">{status}</p>
        <button type="button" onClick={checkApi} disabled={checking}>Comprobar conexión</button>
      </section>
      <EncounterHistory />
      <details>
        <summary>Ver cronología de demostración</summary>
        <EncounterPreview />
      </details>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
