import { useState } from 'react'
import { Field } from './ui'

/** Asks for the code from an authenticator app, or for a recovery code when the phone is not at hand. */
export default function SignInCode({ value, onChange }) {
  const [recovery, setRecovery] = useState(false)
  const swap = () => { onChange(''); setRecovery(!recovery) }
  return (
    <div>
      {recovery ? (
        <Field key="recovery" label="Recovery code" required autoFocus autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={40} value={value}
          hint="One of the codes you saved when you turned on two-factor sign-in. Each works once." onChange={event => onChange(event.target.value)} />
      ) : (
        <Field key="app" label="Code" required autoFocus autoComplete="one-time-code" inputMode="numeric" pattern="\s*\d{3}\s*\d{3}\s*" title="6 digits" maxLength={9} value={value}
          hint="The 6 digits that your authenticator app shows for CIS Audit." onChange={event => onChange(event.target.value)} />
      )}
      <button type="button" className="link mt-3 text-sm" onClick={swap}>{recovery ? 'Use my authenticator app' : 'Use a recovery code'}</button>
    </div>
  )
}
