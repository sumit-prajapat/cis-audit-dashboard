import { Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  ClipboardCheck, CreditCard, FileText, LayoutDashboard, ListChecks, LogOut, Menu, Monitor, Moon, ScanLine, Settings,
  ShieldAlert, Sun, SunMoon, X,
} from 'lucide-react'
import Brand from './Brand'
import CommandPalette from './CommandPalette'
import { Skeleton } from './ui'
import { useSession } from '../hooks/useSession'
import { roleLabel } from '../lib/format'
import { setTheme, themeChoice } from '../lib/theme'

const PAGES = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
  { to: '/findings', label: 'Findings', icon: ShieldAlert },
  { to: '/devices', label: 'Devices', icon: Monitor },
  { to: '/scans', label: 'Scans', icon: ListChecks },
  { to: '/compliance', label: 'Compliance', icon: ClipboardCheck },
  { to: '/reports', label: 'Reports', icon: FileText },
]
const ACCOUNT_PAGES = [
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/billing', label: 'Plan and billing', icon: CreditCard },
]
const SCAN_PAGE = { to: '/quick-scan', label: 'Scan a device', icon: ScanLine }

function NavItem({ to, label, icon: Icon }) {
  return (
    <NavLink to={to} className={({ isActive }) =>
      `flex min-h-10 items-center gap-3 rounded-md px-3 text-[15px] transition-colors ${
        isActive ? 'bg-rail-active font-semibold text-rail-ink' : 'text-rail-soft hover:bg-rail-active/60 hover:text-rail-ink'}`}>
      <Icon size={18} aria-hidden />{label}
    </NavLink>
  )
}

const THEMES = { system: ['dark', 'System theme', SunMoon], dark: ['light', 'Dark theme', Moon], light: ['system', 'Light theme', Sun] }

function ThemeButton() {
  const [choice, setChoice] = useState(themeChoice)
  const [next, label, Icon] = THEMES[choice]
  return (
    <button onClick={() => { setTheme(next); setChoice(next) }} title={`${label}. Switch to ${next}.`} aria-label={`${label}. Switch to ${next}.`}
      className="rounded-md p-2.5 text-rail-soft hover:bg-rail-active hover:text-rail-ink">
      <Icon size={18} />
    </button>
  )
}

function Navigation() {
  const { user, signOut, canScan } = useSession()
  return (
    <div className="flex h-full flex-col gap-6 overflow-y-auto bg-rail p-4 text-rail-ink">
      <div className="flex min-h-10 items-center px-1"><Link to="/dashboard" className="rounded"><Brand /></Link></div>
      {canScan && (
        <Link to={SCAN_PAGE.to} className="btn bg-rail-ink text-rail hover:bg-rail-ink/90">
          <ScanLine size={18} aria-hidden />{SCAN_PAGE.label}
        </Link>
      )}
      <nav aria-label="Main" className="space-y-1">{PAGES.map(page => <NavItem key={page.to} {...page} />)}</nav>
      <div className="mt-auto space-y-4">
        <nav aria-label="Account" className="space-y-1">{ACCOUNT_PAGES.map(page => <NavItem key={page.to} {...page} />)}</nav>
        <div className="flex items-center gap-1 border-t border-rail-active pt-4">
          <div className="min-w-0 flex-1 px-1 text-sm leading-snug">
            <div className="truncate font-medium" title={user.email}>{user.full_name || user.email}</div>
            <div className="truncate text-rail-soft">{roleLabel(user.role)}, {user.org_name}</div>
          </div>
          <ThemeButton />
          <button onClick={signOut} title="Sign out" aria-label="Sign out" className="rounded-md p-2.5 text-rail-soft hover:bg-rail-active hover:text-rail-ink">
            <LogOut size={18} />
          </button>
        </div>
      </div>
    </div>
  )
}

export default function Layout() {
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
    <div className="lg:pl-60">
      <a href="#main" className="sr-only z-50 rounded bg-panel px-4 py-2 font-medium focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>

      <aside className="fixed inset-y-0 left-0 hidden w-60 lg:block"><Navigation /></aside>

      <div className="sticky top-0 z-20 flex h-14 items-center justify-between bg-rail px-4 text-rail-ink lg:hidden">
        <Link to="/dashboard" className="rounded"><Brand /></Link>
        <button onClick={() => drawer.current.showModal()} aria-label="Open menu" className="-mr-2 rounded-md p-2.5"><Menu size={22} /></button>
      </div>
      <dialog ref={drawer} aria-label="Menu" onClick={event => { if (event.target === drawer.current) drawer.current.close() }}
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] bg-rail p-0 lg:hidden">
        <button onClick={() => drawer.current.close()} aria-label="Close menu" className="absolute right-3 top-3.5 z-10 rounded-md p-2.5 text-rail-ink"><X size={20} /></button>
        <Navigation />
      </dialog>

      <main id="main" ref={main} tabIndex={-1} className="mx-auto max-w-6xl px-4 py-6 outline-none sm:px-6 lg:px-8 lg:py-8">
        <Suspense fallback={<Skeleton />}><Outlet /></Suspense>
      </main>
      <CommandPalette pages={[...PAGES, SCAN_PAGE, ...ACCOUNT_PAGES]} />
    </div>
  )
}
