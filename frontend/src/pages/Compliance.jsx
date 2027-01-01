import { useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, CircleDashed, CircleSlash, XCircle } from 'lucide-react'
import { Empty, Load, PageHeader, Score } from '../components/ui'
import { useApi } from '../hooks/useApi'

const STATES = {
  Compliant: ['All checks pass', 'text-pass', CheckCircle2],
  Partial: ['Some checks fail', 'text-warn', CircleDashed],
  'Non-Compliant': ['Most checks fail', 'text-fail', XCircle],
  'Not assessed': ['Not assessed', 'text-soft', CircleSlash],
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
            return <div className="panel"><Empty title="No evidence yet" action={<Link className="btn btn-primary" to="/quick-scan">Scan a device</Link>}>Scan a device to see which controls its settings support.</Empty></div>
          }
          const framework = frameworks[selected]
          return (
            <>
              <div role="group" aria-label="Framework" className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
                {frameworks.map((item, index) => (
                  <button key={item.framework} onClick={() => setSelected(index)} aria-pressed={index === selected}
                    className={`rounded-md border px-4 py-3 text-left ${index === selected ? 'border-accent bg-panel ring-1 ring-accent' : 'border-line bg-panel hover:bg-sunken'}`}>
                    <span className="block font-semibold">{item.framework}</span>
                    <span className="num block text-sm text-soft">
                      {item.score == null ? 'Not assessed' : `${Math.round(item.score)}% of checks pass`}
                    </span>
                  </button>
                ))}
              </div>
              <h2 className="mb-3">{framework.framework}: {framework.controls_compliant} of {framework.controls_assessed} assessed controls fully met</h2>
              <div className="panel overflow-x-auto">
                <table className="table">
                  <thead><tr><th>Control</th><th>Result</th><th>Checks passed</th><th>Needs work</th></tr></thead>
                  <tbody>
                    {framework.controls.map(control => {
                      const [label, color, Icon] = STATES[control.status]
                      return (
                        <tr key={control.control}>
                          <td className="min-w-56"><span className="font-medium">{control.control}</span><div className="text-soft">{control.title}</div></td>
                          <td><span className={`inline-flex items-center gap-1.5 whitespace-nowrap font-medium ${color}`}><Icon size={16} aria-hidden />{label}</span></td>
                          <td className="whitespace-nowrap">{control.total > 0 && <><Score value={control.score} /><span className="num ml-3 text-soft">{control.passed} of {control.total}</span></>}</td>
                          <td className="min-w-48">
                            <span className="flex flex-wrap gap-x-3 gap-y-1">
                              {control.failing_checks.map(check => <Link key={check} className="link whitespace-nowrap" to={`/findings?check=${check}`}>{check}</Link>)}
                            </span>
                          </td>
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
