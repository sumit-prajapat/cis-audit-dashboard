import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import Brand from './Brand'
import Mark from './Mark'
import { Severity } from './ui'
import { byArea, checkName, problemName } from '../lib/checks'

const PASSED = 'ACC-001 ACC-002 ACC-004 USR-001 USR-003 FW-001 FW-002 RDP-001 UPD-001 AV-001 AV-002 AUD-001 AUD-002 SVC-001 SVC-003 SEC-002 SEC-003 SEC-004'.split(' ')
const FAILED = [
  ['FW-003', 'critical', 'Disabled', 'Enabled'],
  ['ACC-003', 'high', '10 attempts', '1 to 5 attempts'],
  ['SEC-001', 'high', 'Not encrypted', 'Encrypted'],
]
const EXAMPLE = [
  ...PASSED.map(id => ({ check_id: `WIN-${id}`, status: 'PASS' })),
  ...['RDP-002', 'USR-002', 'SVC-002'].map(id => ({ check_id: `WIN-${id}`, status: 'WARN' })),
  ...FAILED.map(([id]) => ({ check_id: `WIN-${id}`, status: 'FAIL' })),
].sort((a, b) => a.check_id.localeCompare(b.check_id))

/** What a scan looks like, for someone who has not seen one yet. */
function ExampleScan() {
  return (
    <figure className="w-full max-w-xl">
      <div className="rounded-lg border border-line bg-panel p-8">
        <h2 className="text-xl leading-7">FINANCE-LAPTOP-07</h2>
        <p className="text-sm text-soft">Windows 11, {FAILED.length} of {EXAMPLE.length} checks failed</p>
        <dl className="mt-6 grid grid-cols-3 gap-x-6 gap-y-4">
          {byArea(EXAMPLE).map(([area, checks]) => (
            <div key={area}>
              <dt className="narrow text-sm text-soft">{area}</dt>
              <dd className="mt-1 flex gap-1.5">
                <span className="sr-only">{checks.filter(check => check.status === 'PASS').length} of {checks.length} passed</span>
                {checks.map(check => <span key={check.check_id} title={checkName(check.check_id)}><Mark status={check.status} /></span>)}
              </dd>
            </div>
          ))}
        </dl>
        <ul className="mt-7 border-t border-line">
          {FAILED.map(([id, severity, found, expected]) => (
            <li key={id} className="grid grid-cols-[1fr_auto] gap-x-4 border-b border-line py-3 last:border-0 last:pb-0">
              <span className="font-medium">{problemName(`WIN-${id}`, '', true)}</span><Severity value={severity} />
              <span className="text-sm text-soft">Found {found.toLowerCase()}, expected {expected.toLowerCase()}</span>
            </li>
          ))}
        </ul>
      </div>
      <figcaption className="mt-3 text-sm text-soft">Example results of one laptop</figcaption>
    </figure>
  )
}

/** Frame for the pages outside the app: sign-in, registration, invites and password reset. */
export default function AuthPage({ title, intro, children, footer }) {
  useEffect(() => { document.title = `${title} | CIS Audit` }, [title])
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(28rem,2fr)_3fr]">
      <div className="flex flex-col px-5 py-6 sm:px-10 sm:py-8">
        <Link to="/" className="self-start rounded"><Brand /></Link>
        <main className="mx-auto my-auto w-full max-w-sm py-12">
          <h1>{title}</h1>
          {intro && <p className="mt-2 text-soft">{intro}</p>}
          <div className="mt-7">{children}</div>
          {footer && <p className="mt-6 text-soft">{footer}</p>}
        </main>
      </div>
      <div className="hidden items-center justify-center bg-sunken p-12 lg:flex"><ExampleScan /></div>
    </div>
  )
}
