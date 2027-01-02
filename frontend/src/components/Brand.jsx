function Logo({ size = 26 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="5" fill="#1f4aa8" />
      <path d="M8 9.5h6M8 16h4M8 22.5h3" stroke="#a9bde6" strokeWidth="2.6" strokeLinecap="round" />
      <path d="m14 18.5 4 4 8-12" fill="none" stroke="#fff" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export default function Brand() {
  return <span className="inline-flex items-center gap-2.5 whitespace-nowrap text-[17px] font-semibold"><Logo />CIS Audit</span>
}
