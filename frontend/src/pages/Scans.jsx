import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Empty, Load, Notice, PageHeader, Score } from '../components/ui'
import { download } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { count, formatDateTime, osName } from '../lib/format'

const PAGE = 50

/** Points gained or lost since the previous scan of the same device. `scans` is newest first. */
function changes(scans) {
  const newer = new Map()
  const result = new Map()
  for (const scan of scans) {
    const next = newer.get(scan.device_id)
    if (next) result.set(next.id, Math.round(next.score) - Math.round(scan.score))
    newer.set(scan.device_id, scan)
  }
  return result
}

function Change({ value }) {
  if (value == null) return null
  if (value === 0) return <span className="text-soft">No change</span>
  return <span className={value > 0 ? 'text-pass' : 'text-fail'}>{value > 0 ? 'Up' : 'Down'} {Math.abs(value)}</span>
}

export default function Scans() {
  const { canScan } = useSession()
  const [limit, setLimit] = useState(PAGE)
  const scans = useApi(`/api/scans?limit=${limit}`)
  const [search, setSearch] = useState('')
  const exporting = useAction(format => download(`/api/exports/scans/${format}`, `scans.${format === 'csv' ? 'csv' : 'xlsx'}`))

  return (
    <>
      <PageHeader title="Scans" actions={scans.data?.length > 0 && (
        <>
          <Button variant="quiet" disabled={exporting.busy} onClick={() => exporting.run('csv')}>Export CSV</Button>
          <Button variant="quiet" disabled={exporting.busy} onClick={() => exporting.run('excel')}>Export Excel</Button>
        </>
      )} />
      <Notice kind="error" className="mb-4">{exporting.error}</Notice>
      <Load from={scans}>
        {list => {
          if (!list.length) {
            return (
              <Empty title="No scans yet" action={canScan && <Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>
                Results appear here as soon as a scanner uploads them.
              </Empty>
            )
          }
          const change = changes(list)
          const words = search.trim().toLowerCase()
          const shown = list.filter(scan => `${scan.hostname} ${osName(scan.os_type)}`.toLowerCase().includes(words))
          return (
            <>
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <input type="search" className="input sm:max-w-xs" placeholder="Search by device" aria-label="Search scans"
                  value={search} onChange={event => setSearch(event.target.value)} />
                <span className="text-sm text-soft" role="status">{count(shown.length, 'scan')}</span>
              </div>
              <div className="overflow-x-auto">
                {shown.length ? (
                  <table className="table">
                    <thead><tr><th>Scanned</th><th>Device</th><th className="text-right">Score</th><th className="max-sm:hidden">Since previous scan</th><th className="text-right max-sm:hidden">Failed</th><th className="text-right max-sm:hidden">Warnings</th></tr></thead>
                    <tbody>
                      {shown.map(scan => (
                        <tr key={scan.id}>
                          <td className="sm:whitespace-nowrap"><Link className="name" to={`/scans/${scan.id}`}>{formatDateTime(scan.scanned_at)}</Link></td>
                          <td>{scan.hostname}<div className="text-soft">{osName(scan.os_type)}</div></td>
                          <td className="text-right"><Score value={scan.score} /></td>
                          <td className="num whitespace-nowrap max-sm:hidden"><Change value={change.get(scan.id)} /></td>
                          <td className="num text-right max-sm:hidden">{scan.failed}</td>
                          <td className="num text-right max-sm:hidden">{scan.warnings}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <Empty title="No scans match">Try another device name.</Empty>}
              </div>
              {list.length === limit && limit < 200 && (
                <div className="mt-4"><Button variant="quiet" onClick={() => setLimit(200)}>Show older scans</Button></div>
              )}
            </>
          )
        }}
      </Load>
    </>
  )
}
