import { useEffect, useRef, useState } from 'react'
import { formatDate } from '../lib/format'

const HEIGHT = 260
const PAD = { top: 12, right: 44, bottom: 28, left: 42 }
const TICKS = [0, 50, 100]

/** One percentage over time. `points` is [{date, value, note}]. A null value leaves a gap. */
export default function TrendChart({ points, label }) {
  const box = useRef(null)
  const [width, setWidth] = useState(0)
  const [active, setActive] = useState(null)

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(box.current)
    return () => observer.disconnect()
  }, [])

  const plotWidth = Math.max(0, width - PAD.left - PAD.right)
  const plotHeight = HEIGHT - PAD.top - PAD.bottom
  const start = new Date(points[0].date).getTime()
  const span = new Date(points[points.length - 1].date).getTime() - start
  const x = point => PAD.left + (span ? (new Date(point.date).getTime() - start) / span : 0.5) * plotWidth
  const y = value => PAD.top + (1 - value / 100) * plotHeight

  const known = points.filter(point => point.value != null)
  const last = known[known.length - 1]
  const line = known.map((point, i) => `${i ? 'L' : 'M'}${x(point).toFixed(1)},${y(point.value).toFixed(1)}`).join('')
  const dateTicks = points.length < 3 || width < 420
    ? [...new Set([points[0], points[points.length - 1]])]
    : [0, 1, 2, 3].map(i => points[Math.round(i * (points.length - 1) / 3)]).filter((p, i, all) => all.indexOf(p) === i)

  const pick = clientX => {
    const offset = clientX - box.current.getBoundingClientRect().left
    setActive(known.reduce((best, point) => (Math.abs(x(point) - offset) < Math.abs(x(best) - offset) ? point : best)))
  }
  const onKeyDown = event => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    if (!step) return
    event.preventDefault()
    const index = active ? known.indexOf(active) + step : known.length - 1
    setActive(known[Math.min(known.length - 1, Math.max(0, index))])
  }

  return (
    <div>
      <div ref={box} className="relative touch-pan-y rounded" style={{ height: HEIGHT }} tabIndex={0} role="img"
        aria-label={`${label}. ${formatDate(known[0].date)}: ${Math.round(known[0].value)}%. ${formatDate(last.date)}: ${Math.round(last.value)}%. Use the arrow keys to read each day.`}
        onPointerMove={event => pick(event.clientX)} onPointerDown={event => pick(event.clientX)} onPointerLeave={() => setActive(null)}
        onKeyDown={onKeyDown} onBlur={() => setActive(null)}>
        {width > 0 && (
          <svg width={width} height={HEIGHT} className="block" aria-hidden>
            {TICKS.map(tick => (
              <g key={tick}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(tick)} y2={y(tick)} className="stroke-line" />
                <text x={PAD.left - 8} y={y(tick)} dy="0.35em" textAnchor="end" className="num fill-soft text-xs">{tick}%</text>
              </g>
            ))}
            {dateTicks.map((point, i) => (
              <text key={point.date} x={x(point)} y={HEIGHT - 8} className="fill-soft text-xs"
                textAnchor={dateTicks.length === 1 ? 'middle' : i === 0 ? 'start' : i === dateTicks.length - 1 ? 'end' : 'middle'}>
                {new Date(point.date).toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' })}
              </text>
            ))}
            {known.length > 1 && <path d={`${line}L${x(last)},${y(0)}L${x(known[0])},${y(0)}Z`} className="fill-accent/[0.07]" />}
            <path d={line} className="stroke-accent" fill="none" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
            {active && <line x1={x(active)} x2={x(active)} y1={PAD.top} y2={y(0)} className="stroke-soft" />}
            <circle cx={x(active || last)} cy={y((active || last).value)} r="5" strokeWidth="2" className="fill-accent stroke-page" />
            {!active && <text x={x(last) + 10} y={y(last.value)} dy="0.35em" className="num fill-ink text-sm font-semibold">{Math.round(last.value)}%</text>}
          </svg>
        )}
        {active && (
          <div className="pointer-events-none absolute top-1 z-10 w-44 rounded-md border border-line bg-panel px-3 py-2 text-sm shadow-md shadow-black/5"
            style={{ left: Math.min(Math.max(0, x(active) + 12), Math.max(0, width - 180)), ...(x(active) + 190 > width && { left: Math.max(0, x(active) - 188) }) }}>
            <div className="num font-semibold">{Math.round(active.value)}%</div>
            <div className="text-soft">{formatDate(active.date)}</div>
            {active.note && <div className="text-soft">{active.note}</div>}
          </div>
        )}
      </div>
      <details className="mt-3 text-sm">
        <summary className="w-fit cursor-pointer text-soft hover:text-ink">Show as table</summary>
        <div className="mt-2 max-h-56 overflow-auto">
          <table className="table">
            <thead><tr><th>Date</th><th>{label}</th></tr></thead>
            <tbody>{[...known].reverse().map(point => <tr key={point.date}><td>{formatDate(point.date)}</td><td className="num">{Math.round(point.value)}%</td></tr>)}</tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
