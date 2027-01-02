import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Empty, Load, PageHeader, Status } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { checkName } from '../lib/checks'

const STATES = {
  Compliant: ['All checks pass', 'PASS'],
  Partial: ['Some checks fail', 'WARN'],
  'Non-Compliant': ['Most checks fail', 'FAIL'],
  'Not assessed': ['Not assessed', 'SKIP'],
}

/** Checks that keep a control from being met, each linking to its finding. */
function NeedsWork({ checks, className }) {
  if (!checks.length) return null
  return (
    <ul className={`space-y-0.5 ${className || ''}`}>
      {checks.map(check => <li key={check}><Link className="name font-normal" to={`/findings?check=${check}`}>{checkName(check)}</Link></li>)}
    </ul>
  )
}

export default function Compliance() {
  const overview = useApi('/api/compliance/overview')
  const [selected, setSelected] = useState(0)

  return (
    <>
      <PageHeader title="Compliance">
        How your latest scans line up with common frameworks. Only controls that a device scan can give evidence for are listed, so this supports an audit but does not replace one.
      </PageHeader>
      <Load from={overview}>
        {({ frameworks }) => {
          if (frameworks.every(item => item.score == null)) {
            return <Empty title="No evidence yet" action={<Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>Scan a device to see which controls its settings support.</Empty>
          }
          const framework = frameworks[selected]
          return (
            <>
              <div role="group" aria-label="Framework" className="mb-8 flex gap-x-10 overflow-x-auto border-b border-line">
                {frameworks.map((item, index) => (
                  <button key={item.framework} onClick={() => setSelected(index)} aria-pressed={index === selected}
                    className={`shrink-0 border-b-2 pb-3 text-left transition-colors ${index === selected ? 'border-ink' : 'border-transparent text-soft hover:text-ink'}`}>
                    <span className={`block ${index === selected ? 'font-semibold' : 'font-medium'}`}>{item.framework}</span>
                    <span className="num block text-sm text-soft">{item.score == null ? 'Not assessed' : `${Math.round(item.score)}% of checks pass`}</span>
                  </button>
                ))}
              </div>
              <h2 className="mb-3">{framework.controls_compliant} of {framework.controls_assessed} assessed controls fully met</h2>
              <div className="overflow-x-auto">
                <table className="table">
                  <thead><tr><th>Control</th><th>Result</th><th className="text-right max-md:hidden">Checks passed</th><th className="!pl-10 max-md:hidden">Needs work</th></tr></thead>
                  <tbody>
                    {framework.controls.map(control => {
                      const [label, mark] = STATES[control.status]
                      return (
                        <tr key={control.control}>
                          <td className="md:min-w-64">
                            <span className="flex gap-x-4 max-md:flex-col"><span className="w-20 shrink-0 font-medium">{control.control}</span><span>{control.title}</span></span>
                            <NeedsWork checks={control.failing_checks} className="mt-2 md:hidden" />
                          </td>
                          <td><Status value={mark}>{label}</Status></td>
                          <td className="num whitespace-nowrap text-right max-md:hidden">{control.total > 0 && `${control.passed} of ${control.total}`}</td>
                          <td className="min-w-72 !pl-10 max-md:hidden"><NeedsWork checks={control.failing_checks} /></td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )
        }}
      </Load>
    </>
  )
}
