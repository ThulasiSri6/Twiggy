import { useEffect, useState } from 'react'

export default function App() {
  const [status, setStatus] = useState('Checking API')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 5000)
    let active = true

    async function checkHealth() {
      setStatus('Checking API')
      try {
        const response = await fetch('/api/health', { signal: controller.signal })
        if (!response.ok || (await response.json()).status !== 'ok') {
          throw new Error('Health check failed')
        }
        if (active) setStatus('API online')
      } catch {
        if (active) setStatus('API unavailable')
      } finally {
        clearTimeout(timer)
      }
    }

    checkHealth()
    return () => {
      active = false
      clearTimeout(timer)
      controller.abort()
    }
  }, [attempt])

  return (
    <main>
      <svg aria-hidden="true" width="106" height="90" viewBox="0 0 106 90"
           fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round">
        <path d="M11 45h84c-2 22-19 34-42 34S13 67 11 45Z" fill="currentColor" />
        <path d="M36 84h34M35 34c-9-10 9-11 0-22m17 22c-9-10 9-11 0-27" />
        <path d="M70 35q1-19 20-19-1 19-20 19Z" fill="#648243" stroke="none" />
        <path d="M26 55q5 9 16 12" stroke="white" />
      </svg>
      <h1>Twiggy Genie</h1>
      <p>Development preview · Phase 1</p>
      <div className="connection">
        <span role="status" data-online={status === 'API online'}>{status}</span>
        <button onClick={() => setAttempt(n => n + 1)} disabled={status === 'Checking API'}>
          Check again
        </button>
      </div>
    </main>
  )
}
