import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import AuthPage from '../components/AuthPage'
import NewPassword from '../components/NewPassword'
import SignInCode from '../components/SignInCode'
import { Button, Field, Notice } from '../components/ui'
import { acceptInvite, errorMessage } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { ROLES } from '../lib/format'

export default function InviteAccept() {
  const { token } = useParams()
  const navigate = useNavigate()
  const { signIn } = useSession()
  const invite = useApi(`/orgs/invite/${token}`)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [needsCode, setNeedsCode] = useState(false)
  const [code, setCode] = useState('')
  const submit = useAction(async event => {
    event.preventDefault()
    const answer = await acceptInvite(token, { full_name: name.trim(), password, code })
    if (answer.two_factor_required) return setNeedsCode(true)
    await signIn(answer)
    navigate('/dashboard', { replace: true })
  })

  if (invite.loading) return <AuthPage title="Invitation"><p role="status">Opening your invitation.</p></AuthPage>
  if (!invite.data) {
    return (
      <AuthPage title="This invitation cannot be used" footer={<Link className="link" to="/login">Go to sign in</Link>}>
        <Notice kind="error">{errorMessage(invite.error)}</Notice>
        <p className="mt-4 text-soft">Ask the person who invited you to send a new one.</p>
      </AuthPage>
    )
  }

  const { org_name, email, role, has_account } = invite.data
  return (
    <AuthPage title={`Join ${org_name}`} intro={`${ROLES[role]?.label || role} role. ${ROLES[role]?.can || ''}.`}>
      <form onSubmit={submit.run} className="space-y-5">
        <Notice kind="error">{submit.error}</Notice>
        <Field label="Email" type="email" autoComplete="username" readOnly value={email} />
        {needsCode ? <SignInCode value={code} onChange={setCode} /> : has_account ? (
          <Field label="Password" type="password" autoComplete="current-password" required autoFocus value={password}
            hint="You already have an account with this email. Enter its password to join." onChange={event => setPassword(event.target.value)} />
        ) : (
          <>
            <Field label="Your name" autoComplete="name" required autoFocus maxLength={120} value={name} onChange={event => setName(event.target.value)} />
            <NewPassword value={password} onChange={setPassword} />
          </>
        )}
        <Button type="submit" busy={submit.busy} className="w-full">Join organization</Button>
      </form>
    </AuthPage>
  )
}
