/**
 * The mark an inspector leaves next to a check. Passed checks get a light tick. Whatever needs work is
 * boxed, so it stands out from a page of ticks, also without color.
 */
export default function Mark({ status, size = 18, className = '' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 18 18" className={`shrink-0 ${className}`} fill="none" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {status === 'PASS' && <path d="m4 9.8 3.2 3.7L14 4.6" strokeWidth="1.8" className="stroke-pass-mark" />}
      {status === 'FAIL' && <><rect x="1" y="1" width="16" height="16" rx="3" className="fill-fail-mark" /><path d="m5.6 5.6 6.8 6.8m0-6.8-6.8 6.8" strokeWidth="2" stroke="#fff" /></>}
      {status === 'WARN' && <><rect x="1.75" y="1.75" width="14.5" height="14.5" rx="2.5" strokeWidth="1.5" className="fill-warn-mark/15 stroke-warn-mark" /><path d="M9 5v4.6M9 12.8v.1" strokeWidth="2" className="stroke-warn" /></>}
      {!['PASS', 'FAIL', 'WARN'].includes(status) && <path d="M6 9h6" strokeWidth="1.8" className="stroke-skip-mark" />}
    </svg>
  )
}
