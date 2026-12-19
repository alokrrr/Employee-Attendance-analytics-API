import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  BarChart3,
  BriefcaseBusiness,
  ChevronDown,
  Clock3,
  Gauge,
  Menu,
  ScanLine,
  ShieldAlert,
  UserRound,
  Users,
  X,
  LogOut,
  ClipboardPenLine,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

const navItems = [
  { to: '/', label: 'Overview', icon: Gauge, roles: ['EMPLOYEE', 'MANAGER', 'HR', 'ADMIN'] },
  { to: '/attendance', label: 'Attendance', icon: Clock3, roles: ['EMPLOYEE', 'MANAGER', 'HR', 'ADMIN'] },
  { to: '/employees', label: 'Employees', icon: Users, roles: ['MANAGER', 'HR', 'ADMIN'] },
  { to: '/regularization', label: 'Regularization', icon: ClipboardPenLine, roles: ['EMPLOYEE', 'MANAGER', 'HR', 'ADMIN'] },
  { to: '/analytics', label: 'Analytics', icon: BarChart3, roles: ['MANAGER', 'HR', 'ADMIN'] },
  { to: '/anomalies', label: 'Anomaly Detection', icon: ShieldAlert, roles: ['MANAGER', 'HR', 'ADMIN'] },
  { to: '/forecasting', label: 'Forecasting', icon: BriefcaseBusiness, roles: ['MANAGER', 'HR', 'ADMIN'] },
  { to: '/profile', label: 'My Profile', icon: UserRound, roles: ['EMPLOYEE', 'MANAGER', 'HR', 'ADMIN'] },
]

export function AppLayout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const visibleItems = navItems.filter((item) =>
    user ? item.roles.includes(user.role) : false,
  )

  const sidebar = (
    <div className="flex h-full flex-col">
      <Link to="/" className="flex h-16 items-center gap-3 px-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm">
          <ScanLine className="h-5 w-5" />
        </div>
        <div>
          <p className="font-bold text-slate-950">HROne</p>
          <p className="text-[11px] font-medium text-slate-400">Attendance Suite</p>
        </div>
      </Link>
      <nav className="flex-1 space-y-1 px-3 py-4">
        {visibleItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={() => setOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                isActive
                  ? 'bg-blue-50 text-blue-700'
                  : 'text-slate-600 hover:bg-slate-50 hover:text-slate-950'
              }`
            }
          >
            <item.icon className="h-5 w-5" />
            {item.label}
          </NavLink>
        ))}
      </nav>
      <button
        type="button"
        onClick={logout}
        className="mx-3 mb-4 flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-red-600 hover:bg-red-50"
      >
        <LogOut className="h-5 w-5" />
        Logout
      </button>
    </div>
  )

  const pageTitle =
    navItems.find((item) =>
      item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to),
    )?.label || 'Overview'
  const initials = user?.username
    .split(/[.\s_-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('')

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 border-r border-slate-200 bg-white lg:block">
        {sidebar}
      </aside>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Close navigation"
            className="absolute inset-0 bg-slate-950/40"
            onClick={() => setOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 w-[280px] bg-white shadow-xl">
            <button
              type="button"
              aria-label="Close navigation"
              className="absolute right-4 top-4 rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              onClick={() => setOpen(false)}
            >
              <X className="h-5 w-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 flex min-h-16 items-center justify-between border-b border-slate-200/80 bg-white/95 px-3 backdrop-blur sm:px-6">
          <div className="flex min-w-0 items-center gap-2 sm:gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-600 hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600 lg:hidden"
              onClick={() => setOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-[11px] font-medium text-slate-400 sm:text-xs">
                Workspace <span className="px-1 text-slate-300">/</span> {pageTitle}
              </p>
              <h1 className="truncate text-sm font-bold text-slate-950 sm:text-base">{pageTitle}</h1>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <details className="group relative">
              <summary
                aria-label="Open profile menu"
                className="flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-xl p-1.5 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-600 [&::-webkit-details-marker]:hidden"
              >
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white">
                  {initials}
                </span>
                <span className="hidden max-w-36 text-left sm:block">
                  <span className="block truncate text-sm font-semibold text-slate-900">{user?.username}</span>
                  <span className="block text-xs font-medium text-blue-700">{user?.role}</span>
                </span>
                <ChevronDown aria-hidden="true" className="hidden h-4 w-4 text-slate-400 sm:block" />
              </summary>
              <div className="absolute right-0 top-full z-50 mt-2 w-52 rounded-xl border border-slate-200 bg-white p-2 shadow-lg">
                <div className="border-b border-slate-100 px-3 py-2 sm:hidden">
                  <p className="truncate text-sm font-semibold text-slate-900">{user?.username}</p>
                  <p className="text-xs font-medium text-blue-700">{user?.role}</p>
                </div>
                <Link to="/profile" className="block rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50">
                  My profile
                </Link>
                <button
                  type="button"
                  onClick={logout}
                  className="w-full rounded-lg px-3 py-2.5 text-left text-sm font-medium text-red-600 hover:bg-red-50"
                >
                  Sign out
                </button>
              </div>
            </details>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1680px] min-w-0 p-3 sm:p-6 xl:p-7">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
