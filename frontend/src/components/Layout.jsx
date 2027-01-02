import { Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { ChevronDown, Menu, X } from 'lucide-react'
import Brand from './Brand'
import CommandPalette from './CommandPalette'
import { Notice, Segments, Skeleton } from './ui'
import { useAction } from '../hooks/useAction'
import { useSession } from '../hooks/useSession'
import { roleLabel } from '../lib/format'
import { setTheme, themeChoice } from '../lib/theme'

const PAGES = [
  { to: '/dashboard', label: 'Overview' },
  { to: '/findings', label: 'Findings' },
  { to: '/devices', label: 'Devices' },
  { to: '/scans', label: 'Scans' },
  { to: '/compliance', label: 'Compliance' },
  { to: '/reports', label: 'Reports' },
]
const SCAN_PAGE = { to: '/quick-scan', label: 'Scan a device' }

function accountPages(canManage) {
  return [
    { to: '/settings', label: 'Settings' },
    ...(canManage ? [{ to: '/activity', label: 'Activity log' }] : []),
    { to: '/billing', label: 'Plan and billing' },
  ]
}

/** Who is signed in, the pages about the account, the theme and sign-out. */
function Account() {
  const { user, signOut, canManage } = useSession()
  const [theme, choose] = useState(themeChoice)
  const leave = useAction(signOut)
  return (
    <>
      <div className="px-3 pb-3 text-sm">
        <div className="truncate font-medium">{user.full_name || user.email}</div>
        <div className="truncate text-soft">{roleLabel(user.role)}, {user.org_name}</div>
      </div>
      <nav aria-label="Account" className="border-t border-line py-2">
        {accountPages(canManage).map(({ to, label }) => (
          <NavLink key={to} to={to} className={({ isActive }) => `block rounded px-3 py-2 text-sm hover:bg-line/50 ${isActive ? 'font-semibold' : ''}`}>{label}</NavLink>
        ))}
      </nav>
      <div className="border-t border-line px-3 py-3">
        <Segments label="Theme" className="w-full" options={[['system', 'System'], ['light', 'Light'], ['dark', 'Dark']]} value={theme}
          onChange={next => { setTheme(next); choose(next) }} />
      </div>
      <div className="border-t border-line pt-2">
        <Notice kind="error" className="mb-2">{leave.error && `You are still signed in. ${leave.error}`}</Notice>
        <button onClick={leave.run} disabled={leave.busy} className="block w-full rounded px-3 py-2 text-left text-sm hover:bg-line/50">Sign out</button>
      </div>
    </>
  )
}

function AccountMenu() {
  const { user } = useSession()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  const button = useRef(null)

  useEffect(() => setOpen(false), [pathname])
  useEffect(() => {
    if (!open) return undefined
    const onPointer = event => { if (!box.current.contains(event.target)) setOpen(false) }
    const onKey = event => { if (event.key === 'Escape') { setOpen(false); button.current.focus() } }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('pointerdown', onPointer); document.removeEventListener('keydown', onKey) }
  }, [open])

  return (
    <div ref={box} className="relative" onBlur={event => { if (event.relatedTarget && !box.current.contains(event.relatedTarget)) setOpen(false) }}>
      <button ref={button} onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="account-menu"
        className="flex min-h-9 max-w-48 items-center gap-1.5 rounded-md px-2 text-sm font-medium hover:bg-sunken">
        <span className="truncate">{user.full_name || user.email}</span><ChevronDown size={16} className="shrink-0 text-soft" aria-hidden />
      </button>
      {open && <div id="account-menu" className="absolute right-0 top-full z-30 mt-2 w-64 rounded-lg border border-line bg-panel p-2 pt-3 shadow-lg shadow-black/10"><Account /></div>}
    </div>
  )
}

const tab = ({ isActive }) => `flex h-full items-center border-b-2 pt-0.5 text-[15px] font-medium transition-colors ${isActive ? 'border-ink text-ink' : 'border-transparent text-soft hover:text-ink'}`

export default function Layout() {
  const { canScan, canManage } = useSession()
  const drawer = useRef(null)
  const main = useRef(null)
  const { pathname } = useLocation()
  const firstPage = useRef(true)

  useEffect(() => {
    drawer.current?.close()
    window.scrollTo(0, 0)
    // Move screen readers and the keyboard to the new page
    if (!firstPage.current) main.current?.focus({ preventScroll: true })
    firstPage.current = false
  }, [pathname])

  return (
    <>
      <a href="#main" className="sr-only z-50 rounded bg-panel px-4 py-2 font-medium focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>

      <header className="sticky top-0 z-20 border-b border-line bg-page">
        <div className="mx-auto flex h-14 max-w-[78rem] items-center gap-8 px-4 sm:px-6 lg:px-8">
          <Link to="/dashboard" className="flex rounded"><Brand /></Link>
          <nav aria-label="Main" className="hidden h-full gap-6 lg:flex">{PAGES.map(({ to, label }) => <NavLink key={to} to={to} className={tab}>{label}</NavLink>)}</nav>
          <div className="ml-auto flex items-center gap-3">
            {canScan && <Link to={SCAN_PAGE.to} className="btn btn-primary hidden min-h-9 py-1.5 sm:inline-flex">{SCAN_PAGE.label}</Link>}
            <div className="hidden lg:block"><AccountMenu /></div>
            <button onClick={() => drawer.current.showModal()} aria-label="Open menu" className="-mr-2 rounded-md p-2.5 lg:hidden"><Menu size={22} /></button>
          </div>
        </div>
      </header>

      <dialog ref={drawer} aria-label="Menu" onClick={event => { if (event.target === drawer.current) drawer.current.close() }}
        className="m-0 ml-auto h-dvh max-h-none w-80 max-w-[88vw] bg-page p-0 lg:hidden">
        <div className="flex min-h-full flex-col p-3">
          <div className="mb-3 flex h-10 items-center justify-between pl-3"><Brand /><button onClick={() => drawer.current.close()} aria-label="Close menu" className="rounded-md p-2.5"><X size={20} /></button></div>
          <nav aria-label="Main" className="mb-6">
            {[...PAGES, ...(canScan ? [SCAN_PAGE] : [])].map(({ to, label }) => (
              <NavLink key={to} to={to} className={({ isActive }) => `block rounded px-3 py-2.5 ${isActive ? 'bg-sunken font-semibold' : 'text-soft'}`}>{label}</NavLink>
            ))}
          </nav>
          <div className="mt-auto"><Account /></div>
        </div>
      </dialog>

      <main id="main" ref={main} tabIndex={-1} className="mx-auto max-w-[78rem] px-4 pb-20 pt-8 outline-none sm:px-6 lg:px-8 lg:pt-10">
        <Suspense fallback={<Skeleton />}><Outlet /></Suspense>
      </main>
      <CommandPalette pages={[...PAGES, ...(canScan ? [SCAN_PAGE] : []), ...accountPages(canManage)]} />
    </>
  )
}
