import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import TrendChart from '../components/TrendChart'
import { Button, ConfirmDialog, Empty, Load, PageHeader, Score, Section } from '../components/ui'
import { removeDevice } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { count, formatAgo, formatDateTime, systemName, toDate } from '../lib/format'

/** One point per day: the last scan of that day. `scans` is newest first. */
function dailyScores(scans) {
  const days = new Map()
  for (const scan of [...scans].reverse()) {
    days.set(toDate(scan.scanned_at).toISOString().slice(0, 10), scan.score)
  }
  return [...days].map(([date, value]) => ({ date, value }))
}

export default function DeviceDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { canManage } = useSession()
  const device = useApi(`/api/devices/${id}`)
  const scans = useApi(`/api/devices/${id}/scans?limit=100`)
  const [confirm, setConfirm] = useState(null)
  const remove = useAction(async () => {
    await removeDevice(id)
    navigate('/devices', { replace: true })
  })

  return (
    <Load from={[device, scans]}>
      {(info, history) => {
        const points = dailyScores(history)
        return (
          <>
            <p className="mb-2 text-sm"><Link className="link" to="/devices">Devices</Link></p>
            <PageHeader title={info.hostname} actions={
              <>
                {info.last_scan_id && <Link className="btn btn-primary" to={`/scans/${info.last_scan_id}`}>View latest results</Link>}
                {canManage && (
                  <Button variant="danger" onClick={() => setConfirm({
                    title: `Remove ${info.hostname}?`, confirm: 'Remove device', run: remove.run,
                    body: 'It leaves your device list and frees a place in your plan. Its past scans stay in the history, and scanning it again brings it back.',
                  })}>Remove device</Button>
                )}
              </>
            }>
              {[systemName(info.os_type, info.os_version), info.ip_address, `last scanned ${formatAgo(info.last_scan)}`].filter(Boolean).join(', ')}
            </PageHeader>

            <div className="space-y-12">
              {points.length > 1 && <Section title="Score over time"><TrendChart label="Compliance score" points={points} /></Section>}
              <Section title="Scan history" aside={count(history.length, 'scan')}>
                {history.length ? (
                  <div className="overflow-x-auto"><table className="table">
                    <thead><tr><th>Scanned</th><th className="text-right">Score</th><th className="text-right">Failed</th><th className="text-right">Warnings</th></tr></thead>
                    <tbody>
                      {history.map(scan => (
                        <tr key={scan.id}>
                          <td className="whitespace-nowrap"><Link className="name" to={`/scans/${scan.id}`}>{formatDateTime(scan.scanned_at)}</Link></td>
                          <td className="text-right"><Score value={scan.score} /></td>
                          <td className="num text-right">{scan.failed}</td>
                          <td className="num text-right">{scan.warnings}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table></div>
                ) : <Empty title="Not scanned yet">Run the scanner on this device to see its results.</Empty>}
              </Section>
            </div>
            <ConfirmDialog request={confirm} onClose={() => setConfirm(null)} busy={remove.busy} error={remove.error} />
          </>
        )
      }}
    </Load>
  )
}
