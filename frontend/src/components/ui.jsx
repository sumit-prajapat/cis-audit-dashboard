import { useEffect, useId, useRef } from 'react'
import { AlertTriangle, CheckCircle2, CircleSlash, Info, Loader2, X, XCircle } from 'lucide-react'
import { errorMessage } from '../api'
import { SEVERITIES } from '../lib/format'

const cx = (...names) => names.filter(Boolean).join(' ')

export function PageHeader({ title, children, actions }) {
  useEffect(() => { document.title = `${title} | CIS Audit` }, [title])
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div>
        <h1>{title}</h1>
        {children && <p className="mt-1 max-w-prose text-soft">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

export function Panel({ title, aside, children, className, flush }) {
  return (
    <section className={cx('panel', className)}>
      {title && (
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line px-5 py-3.5">
          <h2 className="text-base">{title}</h2>
          {aside && <div className="text-sm text-soft">{aside}</div>}
        </div>
      )}
      <div className={flush ? 'overflow-x-auto' : 'p-5'}>{children}</div>
    </section>
  )
}

export function Button({ variant = 'primary', busy, children, className, type = 'button', ...props }) {
  return (
    <button type={type} className={cx('btn', `btn-${variant}`, className)} aria-busy={busy || undefined}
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
    <div className="panel space-y-4 p-5" role="status" aria-label="Loading">
      <div className="skeleton h-6 w-1/3" />
      {Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton h-4" style={{ width: `${92 - i * 9}%` }} />)}
    </div>
  )
}

export function Empty({ title, children, action }) {
  return (
    <div className="px-5 py-12 text-center">
      <h2>{title}</h2>
      {children && <p className="mx-auto mt-1.5 max-w-md text-soft">{children}</p>}
      {action && <div className="mt-5 flex justify-center">{action}</div>}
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

/** Ask before doing something that is hard to undo. `request` is null or {title, body, confirm, run}. */
export function ConfirmDialog({ request, onClose, busy, error }) {
  return (
    <Dialog open={Boolean(request)} onClose={onClose} title={request?.title} className="max-w-md">
      <p className="text-soft">{request?.body}</p>
      <Notice kind="error" className="mt-4">{error}</Notice>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="quiet" onClick={onClose}>Cancel</Button>
        <Button variant="danger" busy={busy} onClick={request?.run}>{request?.confirm}</Button>
      </div>
    </Dialog>
  )
}

// ── Results ───────────────────────────────────────────────
export const STATUS = {
  PASS: { label: 'Passed', text: 'text-pass', mark: 'bg-pass-mark', Icon: CheckCircle2 },
  FAIL: { label: 'Failed', text: 'text-fail', mark: 'bg-fail-mark', Icon: XCircle },
  WARN: { label: 'Warning', text: 'text-warn', mark: 'bg-warn-mark', Icon: AlertTriangle },
  SKIP: { label: 'Skipped', text: 'text-soft', mark: 'bg-skip-mark', Icon: CircleSlash },
}

export function Status({ value }) {
  const { label, text, Icon } = STATUS[value] || STATUS.SKIP
  return (
    <span className={cx('inline-flex items-center gap-1.5 whitespace-nowrap font-medium', text)}>
      <Icon size={16} aria-hidden />{label}
    </span>
  )
}

const SEVERITY_COLOR = { critical: 'bg-fail-mark', high: 'bg-fail-mark', medium: 'bg-warn-mark', low: 'bg-skip-mark' }

/** Severity as a level out of four, so it can be read without color. */
export function Severity({ value }) {
  const key = value?.toLowerCase()
  const level = 4 - SEVERITIES.indexOf(key)
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className="flex items-end gap-0.5" aria-hidden>
        {[1, 2, 3, 4].map(step => (
          <span key={step} className={cx('w-1 rounded-sm', step <= level && level < 5 ? SEVERITY_COLOR[key] : 'bg-line')} style={{ height: 4 + step * 2 }} />
        ))}
      </span>
      <span className="capitalize">{key || 'Unknown'}</span>
    </span>
  )
}

/** Share of passed, failed, warning and skipped checks, with a legend that carries the numbers. */
export function ResultBar({ counts }) {
  const parts = ['PASS', 'WARN', 'FAIL', 'SKIP'].map(key => ({ key, n: counts[key] || 0, ...STATUS[key] })).filter(part => part.n)
  return (
    <div>
      <div className="flex h-3 gap-0.5" aria-hidden>
        {parts.map(part => <span key={part.key} title={`${part.label}: ${part.n}`} className={cx('min-w-1 rounded-sm', part.mark)} style={{ flexGrow: part.n, flexBasis: 0 }} />)}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {parts.map(part => (
          <li key={part.key} className="flex items-center gap-2">
            <span className={cx('h-2.5 w-2.5 rounded-sm', part.mark)} aria-hidden />
            <span className="text-soft">{part.label}</span><span className="num font-semibold">{part.n.toLocaleString()}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** A percentage with a thin bar. The number always comes first. */
export function Score({ value }) {
  if (value == null) return <span className="text-soft">Not scored</span>
  return (
    <span className="inline-flex items-center gap-3">
      <span className="num w-11 text-right font-semibold">{Math.round(value)}%</span>
      <span className="h-1.5 w-20 overflow-hidden rounded-full bg-line" aria-hidden>
        <span className="block h-full rounded-full bg-accent" style={{ width: `${value}%` }} />
      </span>
    </span>
  )
}
