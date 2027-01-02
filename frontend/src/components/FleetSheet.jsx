import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Mark from './Mark'
import { Score, STATUS } from './ui'
import { AREAS, areaOf, problemName } from '../lib/checks'
import { count, formatAgo, osName } from '../lib/format'

const KEYS = ['PASS', 'WARN', 'FAIL', 'SKIP']
const names = AREAS.map(([name]) => name)
const inArea = (row, area) => row.checks.filter(check => areaOf(check.check_id) === area)

/** What a screen reader hears for one cell, and what the marks show. */
function summary(checks, titles) {
  const open = checks.filter(check => ['FAIL', 'WARN'].includes(check.status))
  const passed = checks.filter(check => check.status === 'PASS').length
  return `${passed} of ${checks.length} passed${open.length ? `. ${open.map(c => problemName(c.check_id, titles[c.check_id], c.status === 'FAIL')).join(', ')}` : ''}`
}

/**
 * The fleet on one sheet: a row per device, a mark per check. Pointing at a mark names the check and
 * shows where else it stands, and a click opens it in the scan. By keyboard, each device name leads there too.
 */
export default function FleetSheet({ sheet: { rows, titles }, totals, footer }) {
  const navigate = useNavigate()
  const [hover, setHover] = useState(null) // {device, check}
  const areas = [...names, 'Other'].filter(area => rows.some(row => inArea(row, area).length))

  const read = event => {
    const mark = event.target.closest('[data-check]')
    return mark && { device: mark.dataset.device, check: mark.dataset.check }
  }
  const pick = event => {
    const found = read(event)
    if (found) navigate(`/scans/${rows.find(row => row.device_id === found.device).scan_id}#${found.check}`)
  }
  const point = event => {
    if (event.pointerType === 'touch') return
    const next = read(event)
    setHover(current => (current?.device === next?.device && current?.check === next?.check ? current : next))
  }

  const marks = (row, checks) => checks.map(check => (
    <span key={check.check_id} data-check={check.check_id} data-device={row.device_id}
      className={`cursor-pointer p-[3px] transition-opacity ${hover && hover.check !== check.check_id ? 'opacity-25' : ''}`}>
      <Mark status={check.status} />
    </span>
  ))
  const title = row => (
    <>
      <Link className="name" to={`/scans/${row.scan_id}`}>{row.hostname}</Link>
      <span className="narrow block whitespace-nowrap text-sm text-soft">{osName(row.os_type)}, {formatAgo(row.scanned_at)}</span>
    </>
  )

  const device = hover && rows.find(row => row.device_id === hover.device)
  const active = device && { hostname: device.hostname, ...device.checks.find(check => check.check_id === hover.check) }
  const others = active && rows.filter(row => row !== device && row.checks.some(check => check.check_id === hover.check && check.status === 'FAIL')).length

  return (
    <div className="rounded-lg bg-sunken px-4 py-4 sm:px-6" onPointerOver={point} onPointerLeave={() => setHover(null)} onClick={pick}>
      <div className="hidden md:block"><table className="w-full text-left">
        <caption className="sr-only">Latest result of every check, by device and area</caption>
        <thead>
          <tr className="narrow text-sm text-soft">
            <th scope="col" className="pb-2 pr-4 font-medium">Device</th>
            {areas.map(area => <th key={area} scope="col" className="whitespace-nowrap px-1 pb-2 font-medium"><span className="pl-[3px]">{area}</span></th>)}
            <th scope="col" className="pb-2 pl-4 text-right font-medium">Score</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr key={row.device_id} className="border-t border-line">
              <th scope="row" className="py-2.5 pr-4 align-middle font-normal leading-5">{title(row)}</th>
              {areas.map(area => {
                const checks = inArea(row, area)
                return (
                  <td key={area} className="px-1 py-2.5 align-middle">
                    {checks.length > 0 && <><span className="sr-only">{summary(checks, titles)}</span><span className="flex flex-wrap" aria-hidden>{marks(row, checks)}</span></>}
                  </td>
                )
              })}
              <td className="py-2.5 pl-4 text-right align-middle"><Score value={row.score} /></td>
            </tr>
          ))}
        </tbody>
      </table></div>

      <ul className="md:hidden">
        {rows.map(row => (
          <li key={row.device_id} className="border-t border-line py-3 first:border-0 first:pt-0">
            <div className="flex items-start justify-between gap-4"><div className="leading-5">{title(row)}</div><Score value={row.score} /></div>
            <span className="sr-only">{summary(row.checks, titles)}</span>
            <div className="-ml-[3px] mt-1.5 flex flex-wrap gap-x-2.5" aria-hidden>
              {areas.map(area => <span key={area} className="flex">{marks(row, inArea(row, area))}</span>)}
            </div>
          </li>
        ))}
      </ul>

      <div className="mt-1 flex min-h-11 flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line pt-3 text-sm">
        {active ? (
          <p className="flex items-center gap-2"><Mark status={active.status} />
            <span><span className="font-medium">{problemName(active.check_id, titles[active.check_id], active.status === 'FAIL')}</span>
              <span className="text-soft">, {STATUS[active.status]?.label.toLowerCase()} on {active.hostname}{others > 0 && `, failed on ${count(others, 'other device')}`}</span></span>
          </p>
        ) : (
          <ul className="flex flex-wrap gap-x-6 gap-y-1">
            {KEYS.filter(key => totals[key]).map(key => (
              <li key={key} className="flex items-center gap-2"><Mark status={key} /><span className="text-soft">{STATUS[key].label}</span><span className="num font-semibold">{totals[key].toLocaleString()}</span></li>
            ))}
          </ul>
        )}
        {footer}
      </div>
    </div>
  )
}
