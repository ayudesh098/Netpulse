import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { apiGet, apiPatch, apiPost } from './api/client'
import './App.css'

type Device = {
  device_id: string
  name: string
  device_type: 'router' | 'switch' | 'server'
  ip_address: string
  status: 'online' | 'offline'
}

type Alert = {
  device_id: string
  message: string
  timestamp: string
}

type HealthResponse = { status: string }

function App() {
  const [devices, setDevices] = useState<Device[] | null>(null)
  const [alerts, setAlerts] = useState<Alert[] | null>(null)
  const [apiState, setApiState] = useState<'checking' | 'online' | 'error'>('checking')
  const [reloadKey, setReloadKey] = useState(0)
  const [showForm, setShowForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [pendingDevice, setPendingDevice] = useState<string | null>(null)
  const [actionError, setActionError] = useState('')

  useEffect(() => {
    let active = true

    Promise.all([
      apiGet<HealthResponse>('/health'),
      apiGet<Device[]>('/devices'),
      apiGet<Alert[]>('/alerts'),
    ]).then(([health, nextDevices, nextAlerts]) => {
      if (active) {
        setApiState(health.status === 'ok' ? 'online' : 'error')
        setDevices(nextDevices)
        setAlerts(nextAlerts)
        setActionError('')
      }
      })
      .catch((error: unknown) => {
        if (active) {
          setApiState('error')
          setActionError(error instanceof Error ? error.message : 'Unable to load dashboard data')
        }
      })

    return () => {
      active = false
    }
  }, [reloadKey])

  async function registerDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitting(true)
    setActionError('')
    const values = new FormData(event.currentTarget)

    try {
      await apiPost<Device>('/devices', {
        device_id: values.get('device_id'),
        name: values.get('name'),
        device_type: values.get('device_type'),
        ip_address: values.get('ip_address'),
        status: values.get('status'),
      })
      setShowForm(false)
      setReloadKey((key) => key + 1)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Could not register device')
    } finally {
      setSubmitting(false)
    }
  }

  async function toggleDeviceStatus(device: Device) {
    setPendingDevice(device.device_id)
    setActionError('')

    try {
      await apiPatch<Device>(`/devices/${encodeURIComponent(device.device_id)}/status`, {
        status: device.status === 'online' ? 'offline' : 'online',
      })
      setReloadKey((key) => key + 1)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Could not update device status')
    } finally {
      setPendingDevice(null)
    }
  }

  const onlineCount = devices?.filter((device) => device.status === 'online').length ?? 0
  const offlineCount = devices?.length ? devices.length - onlineCount : 0

  return (
    <main className="app-shell" id="overview">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="NetPulse overview">
          <span className="brand-mark" aria-hidden="true">N</span>
          <span>NetPulse</span>
        </a>
        <p className="nav-label">WORKSPACE</p>
        <nav className="navigation" aria-label="Main navigation">
          <a className="nav-link nav-link--active" href="#overview">Overview</a>
          <a className="nav-link" href="#devices">Devices<span>{devices?.length ?? '—'}</span></a>
          <a className="nav-link" href="#alerts">Alerts<span>{alerts?.length ?? '—'}</span></a>
        </nav>
        <div className="sidebar-foot">
          <span className={`health-dot health-dot--${apiState}`} aria-hidden="true" />
          <span>{apiState === 'online' ? 'Connected to API' : apiState === 'error' ? 'API unavailable' : 'Connecting'}</span>
        </div>
      </aside>

      <section className="main-panel">
        <header className="page-header">
          <div>
            <p className="eyebrow">MONITORING / OVERVIEW</p>
            <h1>Network overview</h1>
            <p className="page-subtitle">A live view of registered infrastructure and recent events.</p>
          </div>
          <div className="header-actions">
            <span className={`connection-chip connection-chip--${apiState}`} role="status">
              <span className="health-dot" aria-hidden="true" />
              {apiState === 'online' ? 'All systems connected' : apiState === 'error' ? 'Connection issue' : 'Connecting'}
            </span>
            <button className="button button--quiet" type="button" onClick={() => setReloadKey((key) => key + 1)}>
              Refresh
            </button>
            <button className="button button--primary" type="button" onClick={() => setShowForm((open) => !open)}>
              {showForm ? 'Close form' : 'Add device'}
            </button>
          </div>
        </header>

        {actionError && <p className="notice" role="alert">{actionError}</p>}

        <section className="metrics" aria-label="Device summary">
          <article className="metric metric--total">
            <span className="metric-label">Registered devices</span>
            <strong>{devices?.length ?? '—'}</strong>
            <span className="metric-note">Across your network</span>
          </article>
          <article className="metric metric--online">
            <span className="metric-label">Online</span>
            <strong>{devices ? onlineCount : '—'}</strong>
            <span className="metric-note">Reporting normally</span>
          </article>
          <article className="metric metric--offline">
            <span className="metric-label">Offline</span>
            <strong>{devices ? offlineCount : '—'}</strong>
            <span className="metric-note">Needs attention</span>
          </article>
          <article className="metric metric--alerts">
            <span className="metric-label">Recorded alerts</span>
            <strong>{alerts?.length ?? '—'}</strong>
            <span className="metric-note">Offline transitions</span>
          </article>
        </section>

        {showForm && (
          <section className="form-section" aria-labelledby="form-title">
            <div className="section-heading">
              <div>
                <p className="eyebrow">INVENTORY</p>
                <h2 id="form-title">Register a device</h2>
              </div>
            </div>
            <form className="device-form" onSubmit={registerDevice}>
              <label>Device name<input name="name" placeholder="Branch Router" required /></label>
              <label>Device ID<input name="device_id" placeholder="RTR-101" required /></label>
              <label>IP address<input name="ip_address" placeholder="192.168.10.1" inputMode="decimal" required /></label>
              <label>Type<select name="device_type" defaultValue="router"><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
              <label>Initial status<select name="status" defaultValue="online"><option value="online">Online</option><option value="offline">Offline</option></select></label>
              <button className="button button--primary form-submit" type="submit" disabled={submitting}>
                {submitting ? 'Registering…' : 'Register device'}
              </button>
            </form>
          </section>
        )}

        <section className="content-grid">
          <section className="inventory-section" id="devices" aria-labelledby="devices-title">
            <div className="section-heading">
              <div>
                <p className="eyebrow">YOUR NETWORK</p>
                <h2 id="devices-title">Device inventory</h2>
              </div>
              <span className="section-count">{devices?.length ?? 0} devices</span>
            </div>
            {devices === null ? (
              <p className="empty-state">Loading devices…</p>
            ) : devices.length === 0 ? (
              <div className="empty-state empty-state--welcome">
                <strong>Your inventory is ready.</strong>
                <span>Add your first router, switch, or server to start monitoring.</span>
                <button className="text-button" type="button" onClick={() => setShowForm(true)}>Register a device</button>
              </div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Device</th><th>Type</th><th>IP address</th><th>Status</th><th><span className="visually-hidden">Action</span></th></tr></thead>
                  <tbody>
                    {devices.map((device) => (
                      <tr key={device.device_id}>
                        <td><strong className="device-name">{device.name}</strong><span className="device-id">{device.device_id}</span></td>
                        <td className="capitalize">{device.device_type}</td>
                        <td className="ip-address">{device.ip_address}</td>
                        <td><span className={`status-badge status-badge--${device.status}`}><span className="status-dot" />{device.status}</span></td>
                        <td className="action-cell"><button className="text-button" type="button" disabled={pendingDevice === device.device_id} onClick={() => toggleDeviceStatus(device)}>{pendingDevice === device.device_id ? 'Updating…' : `Mark ${device.status === 'online' ? 'offline' : 'online'}`}</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="alerts-section" id="alerts" aria-labelledby="alerts-title">
            <div className="section-heading">
              <div>
                <p className="eyebrow">EVENT LOG</p>
                <h2 id="alerts-title">Recent alerts</h2>
              </div>
              <span className="alert-count">{alerts?.length ?? 0}</span>
            </div>
            {alerts === null ? (
              <p className="empty-state">Loading alerts…</p>
            ) : alerts.length === 0 ? (
              <p className="empty-state">No offline transitions recorded.</p>
            ) : (
              <ul className="alert-list">
                {alerts.slice().reverse().slice(0, 8).map((alert, index) => (
                  <li className="alert-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
                    <span className="alert-marker" aria-hidden="true">!</span>
                    <div className="alert-copy"><strong>{alert.device_id}</strong><span>{alert.message}</span><time dateTime={alert.timestamp}>{new Date(alert.timestamp).toLocaleString()}</time></div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </section>
        <footer className="page-footer">NetPulse <span>·</span> Device status is updated manually through the inventory.</footer>
      </section>
    </main>
  )
}

export default App
