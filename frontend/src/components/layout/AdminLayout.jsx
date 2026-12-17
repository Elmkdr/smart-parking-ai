import { Suspense } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { Activity, CalendarRange, LayoutDashboard, MapPinned, ScanSearch, TrendingUp, Users } from 'lucide-react'
import Navbar from './Navbar'
import { PageLoader } from '../ui/Spinner'

const LINKS = [
  { to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/admin/live', label: 'Live monitor', icon: Activity },
  { to: '/admin/locations', label: 'Locations & spaces', icon: MapPinned },
  { to: '/admin/reservations', label: 'Reservations', icon: CalendarRange },
  { to: '/admin/users', label: 'Users', icon: Users },
  { to: '/admin/ai', label: 'AI detection', icon: ScanSearch },
  { to: '/admin/predictions', label: 'Predictions', icon: TrendingUp },
]

const cls = ({ isActive }) =>
  `flex items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
    isActive ? 'bg-navy-900 text-white' : 'text-navy-600 hover:bg-navy-100 hover:text-navy-950'
  }`

/** Administration shell: top bar + sidebar (horizontal scroller on small screens). */
export default function AdminLayout() {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <div className="mx-auto flex w-full max-w-[90rem] flex-1 flex-col lg:flex-row">
        <aside className="border-b border-navy-100 bg-white lg:w-60 lg:shrink-0 lg:border-b-0 lg:border-r">
          <div className="lg:sticky lg:top-16 lg:p-4">
            <p className="hidden px-3 pb-2 pt-2 text-xs font-semibold uppercase tracking-wider text-navy-400 lg:block">Administration</p>
            <nav className="flex gap-1 overflow-x-auto px-4 py-2 lg:flex-col lg:overflow-visible lg:p-0" aria-label="Administration">
              {LINKS.map(({ to, label, icon: Icon, end }) => (
                <NavLink key={to} to={to} end={end} className={cls}>
                  <Icon className="size-4 shrink-0" aria-hidden /> {label}
                </NavLink>
              ))}
            </nav>
          </div>
        </aside>
        <main className="min-w-0 flex-1 animate-fade-in px-4 py-8 sm:px-6 lg:px-8">
          <Suspense fallback={<PageLoader />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
