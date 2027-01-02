import { useState } from 'react'
import { Link } from 'react-router-dom'
import AuthPage from '../components/AuthPage'
import { Button, Field, Notice } from '../components/ui'
import { requestPasswordReset } from '../api'
import { useAction } from '../hooks/useAction'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [answer, setAnswer] = useState(null)
  const submit = useAction(async event => {
    event.preventDefault()
    setAnswer(await requestPasswordReset(email.trim()))
  })

  return (
    <AuthPage title="Reset your password" intro="Enter your email and we will send you a link to choose a new password."
      footer={<Link className="link" to="/login">Back to sign in</Link>}>
      {answer ? (
        <Notice kind="success">
          {answer.message} Check your spam folder if it does not arrive.
          {/* Only a development server returns the link itself */}
          {answer.reset_url && <p className="mt-2"><a className="link" href={answer.reset_url}>Open the reset link (development only)</a></p>}
        </Notice>
      ) : (
        <form onSubmit={submit.run} className="space-y-5">
          <Notice kind="error">{submit.error}</Notice>
          <Field label="Email" type="email" autoComplete="username" required autoFocus value={email} onChange={event => setEmail(event.target.value)} />
          <Button type="submit" busy={submit.busy} className="w-full">Send reset link</Button>
        </form>
      )}
    </AuthPage>
  )
}
