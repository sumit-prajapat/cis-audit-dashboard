import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import AuthPage from '../components/AuthPage'
import NewPassword from '../components/NewPassword'
import { Button, Notice } from '../components/ui'
import { confirmPasswordReset } from '../api'
import { useAction } from '../hooks/useAction'

export default function ResetPassword() {
  const { token } = useParams()
  const [password, setPassword] = useState('')
  const [done, setDone] = useState(false)
  const submit = useAction(async event => {
    event.preventDefault()
    await confirmPasswordReset(token, password)
    setDone(true)
  })

  return (
    <AuthPage title="Choose a new password" footer={!done && <Link className="link" to="/forgot-password">Request a new link</Link>}>
      {done ? (
        <div className="space-y-5">
          <Notice kind="success">Your password has been changed, and every device has been signed out.</Notice>
          <Link className="btn btn-primary w-full" to="/login">Sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit.run} className="space-y-5">
          <Notice kind="error">{submit.error}</Notice>
          <NewPassword label="New password" autoFocus value={password} onChange={setPassword} />
          <Button type="submit" busy={submit.busy} className="w-full">Change password</Button>
        </form>
      )}
    </AuthPage>
  )
}
