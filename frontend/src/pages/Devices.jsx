import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Empty, Load, PageHeader, Score } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { count, formatAgo, osName, systemName } from '../lib/format'

const SORTS = {
  risk: ['Highest risk first', (a, b) => (b.risk ?? -1) - (a.risk ?? -1)],
  score: ['Lowest score first', (a, b) => (a.score ?? 101) - (b.score ?? 101)],
  oldest: ['Longest since last scan', (a, b) => (a.scanned_at || '').localeCompare(b.scanned_at || '')],
  name: ['Name', (a, b) => a.hostname.localeCompare(b.hostname)],
}

export default function Devices() {
  const { canScan } = useSession()
  const devices = useApi('/api/devices?limit=500')
  const overview = useApi('/api/analytics/overview?days=30')
  const [search, setSearch] = useState('')
  const [sort, setSort] = useState('risk')

  return (
    <>
      <PageHeader title="Devices" actions={canScan && <Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>
        Risk is a score from the failed checks on a device. Critical failures weigh ten times as much as low ones.
      </PageHeader>
      <Load from={[devices, overview]}>
        {(list, { device_posture }) => {
          const posture = new Map(device_posture.map(item => [item.device_id, item]))
          const rows = list.map(device => ({ ...device, ...posture.get(device.id), score: device.last_score, scanned_at: device.last_scan }))
          const words = search.trim().toLowerCase()
          const shown = rows
            .filter(row => `${row.hostname} ${row.ip_address} ${osName(row.os_type)} ${row.os_version}`.toLowerCase().includes(words))
            .sort(SORTS[sort][1])

          if (!rows.length) {
            return (
              <div className="panel">
                <Empty title="No devices yet" action={canScan && <Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>
                  A device is added automatically the first time you scan it.
                </Empty>
              </div>
            )
          }
          return (
            <>
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <input type="search" className="input sm:max-w-xs" placeholder="Search by name, address or system" aria-label="Search devices"
                  value={search} onChange={event => setSearch(event.target.value)} />
                <select className="input w-auto" aria-label="Sort by" value={sort} onChange={event => setSort(event.target.value)}>
                  {Object.entries(SORTS).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
                </select>
                <span className="text-sm text-soft" role="status">{count(shown.length, 'device')}</span>
              </div>
              <div className="panel overflow-x-auto">
                {shown.length ? (
                  <table className="table">
                    <thead><tr><th>Device</th><th>Score</th><th className="text-right">Risk</th><th className="text-right">Critical and high</th><th>Last scan</th></tr></thead>
                    <tbody>
                      {shown.map(row => (
                        <tr key={row.id} className="hover:bg-sunken">
                          <td>
                            <Link className="link" to={`/devices/${row.id}`}>{row.hostname}</Link>
                            <div className="text-soft">{systemName(row.os_type, row.os_version)}</div>
                          </td>
                          <td><Score value={row.score} /></td>
                          <td className="num text-right">{row.risk ?? ''}</td>
                          <td className="num text-right">{row.critical == null ? '' : row.critical + row.high}</td>
                          <td className="whitespace-nowrap">
                            {formatAgo(row.scanned_at)}
                            {row.stale && <div className="text-warn">Scan again soon</div>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <Empty title="No devices match">Try another name or address.</Empty>}
              </div>
            </>
          )
        }}
      </Load>
    </>
  )
}
