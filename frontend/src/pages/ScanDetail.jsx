import { useEffect } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import Mark from '../components/Mark'
import { Button, Load, Notice, PageHeader, STATUS, Section, Severity } from '../components/ui'
import { download } from '../api'
import { useAction } from '../hooks/useAction'
import { useApi } from '../hooks/useApi'
import { areaOf, byArea, checkName, problemName } from '../lib/checks'
import { count, formatDateTime, formatScore, osName, severityRank } from '../lib/format'

const ORDER = ['FAIL', 'WARN', 'PASS', 'SKIP']
const byUrgency = (a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status) || severityRank(a.severity) - severityRank(b.severity)
const nameOf = check => problemName(check.check_id, check.title, check.status === 'FAIL')

/** The whole scan at a glance: a mark per check, grouped by area. Each mark leads to its check. */
function ScanSheet({ results }) {
  return (
    <div className="mb-12 grid gap-x-8 gap-y-5 rounded-lg bg-sunken p-6 grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
      {byArea(results).map(([area, checks]) => (
        <div key={area}>
          <h2 className="text-sm font-medium">{area}</h2>
          <p className="num text-sm text-soft">{checks.filter(check => check.status === 'PASS').length} of {checks.length} passed</p>
          <div className="-ml-[3px] mt-1 flex flex-wrap">
            {checks.map(check => (
              <a key={check.id} href={`#${check.check_id}`} title={`${nameOf(check)}: ${STATUS[check.status]?.label}`} aria-label={`${nameOf(check)}: ${STATUS[check.status]?.label}`}
                className="rounded p-[3px] hover:bg-line"><Mark status={check.status} /></a>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

/** A check that needs work, with everything needed to fix it. */
function OpenCheck({ check }) {
  return (
    <li id={check.check_id} className="spot grid scroll-mt-20 gap-x-12 gap-y-4 border-b border-line py-6 last:border-0 lg:grid-cols-[1fr_1.15fr]">
      <div className="grid grid-cols-[18px_1fr] gap-x-3">
        <Mark status={check.status} className="mt-0.5" />
        <div>
          <h3>{nameOf(check)}</h3>
          {check.description && <p className="mt-1 text-sm text-soft">{check.description.replace(/ — /g, ': ')}</p>}
          <p className="mt-2 flex flex-wrap gap-x-4 text-sm"><Severity value={check.severity} /><span className="text-soft">{areaOf(check.check_id)}</span><span className="text-soft">{check.check_id}</span></p>
        </div>
      </div>
      <dl className="grid content-start gap-x-4 gap-y-1.5 pl-[30px] text-sm sm:grid-cols-[5rem_1fr] lg:pl-0">
        {check.actual_value && <><dt className="text-soft">Found</dt><dd className="break-words font-medium">{check.actual_value}</dd></>}
        {check.expected_value && <><dt className="text-soft">Expected</dt><dd className="break-words">{check.expected_value}</dd></>}
        {check.remediation && <><dt className="text-soft">How to fix</dt><dd className="whitespace-pre-line break-words">{check.remediation}</dd></>}
      </dl>
    </li>
  )
}

/** Checks that need nothing. One line each, with the value as evidence. */
function SettledChecks({ checks }) {
  return (
    <div className="overflow-x-auto">
      <table className="table">
        <thead><tr><th>Check</th><th>Found</th><th>Area</th><th>Check ID</th></tr></thead>
        <tbody>
          {checks.map(check => (
            <tr key={check.id} id={check.check_id} className="spot scroll-mt-20">
              <td className="min-w-52"><span className="flex gap-3"><Mark status={check.status} /><span className="font-medium">{checkName(check.check_id, check.title)}</span></span></td>
              <td className="break-words">{check.actual_value}</td>
              <td className="whitespace-nowrap text-soft">{areaOf(check.check_id)}</td>
              <td className="whitespace-nowrap text-soft">{check.check_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function ScanDetail() {
  const { id } = useParams()
  const { hash } = useLocation()
  const scan = useApi(`/api/scans/${id}`)
  const pdf = useAction(() => download(`/api/reports/${id}/pdf`, 'scan-report.pdf'))
  const ready = Boolean(scan.data)

  // A link from another page points at one check, which exists only after the results have loaded.
  // Setting the address again also makes the browser highlight it.
  useEffect(() => {
    if (ready && hash) window.location.replace(hash)
  }, [ready]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <Load from={scan}>
      {data => {
        const results = [...data.results].sort(byUrgency)
        const open = results.filter(check => ['FAIL', 'WARN'].includes(check.status))
        const settled = results.filter(check => !open.includes(check))
        const failed = open.filter(check => check.status === 'FAIL').length
        return (
          <>
            <PageHeader title={data.hostname || 'Scan results'} actions={
              <>
                <Link className="btn btn-quiet" to={`/devices/${data.device_id}`}>Device history</Link>
                <Button busy={pdf.busy} onClick={pdf.run}>Download PDF</Button>
              </>
            }>
              Score {formatScore(data.score)}, {failed ? `${count(failed, 'check')} failed` : 'no checks failed'}. {osName(data.os_type)}, scanned {formatDateTime(data.scanned_at)}.
            </PageHeader>
            <Notice kind="error" className="mb-6">{pdf.error}</Notice>
            <ScanSheet results={results} />
            <div className="space-y-12">
              {open.length > 0 && <Section title="Needs work"><ul className="border-t border-ink/25">{open.map(check => <OpenCheck key={check.id} check={check} />)}</ul></Section>}
              {settled.length > 0 && <Section title={settled.some(check => check.status === 'SKIP') ? 'Passed or skipped' : 'Passed'}><SettledChecks checks={settled} /></Section>}
            </div>
          </>
        )
      }}
    </Load>
  )
}
