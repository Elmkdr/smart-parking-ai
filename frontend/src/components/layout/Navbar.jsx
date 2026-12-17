import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { CalendarClock, ChevronDown, History, LayoutDashboard, LogOut, Map, Menu, User, X } from 'lucide-react'
import { useAuth } from '../../context/AuthContext'
import Button from '../ui/Button'
import Logo from './Logo'

const CLIENT_LINKS = [
  { to: '/parkings', label: 'Find parking', icon: Map },
  { to: '/reservations/current', label: 'My booking', icon: CalendarClock },
  { to: '/reservations', label: 'History', icon: History, end: true },
]

function navCls({ isActive }) {
  return `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
    isActive ? 'bg-navy-100 text-navy-950' : 'text-navy-600 hover:bg-navy-50 hover:text-navy-950'
  }`
}

function UserMenu({ user, onLogout }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const initials = user.full_name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase()
  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2 hover:bg-navy-50"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <span className="grid size-8 place-items-center rounded-full bg-navy-900 text-xs font-bold text-white">{initials}</span>
        <span className="hidden max-w-32 truncate text-sm font-medium text-navy-800 lg:block">{user.full_name}</span>
        <ChevronDown className="size-4 text-navy-400" aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-[1100] mt-2 w-56 animate-fade-in rounded-xl border border-navy-100 bg-white p-1.5 shadow-card">
          <div className="border-b border-navy-100 px-3 pb-2 pt-1">
            <p className="truncate text-sm font-semibold text-navy-900">{user.full_name}</p>
            <p className="truncate text-xs text-navy-500">{user.email}</p>
          </div>
          {user.role === 'ADMIN' && (
            <NavLink role="menuitem" to="/admin" onClick={() => setOpen(false)} className="mt-1 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-navy-700 hover:bg-navy-50">
              <LayoutDashboard className="size-4" /> Admin dashboard
            </NavLink>
          )}
          <NavLink role="menuitem" to="/profile" onClick={() => setOpen(false)} className="mt-1 flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-navy-700 hover:bg-navy-50">
            <User className="size-4" /> Profile & vehicles
          </NavLink>
          <button role="menuitem" onClick={onLogout} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-red-700 hover:bg-red-50">
            <LogOut className="size-4" /> Log out
          </button>
        </div>
      )}
    </div>
  )
}

export default function Navbar() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)

  // close the mobile menu after navigation
  useEffect(() => setMobileOpen(false), [location.pathname])

  const handleLogout = () => {
    logout()
    navigate('/')
  }
  const links = user ? CLIENT_LINKS : [{ to: '/parkings', label: 'Find parking', icon: Map }]

  return (
    <header className="sticky top-0 z-[1000] border-b border-navy-100 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <Logo />
        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={navCls}>
              <Icon className="size-4" aria-hidden /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          {user ? (
            <UserMenu user={user} onLogout={handleLogout} />
          ) : (
            <div className="hidden items-center gap-2 sm:flex">
              <Button variant="ghost" to="/login">Log in</Button>
              <Button to="/register">Get started</Button>
            </div>
          )}
          <button
            className="rounded-lg p-2 text-navy-700 hover:bg-navy-50 md:hidden"
            onClick={() => setMobileOpen((o) => !o)}
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
        </div>
      </div>
      {mobileOpen && (
        <nav className="animate-fade-in border-t border-navy-100 bg-white px-4 py-3 md:hidden" aria-label="Mobile">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={navCls}>
              <Icon className="size-4" aria-hidden /> {label}
            </NavLink>
          ))}
          {!user && (
            <div className="mt-3 grid grid-cols-2 gap-2">
              <Button variant="secondary" to="/login">Log in</Button>
              <Button to="/register">Get started</Button>
            </div>
          )}
        </nav>
      )}
    </header>
  )
}
