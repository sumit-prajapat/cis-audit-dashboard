import { useEffect, useId, useRef } from 'react'
import { AlertTriangle, CheckCircle2, Info, Loader2, X, XCircle } from 'lucide-react'
import { errorMessage } from '../api'
import Mark from './Mark'

const cx = (...names) => names.filter(Boolean).join(' ')

export function PageHeader({ title, heading = title, children, actions }) {
  useEffect(() => { document.title = `${title} | CIS Audit` }, [title])
  return (
    <header className="mb-8 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
      <div>
        <h1>{heading}</h1>
        {children && <div className="mt-2 max-w-prose text-soft">{children}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

/** A titled part of a page. */
export function Section({ title, aside, children, className }) {
  return (
    <section className={className}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2>{title}</h2>
        {aside && <div className="text-sm text-soft">{aside}</div>}
      </div>
      {children}
    </section>
  )
}

/** One subject of a settings page: what it is on the left, its controls on the right. */
export function SettingsGroup({ title, about, children }) {
  return (
    <section className="grid gap-x-12 gap-y-4 border-t border-line py-8 lg:grid-cols-[17rem_minmax(0,1fr)]">
      <div>
        <h2>{title}</h2>
        {about && <p className="mt-1 max-w-prose text-sm text-soft">{about}</p>}
      </div>
      <div className="min-w-0 space-y-4">{children}</div>
    </section>
  )
}

/** A few choices that exclude each other. `options` is [[value, label]]. */
export function Segments({ label, options, value, onChange, className }) {
  return (
    <div role="group" aria-label={label} className={cx('flex w-fit rounded-md bg-line/60 p-0.5', className)}>
      {options.map(([key, text]) => (
        <button key={key} type="button" onClick={() => onChange(key)} aria-pressed={key === value}
          className={cx('min-h-8 flex-1 whitespace-nowrap rounded px-3 text-sm font-medium transition-colors', key === value ? 'bg-panel text-ink shadow-sm' : 'text-soft hover:text-ink')}>
          {text}
        </button>
      ))}
    </div>
  )
}

// Written out, because Tailwind leaves out classes whose full name it cannot find
const BUTTONS = { primary: 'btn-primary', quiet: 'btn-quiet', danger: 'btn-danger' }

export function Button({ variant = 'primary', busy, children, className, type = 'button', ...props }) {
  return (
    <button type={type} className={cx('btn', BUTTONS[variant], className)} aria-busy={busy || undefined}
      {...props} disabled={busy || props.disabled}>
      {busy && <Loader2 size={16} className="animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

const NOTICES = {
  error: ['border-fail/40 bg-fail/10', 'text-fail', XCircle],
  warning: ['border-warn/40 bg-warn/10', 'text-warn', AlertTriangle],
  success: ['border-pass/40 bg-pass/10', 'text-pass', CheckCircle2],
  info: ['border-accent/40 bg-accent/10', 'text-accent', Info],
}

export function Notice({ kind = 'info', children, action, className }) {
  if (!children) return null
  const [box, color, Icon] = NOTICES[kind]
  return (
    <div role={kind === 'error' ? 'alert' : 'status'} className={cx('flex flex-wrap items-start gap-3 rounded-md border px-4 py-3 text-sm text-ink', box, className)}>
      <Icon size={18} className={cx('mt-0.5 shrink-0', color)} aria-hidden />
      <div className="min-w-0 flex-1 break-words">{children}</div>
      {action}
    </div>
  )
}

/** Shows the right state of a useApi() result: loading, failed, or the page itself. */
export function Load({ from, skeleton = <Skeleton />, children }) {
  const results = [from].flat()
  const failed = results.find(result => result.error)
  const notice = failed && (
    <Notice kind="error" className="mb-5" action={<button className="link" onClick={() => results.forEach(r => r.reload())}>Try again</button>}>
      {errorMessage(failed.error)}{results.every(r => r.data) && ' The figures below may be out of date.'}
    </Notice>
  )
  if (results.some(result => result.loading)) return skeleton
  return <>{notice}{results.every(result => result.data) && children(...results.map(result => result.data))}</>
}

export function Skeleton({ rows = 5 }) {
  return (
    <div className="space-y-5 pt-1" role="status" aria-label="Loading">
      <div className="skeleton h-8 w-1/3" />
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton h-4" style={{ width: `${92 - i * 9}%` }} />)}
    </div>
  )
}

export function Empty({ title, children, action }) {
  return (
    <div className="rounded-lg bg-sunken px-6 py-8">
      <h2>{title}</h2>
      {children && <p className="mt-1 max-w-prose text-soft">{children}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

/** A labelled form control. Pass `as="select"` for a list. */
export function Field({ label, hint, as: Control = 'input', className, ...props }) {
  const id = useId()
  return (
    <div className={className}>
      <label htmlFor={id} className="label">{label}</label>
      <Control id={id} className="input" aria-describedby={hint ? `${id}-hint` : undefined} {...props} />
      {hint && <p id={`${id}-hint`} className="mt-1.5 text-sm text-soft">{hint}</p>}
    </div>
  )
}

export function Dialog({ open, onClose, title, children, className = 'max-w-lg' }) {
  const ref = useRef(null)
  const titleId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (open && !dialog.open) {
      dialog.showModal() // focuses the first control, which is the Close button
      dialog.querySelector('input, select, textarea')?.focus()
    }
    if (!open && dialog.open) dialog.close()
  }, [open])
  return (
    <dialog ref={ref} aria-labelledby={titleId} onClose={onClose}
      onClick={event => { if (event.target === ref.current) onClose() }}
      className={cx('m-auto w-[calc(100%-2rem)] rounded-lg border border-line bg-panel p-0 shadow-xl', className)}>
      {open && (
        <div className="p-6">
          <div className="mb-4 flex items-start justify-between gap-4">
            <h2 id={titleId}>{title}</h2>
            <button onClick={onClose} aria-label="Close" className="-m-2 rounded p-2 text-soft hover:text-ink"><X size={18} /></button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  )
}

/** Ask before doing something that is hard to undo. `request` is null or {title, body, confirm, run, variant}. */
export function ConfirmDialog({ request, onClose, busy, error }) {
  return (
    <Dialog open={Boolean(request)} onClose={onClose} title={request?.title} className="max-w-md">
      <p className="text-soft">{request?.body}</p>
      <Notice kind="error" className="mt-4">{error}</Notice>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="quiet" onClick={onClose}>Cancel</Button>
        <Button variant={request?.variant || 'danger'} busy={busy} onClick={request?.run}>{request?.confirm}</Button>
      </div>
    </Dialog>
  )
}

// ── Results ───────────────────────────────────────────────
export const STATUS = {
  PASS: { label: 'Passed', text: 'text-pass' },
  FAIL: { label: 'Failed', text: 'text-fail' },
  WARN: { label: 'Warning', text: 'text-warn' },
  SKIP: { label: 'Skipped', text: 'text-soft' },
}

export function Status({ value, children }) {
  const { label, text } = STATUS[value] || STATUS.SKIP
  return <span className={cx('inline-flex items-center gap-2 whitespace-nowrap font-medium', text)}><Mark status={value} />{children || label}</span>
}

const SEVERITY = { critical: 'font-semibold text-fail', high: 'font-normal text-fail', medium: 'font-normal text-ink', low: 'font-normal text-soft' }

export function Severity({ value }) {
  const key = value?.toLowerCase()
  return <span className={cx('whitespace-nowrap text-sm capitalize', SEVERITY[key])}>{key || 'Unknown'}</span>
}

export function Score({ value }) {
  if (value == null) return <span className="text-soft">Not scored</span>
  return <span className="num font-semibold">{Math.round(value)}%</span>
}
