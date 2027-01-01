import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Empty, Field, Load, Notice, PageHeader, Panel } from '../components/ui'
import { createReport, download } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { useSession } from '../hooks/useSession'
import { formatDate, formatDateTime } from '../lib/format'

function CreateReport({ devices, onCreated }) {
  const scanned = devices.filter(device => device.last_scan_id)
  const [scanId, setScanId] = useState(scanned[0]?.last_scan_id || '')
  const [title, setTitle] = useState('')
  const [created, setCreated] = useState('')
  const device = scanned.find(item => item.last_scan_id === scanId)
  const suggestion = device ? `${device.hostname}, ${formatDate(device.last_scan)}` : ''

  const create = useAction(async event => {
    event.preventDefault()
    setCreated('')
    const { report } = await createReport(title.trim() || suggestion, scanId)
    setTitle('')
    setCreated(report.title)
    onCreated()
  })

  if (!scanned.length) return null
  return (
    <Panel title="Create a report" className="mb-6">
      <form onSubmit={create.run} className="grid items-end gap-4 md:grid-cols-[1fr_1fr_auto]">
        <Field label="Device" as="select" value={scanId} onChange={event => setScanId(event.target.value)}>
          {scanned.map(item => <option key={item.id} value={item.last_scan_id}>{item.hostname} (scanned {formatDate(item.last_scan)})</option>)}
        </Field>
        <Field label="Title" value={title} placeholder={suggestion} maxLength={255} onChange={event => setTitle(event.target.value)} />
        <Button type="submit" busy={create.busy}>Create report</Button>
      </form>
      <Notice kind="error" className="mt-4">{create.error}</Notice>
      <Notice kind="success" className="mt-4">{created && `Created "${created}". Download it from the list below.`}</Notice>
    </Panel>
  )
}

export default function Reports() {
  const { canScan } = useSession()
  const reports = useApi('/api/reports?limit=200')
  const devices = useApi('/api/devices?limit=500')
  const save = useAction(report => download(`/api/reports/archive/${report.id}/pdf`, 'report.pdf'))

  return (
    <>
      <PageHeader title="Reports">PDF reports with the full results of one scan, ready to attach as audit evidence.</PageHeader>
      <Load from={[reports, devices]}>
        {(list, fleet) => (
          <>
            {canScan && <CreateReport devices={fleet} onCreated={reports.reload} />}
            <Notice kind="error" className="mb-4">{save.error}</Notice>
            <div className="panel overflow-x-auto">
              {list.length ? (
                <table className="table">
                  <thead><tr><th>Title</th><th>Created</th><th className="text-right">Size</th><th><span className="sr-only">Download</span></th></tr></thead>
                  <tbody>
                    {list.map(report => (
                      <tr key={report.id}>
                        <td className="font-medium">{report.title}</td>
                        <td className="whitespace-nowrap">{formatDateTime(report.created_at)}</td>
                        <td className="num whitespace-nowrap text-right">{report.file_size ? `${Math.max(1, Math.round(report.file_size / 1024))} kB` : ''}</td>
                        <td className="text-right"><Button variant="quiet" disabled={save.busy} aria-label={`Download ${report.title}`} onClick={() => save.run(report)}>Download</Button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : fleet.some(device => device.last_scan_id) ? <Empty title="No reports yet">Reports you create are kept here for your whole team.</Empty>
                : <Empty title="Nothing to report on yet" action={canScan && <Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>Scan a device first, then create a report from its results.</Empty>}
            </div>
          </>
        )}
      </Load>
    </>
  )
}
