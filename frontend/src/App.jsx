import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import { AppLayout, PublicLayout } from './components/layout/Layouts'
import AdminLayout from './components/layout/AdminLayout'
import { PageLoader } from './components/ui/Spinner'
import { AdminRoute, GuestRoute, ProtectedRoute } from './routes/guards'
import LandingPage from './pages/public/LandingPage'
import { LoginPage, RegisterPage } from './pages/public/AuthPages'
import NotFoundPage from './pages/public/NotFoundPage'

// Code-split the heavier pages (the map library is only loaded where needed).
const FindParkingPage = lazy(() => import('./pages/client/FindParkingPage'))
const LocationDetailPage = lazy(() => import('./pages/client/LocationDetailPage'))
const MyReservationsPage = lazy(() => import('./pages/client/MyReservationsPage'))
const CurrentReservationPage = lazy(() => import('./pages/client/CurrentReservationPage'))
const ProfilePage = lazy(() => import('./pages/client/ProfilePage'))
const DashboardPage = lazy(() => import('./pages/admin/DashboardPage'))
const LiveMonitorPage = lazy(() => import('./pages/admin/LiveMonitorPage'))
const LocationsPage = lazy(() => import('./pages/admin/LocationsPage'))
const LocationSpacesPage = lazy(() => import('./pages/admin/LocationSpacesPage'))
const ReservationsAdminPage = lazy(() => import('./pages/admin/ReservationsAdminPage'))
const UsersAdminPage = lazy(() => import('./pages/admin/UsersAdminPage'))
const AIDetectionPage = lazy(() => import('./pages/admin/AIDetectionPage'))
const PredictionsPage = lazy(() => import('./pages/admin/PredictionsPage'))

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        <Route element={<PublicLayout />}>
          <Route index element={<LandingPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>

        <Route element={<GuestRoute />}>
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
        </Route>

        <Route element={<AppLayout />}>
          {/* browsing is public; booking asks to log in */}
          <Route path="parkings" element={<FindParkingPage />} />
          <Route path="parkings/:id" element={<LocationDetailPage />} />

          <Route element={<ProtectedRoute />}>
            <Route path="reservations" element={<MyReservationsPage />} />
            <Route path="reservations/current" element={<CurrentReservationPage />} />
            <Route path="profile" element={<ProfilePage />} />
          </Route>
        </Route>

        <Route path="admin" element={<AdminRoute />}>
          <Route element={<AdminLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="live" element={<LiveMonitorPage />} />
            <Route path="locations" element={<LocationsPage />} />
            <Route path="locations/:id" element={<LocationSpacesPage />} />
            <Route path="reservations" element={<ReservationsAdminPage />} />
            <Route path="users" element={<UsersAdminPage />} />
            <Route path="ai" element={<AIDetectionPage />} />
            <Route path="predictions" element={<PredictionsPage />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  )
}
