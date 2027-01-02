import { useState } from 'react'
import { Link } from 'react-router-dom'
import TrendChart from '../components/TrendChart'
import FleetSheet from '../components/FleetSheet'
import Mark from '../components/Mark'
import { Empty, Load, Notice, PageHeader, Section, Segments, Severity } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { problemName } from '../lib/checks'
import { SEVERITIES, count, formatDate } from '../lib/format'

const RANGES = [[7, '7 days'], [30, '30 days'], [90, '90 days']]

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

/** "72% of checks pass on average, 7 points more than on Dec 6, 2026" */
function score(data) {
  if (data.score == null) return null
  const now = `Average score ${Math.round(data.score)}%`
  if (data.score_change == null) return now
  const change = Math.round(data.score_change)
  const since = formatDate(data.score_change_since)
  return change ? `${now}, ${change > 0 ? 'up' : 'down'} ${count(Math.abs(change), 'point')} since ${since}` : `${now}, unchanged since ${since}`
}

function FirstScan() {
  const { canScan } = useSession()
  return (
    <>
      <PageHeader title="Overview" />
      <Empty title="Scan your first device"
        action={canScan && <Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>
        {canScan
          ? 'The scanner reads security settings on a Windows or Linux computer and uploads the results here. It changes nothing on the device.'
          : 'Nobody has scanned a device yet. Results will appear here after the first scan.'}
      </Empty>
    </>
  )
}

export default function Dashboard() {
  const [days, setDays] = useState(30)
  const overview = useApi(`/api/analytics/overview?days=${days}`)

  return (
    <Load from={overview}>
      {data => (data.devices.scanned === 0 ? <FirstScan /> : (
        <>
          <PageHeader title="Overview" heading={posture(data)}>{score(data)}</PageHeader>
          {(data.devices.stale > 0 || data.devices.never_scanned > 0) && (
            <Notice kind="warning" className="mb-6" action={<Link className="link" to="/devices">View devices</Link>}>
              {data.devices.stale > 0 && `${count(data.devices.stale, 'device has', 'devices have')} not been scanned for more than ${data.devices.stale_after_days} days. `}
              {data.devices.never_scanned > 0 && `${count(data.devices.never_scanned, 'device has', 'devices have')} never been scanned.`}
            </Notice>
          )}

          <FleetSheet sheet={data.sheet} totals={data.checks}
            footer={data.devices.scanned > data.sheet.rows.length && <Link className="link" to="/devices">All {data.devices.scanned} devices</Link>} />

          <div className="mt-12 grid items-start gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
            <Section title="Fix these first" aside={data.findings.length > 0 && <Link className="link" to="/findings">All {count(data.findings.length, 'finding')}</Link>}>
              {data.findings.length ? (
                <ol className="border-t border-line">
                  {data.findings.slice(0, 7).map(finding => (
                    <li key={finding.check_id} className="border-b border-line last:border-0">
                      <Link to={`/findings?check=${finding.check_id}`} className="grid grid-cols-[18px_1fr_auto] tint gap-x-3 py-3 sm:grid-cols-[18px_1fr_4rem_5rem]">
                        <Mark status={finding.failing_devices ? 'FAIL' : 'WARN'} className="mt-0.5" />
                        <span className="font-medium">{problemName(finding.check_id, finding.title, finding.failing_devices > 0)}</span>
                        <Severity value={finding.severity} />
                        <span className="num hidden text-right text-sm text-soft sm:block">{count(finding.devices.length, 'device')}</span>
                      </Link>
                    </li>
                  ))}
                </ol>
              ) : <p className="text-soft">Nothing to fix. Every check passed in the latest scans.</p>}
            </Section>

            <Section title="Average score" aside={<Segments label="Time range" options={RANGES} value={days} onChange={setDays} />}>
              {data.trend.filter(point => point.score != null).length > 1
                ? <TrendChart label="Average compliance score" points={data.trend.map(point => ({
                    date: point.date, value: point.score, note: point.scans ? count(point.scans, 'scan') : 'No scans that day',
                  }))} />
                : <p className="text-soft">The chart appears once there are scans from more than one day.</p>}
            </Section>
          </div>
        </>
      ))}
    </Load>
  )
}
