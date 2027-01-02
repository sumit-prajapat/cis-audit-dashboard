import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import Mark from '../components/Mark'
import { Empty, Load, PageHeader, Severity, Status } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { areaOf, problemName } from '../lib/checks'
import { SEVERITIES, count } from '../lib/format'

const nameOf = finding => problemName(finding.check_id, finding.title, finding.failing_devices > 0)

function Finding({ finding, open, onToggle }) {
  const panelId = `finding-${finding.check_id}`
  return (
    <li className="border-b border-line last:border-0" id={finding.check_id}>
      <h2 className="text-[15px]">
        <button onClick={onToggle} aria-expanded={open} aria-controls={panelId}
          className={`grid w-full grid-cols-[18px_1fr_auto] gap-x-3 tint gap-y-1 py-3 text-left md:grid-cols-[18px_1fr_6rem_10rem_1.25rem] ${open ? 'tint-on' : ''}`}>
          <Mark status={finding.failing_devices ? 'FAIL' : 'WARN'} className="mt-0.5" />
          <span>
            <span className="block font-medium">{nameOf(finding)}</span>
            <span className="text-sm font-normal text-soft">{areaOf(finding.check_id)}, {finding.check_id}</span>
          </span>
          <Severity value={finding.severity} />
          <span className="num col-start-2 text-sm font-normal text-soft md:col-start-auto">
            {[finding.failing_devices && `${finding.failing_devices} failed`, finding.warning_devices && count(finding.warning_devices, 'warning')]
              .filter(Boolean).join(', ')}
          </span>
          <ChevronDown size={18} aria-hidden className={`hidden text-soft transition-transform md:block ${open ? 'rotate-180' : ''}`} />
        </button>
      </h2>
      {open && (
        <div id={panelId} className="grid gap-x-12 gap-y-5 tint tint-on pb-6 pl-[30px] pt-2 md:grid-cols-[1.4fr_1fr]">
          <div>
            <h3 className="mb-1">How to fix</h3>
            <p className="whitespace-pre-line break-words">{finding.remediation || 'The scanner gave no instructions for this check.'}</p>
          </div>
          <div>
            <h3 className="mb-1">Devices</h3>
            <ul className="space-y-1">
              {finding.devices.map(device => (
                <li key={device.device_id} className="flex items-center justify-between gap-4">
                  <Link className="link truncate" to={`/scans/${device.scan_id}#${finding.check_id}`}>{device.hostname}</Link>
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
      <PageHeader title="Findings">What failed or gave a warning in the latest scan of each device, most severe first</PageHeader>
      <Load from={overview}>
        {data => {
          const words = search.trim().toLowerCase()
          const shown = data.findings.filter(finding =>
            (!severity || finding.severity === severity)
            && `${nameOf(finding)} ${finding.title} ${finding.check_id} ${areaOf(finding.check_id)} ${finding.devices.map(d => d.hostname).join(' ')}`.toLowerCase().includes(words))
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
              <div>
                {shown.length ? (
                  <ul className="border-t border-line">{shown.map(finding => (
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
