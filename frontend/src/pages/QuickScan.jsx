import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download, Loader2 } from 'lucide-react'
import CopyField from '../components/CopyField'
import { Button, Load, Notice, PageHeader } from '../components/ui'
import { apiOrigin, createScannerToken, get, publicUrl } from '../api'
import { clearCache } from '../api/cache'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { formatDateTime } from '../lib/format'

const POLL_EVERY = 10_000
const SYSTEMS = [['windows', 'Windows'], ['linux', 'Linux']]

function Step({ number, title, children }) {
  return (
    <li className="grid grid-cols-[2rem_1fr] gap-x-4 border-b border-line px-5 py-6 last:border-0">
      <span className="num flex h-8 w-8 items-center justify-center rounded-full bg-accent text-sm font-semibold text-accent-ink" aria-hidden>{number}</span>
      <div className="min-w-0 space-y-3"><h2 className="mt-0.5">{title}</h2>{children}</div>
    </li>
  )
}

/** Watches for the first scan that arrives after the token was created. */
function useNewScan(active) {
  const [scan, setScan] = useState(null)
  const known = useRef(null)
  useEffect(() => {
    if (!active || scan) return undefined
    let stopped = false
    const check = async () => {
      try {
        const [newest] = await get('/api/scans?limit=1')
        if (stopped) return
        if (known.current === null) known.current = newest?.id || ''
        else if (newest && newest.id !== known.current) { clearCache(); setScan(newest) }
      } catch { /* try again next time */ }
    }
    check()
    const timer = setInterval(() => { if (!document.hidden) check() }, POLL_EVERY)
    const onFocus = () => check()
    window.addEventListener('focus', onFocus)
    return () => { stopped = true; clearInterval(timer); window.removeEventListener('focus', onFocus) }
  }, [active, scan])
  return scan
}

export default function QuickScan() {
  const { canScan } = useSession()
  const info = useApi('/downloads/info')
  const [system, setSystem] = useState(/linux/i.test(navigator.userAgent) ? 'linux' : 'windows')
  const [token, setToken] = useState(null)
  const create = useAction(async () => setToken(await createScannerToken()))
  const scan = useNewScan(Boolean(token))

  if (!canScan) {
    return (
      <>
        <PageHeader title="Scan a device" />
        <Notice kind="info">Your role can see results but cannot upload scans. Ask an admin of your organization to change your role.</Notice>
      </>
    )
  }

  // Quoted, so that the address is always passed as one argument
  const address = ` --api-url "${apiOrigin()}"`
  return (
    <>
      <PageHeader title="Scan a device">
        The scanner reads security settings, uploads the results to your organization, and changes nothing on the device. It takes about a minute.
      </PageHeader>
      <Load from={info}>
        {downloads => {
          const exe = system === 'windows' && downloads.windows.available
          return (
            <>
              <div role="group" aria-label="Operating system" className="mb-4 flex w-fit rounded-md border border-line bg-panel p-1">
                {SYSTEMS.map(([key, label]) => (
                  <button key={key} onClick={() => setSystem(key)} aria-pressed={system === key}
                    className={`rounded px-4 py-1.5 text-sm font-medium ${system === key ? 'bg-accent text-accent-ink' : 'text-soft hover:text-ink'}`}>{label}</button>
                ))}
              </div>
              <ol className="panel max-w-3xl">
                <Step number={1} title="Download the scanner on the device you want to check">
                  {exe ? (
                    <>
                      <a className="btn btn-primary" href={publicUrl(downloads.windows.download_url)}><Download size={17} aria-hidden />Download for Windows ({Math.round(downloads.windows.size_mb)} MB)</a>
                      <p className="text-sm text-soft">
                        Windows may warn that the publisher is unknown because the file is not signed. Choose "More info", then "Run anyway". You can also
                        {' '}<a className="link" href={publicUrl(downloads.python.download_url)}>download the Python source</a> and read it before you run it.
                      </p>
                    </>
                  ) : (
                    <>
                      <a className="btn btn-primary" href={publicUrl(downloads.python.download_url)}><Download size={17} aria-hidden />Download the scanner (zip)</a>
                      <p className="text-sm text-soft">Unpack it first. It needs Python 3.8 or later and the requests package.</p>
                    </>
                  )}
                </Step>

                <Step number={2} title="Create a scanner token">
                  <p className="text-soft">The token connects the scan to your organization. It can upload scans and do nothing else, and it expires after a day.</p>
                  {token ? (
                    <>
                      <CopyField label="Scanner token" value={token.token} secret />
                      <p className="text-sm text-soft">Valid until {formatDateTime(token.expires_at)}.</p>
                    </>
                  ) : <Button busy={create.busy} onClick={create.run}>Create token</Button>}
                  <Notice kind="error">{create.error}</Notice>
                </Step>

                <Step number={3} title="Run the scanner">
                  {exe ? (
                    <>
                      <p className="text-soft">Right-click the file and choose "Run as administrator", so that it can read every setting. Paste the token when it asks.</p>
                      <details className="text-sm">
                        <summary className="w-fit cursor-pointer text-soft hover:text-ink">Run it from a terminal instead</summary>
                        <div className="mt-2"><CopyField label="Command" value={`.\\cis-scanner-windows.exe${address}`} /></div>
                      </details>
                    </>
                  ) : system === 'windows' ? (
                    <><p className="text-soft">Open a terminal as administrator in the unpacked folder. Paste the token when the scanner asks.</p>
                      <CopyField label="Command" value={`py -m pip install requests; py launcher.py${address}`} /></>
                  ) : (
                    <><p className="text-soft">Run this in the unpacked folder. It uses sudo so that it can read every setting. Paste the token when the scanner asks.</p>
                      <CopyField label="Install command" value="sudo apt install -y python3-requests" />
                      <CopyField label="Scan command" value={`sudo python3 launcher.py${address}`} /></>
                  )}
                </Step>

                <Step number={4} title="See the results">
                  {scan ? (
                    <Notice kind="success" action={<Link className="link" to={`/scans/${scan.id}`}>View results</Link>}>
                      Results from {scan.hostname} have arrived. Score: {Math.round(scan.score)}%.
                    </Notice>
                  ) : token ? (
                    <p className="flex items-center gap-2 text-soft" role="status"><Loader2 size={16} className="animate-spin" aria-hidden />Waiting for the scan. This page updates by itself.</p>
                  ) : <p className="text-soft">They appear here when the scanner has finished.</p>}
                </Step>
              </ol>
            </>
          )
        }}
      </Load>
    </>
  )
}
