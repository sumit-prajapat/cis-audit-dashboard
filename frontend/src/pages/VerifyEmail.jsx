import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import AuthPage from '../components/AuthPage'
import { Notice } from '../components/ui'
import { errorMessage, verifyEmail } from '../api'
import { useSession } from '../hooks/useSession'

export default function VerifyEmail() {
  const { token } = useParams()
  const { status, refresh } = useSession()
  const [result, setResult] = useState(null)
  const sent = useRef(false)

  useEffect(() => {
    if (sent.current) return // the link works once, and React may run effects twice in development
    sent.current = true
    verifyEmail(token)
      .then(() => { setResult({ ok: true }); if (status === 'ready') refresh() })
      .catch(error => setResult({ error: errorMessage(error) }))
  }, [token, status, refresh])

  return (
    <AuthPage title="Confirm your email">
      <div className="space-y-5">
        {!result ? <p role="status">Checking the link.</p>
          : result.ok ? <Notice kind="success">Your email address is confirmed.</Notice>
            : <Notice kind="error">{result.error} You can request a new link in Settings.</Notice>}
        <Link className="btn btn-primary w-full" to="/">{status === 'ready' ? 'Open the dashboard' : 'Sign in'}</Link>
      </div>
    </AuthPage>
  )
}
