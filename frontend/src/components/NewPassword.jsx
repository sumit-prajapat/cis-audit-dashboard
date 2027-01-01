import { Field } from './ui'

/** Asks for a new password. Keep the rules in step with validate_password_strength() in the backend. */
export default function NewPassword({ value, onChange, label = 'Password', ...props }) {
  return (
    <Field label={label} type="password" autoComplete="new-password" required minLength={12} value={value}
      hint="At least 12 characters, with upper and lower case letters, a number and a symbol."
      onChange={event => onChange(event.target.value)} {...props} />
  )
}
