export function Mark({ size = 28 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="6" fill="#0e5e7e" />
      <path d="M8 9.5h6M8 16h4M8 22.5h3" stroke="#9cc6d8" strokeWidth="2.6" strokeLinecap="round" />
      <path d="m14 18.5 4 4 8-12" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export default function Brand() {
  return <span className="inline-flex items-center gap-2.5 text-[17px] font-semibold"><Mark />CIS Audit</span>
}
