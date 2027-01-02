import { useState } from 'react'
import { Link } from 'react-router-dom'
import { TrendingDown, TrendingUp } from 'lucide-react'
import TrendChart from '../components/TrendChart'
import { Empty, Load, Notice, PageHeader, Panel, ResultBar, Score, Severity } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { SEVERITIES, count, formatAgo, formatDate, osName } from '../lib/format'

const RANGES = [7, 30, 90]

/** The state of the fleet in one sentence, worst news first. */
function posture({ devices, severity }) {
  const urgent = severity.critical + severity.high
  const open = SEVERITIES.reduce((sum, key) => sum + severity[key], 0)
  const fleet = count(devices.scanned, 'device')
  if (severity.critical) return `${count(severity.critical, 'critical problem')} to fix across ${fleet}`
  if (urgent) return `No critical problems. ${count(urgent, 'high-severity problem')} to fix across ${fleet}`
  if (open) return `Only medium and low-severity problems remain across ${fleet}`
  return `Every check passes on ${fleet}`
}

function ScoreChange({ data }) {
  if (data.score_change == null) return null
  const change = Math.round(data.score_change)
  if (!change) return <span className="text-soft">No change since {formatDate(data.score_change_since)}</span>
  const Icon = change > 0 ? TrendingUp : TrendingDown
  return (
    <span className="inline-flex items-center gap-1.5">
      <Icon size={17} className={change > 0 ? 'text-pass' : 'text-fail'} aria-hidden />
      <span>{change > 0 ? 'Up' : 'Down'} {count(Math.abs(change), 'point')} since {formatDate(data.score_change_since)}</span>
    </span>
  )
}

function FirstScan() {
  const { canScan } = useSession()
  return (
    <div className="panel">
      <Empty title="Scan your first device"
        action={canScan && <Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>
        {canScan
          ? 'The scanner reads security settings on a Windows or Linux computer and uploads the results here. It changes nothing on the device.'
          : 'Nobody has scanned a device yet. Results will appear here after the first scan.'}
      </Empty>
    </div>
  )
}

export default function Dashboard() {
  const [days, setDays] = useState(30)
  const overview = useApi(`/api/analytics/overview?days=${days}`)

  return (
    <>
      <PageHeader title="Overview" actions={
        <div role="group" aria-label="Time range" className="flex rounded-md border border-line bg-panel p-1">
          {RANGES.map(range => (
            <button key={range} onClick={() => setDays(range)} aria-pressed={days === range}
              className={`rounded px-3 py-1.5 text-sm font-medium ${days === range ? 'bg-accent text-accent-ink' : 'text-soft hover:text-ink'}`}>
              {range} days
            </button>
          ))}
        </div>
      } />
      <Load from={overview}>
        {data => (data.devices.scanned === 0 ? <FirstScan /> : (
          <div className="space-y-6">
            <section className="grid gap-x-10 gap-y-6 lg:grid-cols-[1.25fr_1fr]">
              <div>
                <p className="max-w-[24ch] text-3xl font-semibold leading-tight tracking-tight [text-wrap:balance]">{posture(data)}</p>
                <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1">
                  {data.score != null && <span><strong className="num">{Math.round(data.score)}%</strong> average compliance score</span>}
                  <ScoreChange data={data} />
                </p>
              </div>
              <div className="self-end">
                <h2 className="mb-3 text-sm font-medium text-soft">Latest results, {count(Object.values(data.checks).reduce((a, b) => a + b, 0), 'check')}</h2>
                <ResultBar counts={data.checks} />
              </div>
            </section>

            {(data.devices.stale > 0 || data.devices.never_scanned > 0) && (
              <Notice kind="warning" action={<Link className="link" to="/devices">View devices</Link>}>
                {data.devices.stale > 0 && `${count(data.devices.stale, 'device has', 'devices have')} not been scanned for more than ${data.devices.stale_after_days} days. `}
                {data.devices.never_scanned > 0 && `${count(data.devices.never_scanned, 'device has', 'devices have')} never been scanned.`}
              </Notice>
            )}

            <div className="grid items-start gap-6 lg:grid-cols-[1.25fr_1fr]">
              <Panel title="Fix these first" aside={data.findings.length > 0 && <Link className="link" to="/findings">All findings</Link>} flush>
                {data.findings.length ? (
                  <ol>
                    <li className="border-b border-line bg-sunken px-5 py-2 text-sm text-soft">These settings are not yet as they should be.</li>
                    {data.findings.slice(0, 6).map(finding => (
                      <li key={finding.check_id} className="border-b border-line last:border-0">
                        <Link to={`/findings?check=${finding.check_id}`} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-5 py-3 hover:bg-sunken sm:grid-cols-[1fr_6.5rem_6rem]">
                          <span className="font-medium">{finding.title}</span>
                          <span className="text-sm"><Severity value={finding.severity} /></span>
                          <span className="num text-sm text-soft sm:text-right">{count(finding.devices.length, 'device')}</span>
                        </Link>
                      </li>
                    ))}
                  </ol>
                ) : <Empty title="Nothing to fix">Every check passed in the latest scans.</Empty>}
              </Panel>

              <Panel title="Devices most at risk" aside={<Link className="link" to="/devices">All devices</Link>} flush>
                <ul>
                  {data.device_posture.slice(0, 6).map(device => (
                    <li key={device.device_id} className="border-b border-line last:border-0">
                      <Link to={`/devices/${device.device_id}`} className="flex items-center justify-between gap-4 px-5 py-3 hover:bg-sunken">
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{device.hostname}</span>
                          <span className="text-sm text-soft">{osName(device.os_type)}, scanned {formatAgo(device.scanned_at)}</span>
                        </span>
                        <Score value={device.score} />
                      </Link>
                    </li>
                  ))}
                </ul>
              </Panel>
            </div>

            <Panel title="Compliance score over time" aside="Average of all devices">
              {data.trend.filter(point => point.score != null).length > 1
                ? <TrendChart label="Average compliance score" points={data.trend.map(point => ({
                    date: point.date, value: point.score, note: point.scans ? count(point.scans, 'scan') : 'No scans that day',
                  }))} />
                : <p className="text-soft">The chart appears once there are scans from more than one day.</p>}
            </Panel>
          </div>
        ))}
      </Load>
    </>
  )
}
