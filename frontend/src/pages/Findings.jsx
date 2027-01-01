import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import { Empty, Load, PageHeader, Severity, Status } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { SEVERITIES, areaOf, count } from '../lib/format'

function Finding({ finding, open, onToggle }) {
  const panelId = `finding-${finding.check_id}`
  return (
    <li className="border-b border-line last:border-0" id={finding.check_id}>
      <h2 className="text-base">
        <button onClick={onToggle} aria-expanded={open} aria-controls={panelId}
          className="grid w-full grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-5 py-3.5 text-left hover:bg-sunken md:grid-cols-[1fr_7rem_10rem_1.25rem]">
          <span>
            <span className="block">{finding.title}</span>
            <span className="text-sm font-normal text-soft">{areaOf(finding.check_id)}, {finding.check_id}</span>
          </span>
          <span className="text-sm font-normal"><Severity value={finding.severity} /></span>
          <span className="num text-sm font-normal text-soft">
            {[finding.failing_devices && `Fails on ${finding.failing_devices}`, finding.warning_devices && `warns on ${finding.warning_devices}`]
              .filter(Boolean).join(', ').replace(/^w/, 'W')}
          </span>
          <ChevronDown size={18} aria-hidden className={`hidden text-soft transition-transform md:block ${open ? 'rotate-180' : ''}`} />
        </button>
      </h2>
      {open && (
        <div id={panelId} className="grid gap-x-10 gap-y-5 bg-sunken px-5 py-5 md:grid-cols-2">
          <div>
            <h3 className="mb-1.5 text-sm">How to fix</h3>
            <p className="whitespace-pre-line break-words">{finding.remediation || 'The scanner gave no instructions for this check.'}</p>
          </div>
          <div>
            <h3 className="mb-1.5 text-sm">Affected devices</h3>
            <ul className="space-y-1.5">
              {finding.devices.map(device => (
                <li key={device.device_id} className="flex items-center justify-between gap-4">
                  <Link className="link truncate" to={`/scans/${device.scan_id}`}>{device.hostname}</Link>
                  <span className="text-sm"><Status value={device.status} /></span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </li>
  )
}

export default function Findings() {
  const overview = useApi('/api/analytics/overview?days=30')
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const open = params.get('check')
  const severity = params.get('severity') || ''
  const ready = Boolean(overview.data)

  const update = (key, value) => setParams(current => {
    if (value) current.set(key, value)
    else current.delete(key)
    return current
  }, { replace: true })

  // A link from the overview points at one finding
  useEffect(() => {
    if (ready && open) document.getElementById(open)?.scrollIntoView({ block: 'nearest' })
  }, [ready]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <PageHeader title="Findings">Checks that fail or give a warning in the latest scan of each device. Failures come first, most severe at the top. Each title describes how the setting should be.</PageHeader>
      <Load from={overview}>
        {data => {
          const words = search.trim().toLowerCase()
          const shown = data.findings.filter(finding =>
            (!severity || finding.severity === severity)
            && `${finding.title} ${finding.check_id} ${areaOf(finding.check_id)} ${finding.devices.map(d => d.hostname).join(' ')}`.toLowerCase().includes(words))
          return (
            <>
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <input type="search" className="input sm:max-w-xs" placeholder="Search checks or devices" aria-label="Search findings"
                  value={search} onChange={event => setSearch(event.target.value)} />
                <select className="input w-auto" aria-label="Severity" value={severity} onChange={event => update('severity', event.target.value)}>
                  <option value="">All severities</option>
                  {SEVERITIES.map(key => <option key={key} value={key}>{key[0].toUpperCase() + key.slice(1)}</option>)}
                </select>
                <span className="text-sm text-soft" role="status">{count(shown.length, 'finding')}</span>
              </div>
              <div className="panel">
                {shown.length ? (
                  <ul>{shown.map(finding => (
                    <Finding key={finding.check_id} finding={finding} open={open === finding.check_id}
                      onToggle={() => update('check', open === finding.check_id ? '' : finding.check_id)} />
                  ))}</ul>
                ) : data.findings.length ? <Empty title="No findings match">Change the search or the severity.</Empty>
                  : data.devices.scanned ? <Empty title="Nothing to fix">Every check passed in the latest scans.</Empty>
                    : <Empty title="No findings yet" action={<Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>Scan a device to see what needs fixing.</Empty>}
              </div>
            </>
          )
        }}
      </Load>
    </>
  )
}
