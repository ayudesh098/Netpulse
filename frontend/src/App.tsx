import { useEffect, useState } from 'react'
import { apiGet } from './api/client'
import './App.css'

type HealthResponse = {
  status: string
}

type HealthState =
  | { kind: 'loading' }
  | { kind: 'online' }
  | { kind: 'error'; message: string }

function App() {
  const [health, setHealth] = useState<HealthState>({ kind: 'loading' })

  useEffect(() => {
    let active = true

    apiGet<HealthResponse>('/health')
      .then(({ status }) => {
        if (active) {
          setHealth(
            status === 'ok'
              ? { kind: 'online' }
              : { kind: 'error', message: 'Unexpected health response' },
          )
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setHealth({
            kind: 'error',
            message: error instanceof Error ? error.message : 'Unable to reach the API',
          })
        }
      })

    return () => {
      active = false
    }
  }, [])

  return (
    <main className="dashboard">
      <header className="topbar">
        <a className="brand" href="/" aria-label="NetPulse home">
          <span className="brand-mark" aria-hidden="true">N</span>
          <span>NetPulse</span>
        </a>
        <span className={`health health--${health.kind}`} role="status" aria-live="polite">
          <span className="health-dot" aria-hidden="true" />
          {health.kind === 'loading' && 'Checking API'}
          {health.kind === 'online' && 'API online'}
          {health.kind === 'error' && 'API unavailable'}
        </span>
      </header>

      <section className="welcome">
        <p className="eyebrow">DEVICE MONITORING</p>
        <h1>Know when your devices go offline.</h1>
        <p className="intro">
          NetPulse records device status changes and alerts you when a device
          transitions offline.
        </p>
        {health.kind === 'error' && (
          <p className="error-message">
            Could not connect to the backend: {health.message}. Check that the
            FastAPI server is running.
          </p>
        )}
      </section>
    </main>
  )
}

export default App
