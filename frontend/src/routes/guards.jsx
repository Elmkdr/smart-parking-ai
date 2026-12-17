import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { PageLoader } from '../components/ui/Spinner'

/** Logged-in users only; otherwise go to /login and come back afterwards. */
export function ProtectedRoute() {
  const { isAuthenticated, initialising } = useAuth()
  const location = useLocation()
  if (initialising) return <PageLoader label="Checking your session…" />
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location }} />
  return <Outlet />
}

/** ADMIN role only. The API enforces the same rule; this only avoids showing a useless page. */
export function AdminRoute() {
  const { isAdmin, isAuthenticated, initialising } = useAuth()
  const location = useLocation()
  if (initialising) return <PageLoader label="Checking your session…" />
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location }} />
  if (!isAdmin) return <Navigate to="/parkings" replace />
  return <Outlet />
}

/** Login / register pages: already-logged-in users are sent on. */
export function GuestRoute() {
  const { isAuthenticated, isAdmin, initialising } = useAuth()
  if (initialising) return <PageLoader />
  if (isAuthenticated) return <Navigate to={isAdmin ? '/admin' : '/parkings'} replace />
  return <Outlet />
}
