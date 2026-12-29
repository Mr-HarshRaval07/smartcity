import { useEffect, useState } from 'react'

type Status = 'checking' | 'connected' | 'unavailable'

const messages: Record<Status, string> = {
  checking: 'Checking the server…',
  connected: 'Server and database are connected.',
  unavailable: 'The server or database is not available.',
}

export default function App() {
  const [status, setStatus] = useState<Status>('checking')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/health/', { signal: controller.signal })
      .then((response) => setStatus(response.ok ? 'connected' : 'unavailable'))
      .catch(() => {
        if (!controller.signal.aborted) setStatus('unavailable')
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="mx-auto max-w-xl p-8 text-slate-900">
      <h1 className="text-3xl font-semibold">SmartCity</h1>
      <p className="mt-2 text-slate-600">Civic complaint platform. Foundation build.</p>
      <p role="status" className="mt-6 rounded border border-slate-300 p-4">
        {messages[status]}
      </p>
    </main>
  )
}
