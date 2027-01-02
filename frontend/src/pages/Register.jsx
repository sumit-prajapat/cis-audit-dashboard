import { useState } from 'react'
import { Link } from 'react-router-dom'
import AuthPage from '../components/AuthPage'
import NewPassword from '../components/NewPassword'
import { Button, Field, Notice } from '../components/ui'
import { register } from '../api'
import { useAction } from '../hooks/useAction'
import { useSession } from '../hooks/useSession'

export default function Register() {
  const { signIn } = useSession()
  const [form, setForm] = useState({ full_name: '', org_name: '', email: '', password: '' })
  const set = key => event => setForm(current => ({ ...current, [key]: event.target.value }))
  const submit = useAction(async event => {
    event.preventDefault()
    await signIn(await register({ ...form, email: form.email.trim() }))
  })

  return (
    <AuthPage title="Create an account" intro="Check your devices against CIS Benchmark settings and see what to fix."
      footer={<>Already have an account? <Link className="link" to="/login">Sign in</Link></>}>
      <form onSubmit={submit.run} className="space-y-5">
        <Notice kind="error">{submit.error}</Notice>
        <Field label="Your name" autoComplete="name" required autoFocus maxLength={120} value={form.full_name} onChange={set('full_name')} />
        <Field label="Organization name" autoComplete="organization" required maxLength={120} value={form.org_name} onChange={set('org_name')} />
        <Field label="Work email" type="email" autoComplete="email" required value={form.email} onChange={set('email')} />
        <NewPassword value={form.password} onChange={password => setForm(current => ({ ...current, password }))} />
        <Button type="submit" busy={submit.busy} className="w-full">Create account</Button>
      </form>
    </AuthPage>
  )
}
