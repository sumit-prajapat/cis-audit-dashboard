import { useState } from 'react'
import CopyField from './CopyField'
import { Button, Dialog, Field, Load, Notice, SettingsGroup } from './ui'
import * as api from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { count, formatDate } from '../lib/format'

const password = (value, onChange) => (
  <Field label="Password" type="password" autoComplete="current-password" required value={value} onChange={event => onChange(event.target.value)} />
)

/** Password, then the QR code, then the recovery codes. */
function TurnOn({ finish }) {
  const { user } = useSession()
  const [secret, setSecret] = useState('')
  const [code, setCode] = useState('')
  const [setup, setSetup] = useState(null)
  const start = useAction(async event => { event.preventDefault(); setSetup(await api.setUpTwoFactor(secret)) })
  const enable = useAction(async event => { event.preventDefault(); finish((await api.enableTwoFactor(code)).recovery_codes) })

  if (!setup) {
    return (
      <form onSubmit={start.run} className="space-y-4">
        <p className="text-soft">You need an authenticator app on your phone, such as Google Authenticator, Microsoft Authenticator or 1Password.</p>
        <input type="text" autoComplete="username" value={user.email} readOnly hidden />
        {password(secret, setSecret)}
        <Notice kind="error">{start.error}</Notice>
        <Button type="submit" busy={start.busy}>Continue</Button>
      </form>
    )
  }
  return (
    <form onSubmit={enable.run} className="space-y-4">
      <p>Scan this with your authenticator app.</p>
      <img src={setup.qr_code} alt="QR code for your authenticator app" width={200} height={200} className="rounded border border-line bg-white" />
      <div>
        <p className="mb-1.5 text-sm text-soft">Cannot scan it? Enter this key in the app instead:</p>
        <CopyField label="Key for the authenticator app" value={setup.secret} />
      </div>
      <Field label="Code from the app" required autoFocus autoComplete="one-time-code" inputMode="numeric" maxLength={9} value={code}
        hint="Your other devices will be signed out." onChange={event => setCode(event.target.value)} />
      <Notice kind="error">{enable.error}</Notice>
      <Button type="submit" busy={enable.busy}>Turn on</Button>
    </form>
  )
}

/** The codes are shown once. The server only keeps their hashes. */
function RecoveryCodes({ codes, close }) {
  const { user } = useSession()
  const [saved, setSaved] = useState(false)
  const text = `CIS Audit recovery codes for ${user.email}\nEach code works once.\n\n${codes.join('\n')}\n`
  const download = () => {
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([text], { type: 'text/plain' })), download: 'cis-audit-recovery-codes.txt' })
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000)
  }
  const copy = useAction(async () => { await navigator.clipboard.writeText(text) })
  return (
    <div className="space-y-4">
      <p>If you lose your phone, each of these codes signs you in once. Keep them somewhere safe. They are not shown again.</p>
      <ol className="grid gap-x-6 gap-y-1 rounded-md bg-sunken p-4 font-mono text-sm sm:grid-cols-2">{codes.map(code => <li key={code}>{code}</li>)}</ol>
      <div className="flex flex-wrap gap-2">
        <Button variant="quiet" onClick={download}>Download</Button>
        <Button variant="quiet" onClick={copy.run}>Copy</Button>
      </div>
      <Notice kind="error">{copy.error && 'The browser did not allow copying. Download the codes instead.'}</Notice>
      <label className="flex items-center gap-2"><input type="checkbox" className="h-4 w-4 accent-accent" checked={saved} onChange={event => setSaved(event.target.checked)} />I have saved these codes</label>
      <Button disabled={!saved} onClick={close}>Done</Button>
    </div>
  )
}

function Confirm({ intro, label, danger, action }) {
  const { user } = useSession()
  const [form, setForm] = useState({ password: '', code: '' })
  const submit = useAction(async event => { event.preventDefault(); await action(form) })
  return (
    <form onSubmit={submit.run} className="space-y-4">
      <p className="text-soft">{intro}</p>
      <input type="text" autoComplete="username" value={user.email} readOnly hidden />
      {password(form.password, value => setForm({ ...form, password: value }))}
      <Field label="Code" required autoComplete="one-time-code" maxLength={40} value={form.code} hint="From your authenticator app, or a recovery code."
        onChange={event => setForm({ ...form, code: event.target.value })} />
      <Notice kind="error">{submit.error}</Notice>
      <Button type="submit" variant={danger ? 'danger' : 'primary'} busy={submit.busy}>{label}</Button>
    </form>
  )
}

/** The whole setup on a page of its own, for people who have to turn it on. */
export function TwoFactorSetup({ onDone }) {
  const [codes, setCodes] = useState(null)
  return codes ? <RecoveryCodes codes={codes} close={onDone} /> : <TurnOn finish={setCodes} />
}

const TITLES = { on: 'Turn on two-factor sign-in', codes: 'Save your recovery codes', replace: 'Create new recovery codes', off: 'Turn off two-factor sign-in' }

export default function TwoFactor({ onTurnedOn }) {
  const { user } = useSession()
  const status = useApi('/auth/two-factor')
  const [step, setStep] = useState(null) // null or a key of TITLES
  const [codes, setCodes] = useState([])
  const showCodes = async next => { setCodes(next); setStep('codes'); await status.reload() }
  const close = () => { setStep(null); setCodes([]) }

  return (
    <Load from={status}>
      {({ enabled, enabled_at, recovery_codes_left: left, required }) => (
        <SettingsGroup title="Two-factor sign-in" about="A stolen password is then not enough to get in.">
          {enabled ? (
            <div className="space-y-4">
              <p>On since {formatDate(enabled_at)}. Signing in needs your password and a code from your authenticator app. You have {count(left, 'recovery code')} left.{required && ` Your organization requires it, so it cannot be turned off. ${user.role === 'owner' ? 'To move to a new phone, make it optional under Sign-in rule first.' : 'To move to a new phone, ask an owner or admin to reset it.'}`}</p>
              {left < 3 && <Notice kind="warning">Create new recovery codes, so that you can still sign in if you lose your phone.</Notice>}
              <div className="flex flex-wrap gap-2">
                <Button variant="quiet" onClick={() => setStep('replace')}>Create new recovery codes</Button>
                {!required && <Button variant="danger" onClick={() => setStep('off')}>Turn off</Button>}
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <p>Off. Turn it on to be asked for a code from your phone as well as your password.</p>
              <Button onClick={() => setStep('on')}>Turn on</Button>
            </div>
          )}
          <Dialog open={Boolean(step)} onClose={close} title={TITLES[step]}>
            {step === 'on' && <TurnOn finish={async next => { await showCodes(next); onTurnedOn() }} />}
            {step === 'codes' && <RecoveryCodes codes={codes} close={close} />}
            {step === 'replace' && <Confirm label="Create new codes" intro="The codes you have now stop working." action={async form => showCodes((await api.replaceRecoveryCodes(form)).recovery_codes)} />}
            {step === 'off' && <Confirm danger label="Turn off" intro="Your account will open with only your password." action={async form => { await api.disableTwoFactor(form); close(); await status.reload() }} />}
          </Dialog>
        </SettingsGroup>
      )}
    </Load>
  )
}
