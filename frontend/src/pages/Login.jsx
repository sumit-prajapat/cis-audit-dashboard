import { useState } from 'react'
import { Link } from 'react-router-dom'
import AuthPage from '../components/AuthPage'
import SignInCode from '../components/SignInCode'
import { Button, Field, Notice } from '../components/ui'
import { login, loginTwoFactor } from '../api'
import { useAction } from '../hooks/useAction'
import { useSession } from '../hooks/useSession'

export default function Login() {
  const { signIn, expired } = useSession()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [challenge, setChallenge] = useState(null) // set when the password was right and a code is needed
  const [code, setCode] = useState('')

  const backToPassword = () => { setChallenge(null); setCode(''); setPassword('') }
  const submit = useAction(async event => {
    event.preventDefault()
    if (!challenge) {
      const answer = await login({ email: email.trim(), password, remember })
      if (answer.two_factor_required) return setChallenge(answer.challenge)
      return signIn(answer) // PublicOnly then opens the right page
    }
    try {
      return await signIn(await loginTwoFactor(challenge, code))
    } catch (error) {
      if (error.response?.status === 410) backToPassword()
      throw error
    }
  })

  if (challenge) {
    return (
      <AuthPage title="Enter your code" intro={`Signing in as ${email.trim()}.`}
        footer={<button className="link" onClick={() => { backToPassword(); submit.setError('') }}>Use a different account</button>}>
        <form onSubmit={submit.run} className="space-y-5">
          <Notice kind="error">{submit.error}</Notice>
          <SignInCode value={code} onChange={setCode} />
          <Button type="submit" busy={submit.busy} className="w-full">Sign in</Button>
        </form>
      </AuthPage>
    )
  }

  return (
    <AuthPage title="Sign in" footer={<>No account yet? <Link className="link" to="/register">Create one</Link></>}>
      <form onSubmit={submit.run} className="space-y-5">
        {submit.error ? <Notice kind="error">{submit.error}</Notice>
          : expired && <Notice kind="info">Your session has ended. Sign in again to continue.</Notice>}
        <Field label="Email" type="email" autoComplete="username" required autoFocus value={email} onChange={event => setEmail(event.target.value)} />
        <Field label="Password" type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)} />
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" className="h-4 w-4 accent-accent" checked={remember} onChange={event => setRemember(event.target.checked)} />Keep me signed in</label>
          <Link className="link" to="/forgot-password">Forgot password?</Link>
        </div>
        <Button type="submit" busy={submit.busy} className="w-full">Sign in</Button>
      </form>
    </AuthPage>
  )
}
