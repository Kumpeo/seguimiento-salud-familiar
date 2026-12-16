import { createRoot } from 'react-dom/client'
import { EncounterHistory } from './EncounterHistory'
import './styles.css'

function App() {
  return (
    <main>
      <header>
        <h1>Salud Familiar</h1>
        <p>Historia de salud del hogar: visitas, exámenes, medicamentos y documentos.</p>
      </header>
      <EncounterHistory />
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<App />)

if ('serviceWorker' in navigator && window.isSecureContext && location.hostname !== '127.0.0.1') {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => undefined)
  })
}
