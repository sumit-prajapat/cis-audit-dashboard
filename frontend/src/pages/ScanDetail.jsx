import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Button, Load, Notice, PageHeader, STATUS, Severity, Status } from '../components/ui'
import { download } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { areaOf, count, formatDateTime, formatScore, osName, severityRank } from '../lib/format'

const ORDER = ['FAIL', 'WARN', 'PASS', 'SKIP']
const byUrgency = (a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || severityRank(a.severity) - severityRank(b.severity)

function groupByArea(results) {
  const areas = new Map()
  for (const result of results) {
    const area = areaOf(result.check_id)
    areas.set(area, [...(areas.get(area) || []), result])
  }
  return [...areas].map(([area, checks]) => [area, checks.sort(byUrgency)]).sort(([a], [b]) => a.localeCompare(b))
}

/** The whole scan on one sheet: a square per check, grouped by area. Each square leads to its check. */
function CheckSheet({ areas, onPick }) {
  return (
    <div className="grid gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
      {areas.map(([area, checks]) => (
        <div key={area}>
          <div className="mb-1.5 flex justify-between gap-3 text-sm">
            <span className="font-medium">{area}</span>
            <span className="num text-soft">{checks.filter(c => c.status === 'PASS').length} of {checks.length} pass</span>
          </div>
          <div className="flex flex-wrap gap-1">
            {checks.map(check => {
              const { label, mark, Icon } = STATUS[check.status] || STATUS.SKIP
              return (
                <a key={check.id} href={`#${check.check_id}`} onClick={() => onPick(check)} title={`${check.title}: ${label}`} aria-label={`${check.title}: ${label}`}
                  className={`flex h-7 w-7 items-center justify-center rounded ${mark} text-white transition-transform hover:scale-110`}>
                  <Icon size={15} aria-hidden />
                </a>
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}

function Check({ check }) {
  const needsWork = ['FAIL', 'WARN'].includes(check.status)
  return (
    <li id={check.check_id} className="scroll-mt-20 border-b border-line px-5 py-4 last:border-0 target:bg-accent/10">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1">
        <div>
          <h3>{check.title}</h3>
          <p className="text-sm text-soft">{areaOf(check.check_id)}, {check.check_id}</p>
        </div>
        <div className="flex items-center gap-5 text-sm"><Severity value={check.severity} /><Status value={check.status} /></div>
      </div>
      {check.description && <p className="mt-2 max-w-prose text-soft">{check.description}</p>}
      <dl className="mt-2 grid max-w-prose gap-x-3 gap-y-1 text-sm sm:grid-cols-[6rem_1fr]">
        {check.actual_value && <><dt className="text-soft">Found</dt><dd className="break-words">{check.actual_value}</dd></>}
        {needsWork && check.expected_value && <><dt className="text-soft">Expected</dt><dd className="break-words">{check.expected_value}</dd></>}
        {needsWork && check.remediation && <><dt className="text-soft">How to fix</dt><dd className="whitespace-pre-line break-words">{check.remediation}</dd></>}
      </dl>
    </li>
  )
}

export default function ScanDetail() {
  const { id } = useParams()
  const scan = useApi(`/api/scans/${id}`)
  const [filter, setFilter] = useState('')
  const pdf = useAction(() => download(`/api/reports/${id}/pdf`, 'scan-report.pdf'))

  return (
    <Load from={scan}>
      {data => {
        const results = [...data.results].sort(byUrgency)
        const totals = Object.fromEntries(ORDER.map(key => [key, results.filter(r => r.status === key).length]))
        const shown = results.filter(result => !filter || result.status === filter)
        return (
          <>
            <p className="mb-2 text-sm"><Link className="link" to="/scans">Scans</Link></p>
            <PageHeader title={data.hostname || 'Scan results'} actions={
              <>
                <Link className="btn btn-quiet" to={`/devices/${data.device_id}`}>Device history</Link>
                <Button busy={pdf.busy} onClick={pdf.run}>Download PDF</Button>
              </>
            }>
              {osName(data.os_type)}, scanned {formatDateTime(data.scanned_at)}
            </PageHeader>
            <Notice kind="error" className="mb-4">{pdf.error}</Notice>

            <section className="panel mb-6 p-5">
              <p className="mb-5 text-xl font-semibold">
                {formatScore(data.score)} compliant. {totals.FAIL ? `${count(totals.FAIL, 'check')} failed.` : 'No checks failed.'}
              </p>
              <CheckSheet areas={groupByArea(results)} onPick={check => { if (filter && filter !== check.status) setFilter('') }} />
            </section>

            <div role="group" aria-label="Show results" className="mb-4 flex flex-wrap gap-2">
              {[['', `All ${results.length}`], ...ORDER.filter(key => totals[key]).map(key => [key, `${STATUS[key].label} ${totals[key]}`])].map(([key, label]) => (
                <button key={key} onClick={() => setFilter(key)} aria-pressed={filter === key}
                  className={`num min-h-9 rounded-md border px-3 text-sm font-medium ${filter === key ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-panel hover:bg-sunken'}`}>
                  {label}
                </button>
              ))}
            </div>
            <ul className="panel">{shown.map(check => <Check key={check.id} check={check} />)}</ul>
          </>
        )
      }}
    </Load>
  )
}
