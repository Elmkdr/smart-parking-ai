import { describe, expect, it, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AuthProvider } from '../context/AuthContext'
import { ToastProvider } from '../context/ToastContext'
import { LoginPage, RegisterPage } from '../pages/public/AuthPages'
import { AdminRoute, ProtectedRoute } from '../routes/guards'
import SpaceGrid from '../components/parking/SpaceGrid'
import ReservationCard from '../components/reservations/ReservationCard'
import { authApi } from '../api/endpoints'

vi.mock('../api/endpoints', () => ({
  authApi: { login: vi.fn(), register: vi.fn(), me: vi.fn() },
}))

function renderAt(path, routes) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <AuthProvider>
          <Routes>{routes}</Routes>
        </AuthProvider>
      </ToastProvider>
    </MemoryRouter>,
  )
}

const session = (role = 'CLIENT') => ({
  access_token: 'h.' + btoa(JSON.stringify({ exp: Date.now() / 1000 + 3600 })) + '.s',
  user: { id: 1, email: 'a@example.com', full_name: 'Alice Martin', role, phone: null, is_active: true, created_at: '2026-01-01T00:00:00Z' },
})

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
})

describe('authentication pages', () => {
  it('validates the login form before calling the API', async () => {
    renderAt('/login', <Route path="/login" element={<LoginPage />} />)
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(screen.getByText('Enter a valid e-mail address')).toBeInTheDocument()
    expect(screen.getByText('Enter your password')).toBeInTheDocument()
    expect(authApi.login).not.toHaveBeenCalled()
  })

  it('shows the API error on wrong credentials', async () => {
    authApi.login.mockRejectedValue(Object.assign(new Error('Incorrect email or password'), { status: 401 }))
    renderAt('/login', <Route path="/login" element={<LoginPage />} />)
    await userEvent.type(screen.getByLabelText('E-mail'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password')
  })

  it('logs in, stores the token and redirects a client to the parkings page', async () => {
    const s = session('CLIENT')
    authApi.login.mockResolvedValue(s)
    renderAt('/login', [
      <Route key="l" path="/login" element={<LoginPage />} />,
      <Route key="p" path="/parkings" element={<p>Parkings page</p>} />,
    ])
    await userEvent.type(screen.getByLabelText('E-mail'), 'a@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'Passw0rd')
    await userEvent.click(screen.getByRole('button', { name: /log in/i }))
    expect(await screen.findByText('Parkings page')).toBeInTheDocument()
    expect(authApi.login).toHaveBeenCalledWith('a@example.com', 'Passw0rd')
    expect(localStorage.getItem('sp_token')).toBe(s.access_token)
  })

  it('registration checks password rules and confirmation', async () => {
    renderAt('/register', <Route path="/register" element={<RegisterPage />} />)
    await userEvent.type(screen.getByLabelText('Full name'), 'Bob')
    await userEvent.type(screen.getByLabelText('E-mail'), 'bob@example.com')
    await userEvent.type(screen.getByLabelText('Password'), 'abcdefgh')
    await userEvent.type(screen.getByLabelText('Confirm password'), 'abcdefgX')
    await userEvent.click(screen.getByRole('button', { name: /create account/i }))
    expect(screen.getByText('Use at least one letter and one digit')).toBeInTheDocument()
    expect(screen.getByText('Passwords do not match')).toBeInTheDocument()
    expect(authApi.register).not.toHaveBeenCalled()
  })
})

describe('route guards', () => {
  const routes = [
    <Route key="l" path="/login" element={<p>Login page</p>} />,
    <Route key="p" path="/parkings" element={<p>Parkings page</p>} />,
    <Route key="r" element={<ProtectedRoute />}><Route path="/reservations" element={<p>My reservations</p>} /></Route>,
    <Route key="a" element={<AdminRoute />}><Route path="/admin" element={<p>Admin area</p>} /></Route>,
  ]

  it('sends anonymous visitors to the login page', async () => {
    renderAt('/reservations', routes)
    expect(await screen.findByText('Login page')).toBeInTheDocument()
  })

  it('drops an expired token without calling the API', async () => {
    localStorage.setItem('sp_token', 'h.' + btoa(JSON.stringify({ exp: 1 })) + '.s')
    renderAt('/reservations', routes)
    expect(await screen.findByText('Login page')).toBeInTheDocument()
    expect(authApi.me).not.toHaveBeenCalled()
    expect(localStorage.getItem('sp_token')).toBeNull()
  })

  it('restores a valid session, and keeps clients out of the admin area', async () => {
    const s = session('CLIENT')
    localStorage.setItem('sp_token', s.access_token)
    authApi.me.mockResolvedValue(s.user)
    renderAt('/admin', routes)
    expect(await screen.findByText('Parkings page')).toBeInTheDocument()
  })

  it('lets an administrator in', async () => {
    const s = session('ADMIN')
    localStorage.setItem('sp_token', s.access_token)
    authApi.me.mockResolvedValue(s.user)
    renderAt('/admin', routes)
    expect(await screen.findByText('Admin area')).toBeInTheDocument()
  })
})

describe('SpaceGrid', () => {
  const spaces = [
    { id: 1, code: 'A-01', level: 0, space_type: 'STANDARD', status: 'FREE', is_available: true, is_reserved_now: false },
    { id: 2, code: 'A-02', level: 0, space_type: 'EV', status: 'FREE', is_available: false, is_reserved_now: true },
    { id: 3, code: 'A-03', level: 0, space_type: 'STANDARD', status: 'OCCUPIED', is_available: false, is_reserved_now: false },
    { id: 4, code: 'B-01', level: 1, space_type: 'PMR', status: 'OUT_OF_SERVICE', is_available: false, is_reserved_now: false },
  ]
  it('only lets free spaces be selected and describes each state', async () => {
    const onSelect = vi.fn()
    render(<SpaceGrid spaces={spaces} selectedId={null} onSelect={onSelect} />)
    expect(screen.getByRole('option', { name: /A-01, Standard, available/ })).toBeEnabled()
    expect(screen.getByRole('option', { name: /A-02, EV charging, reserved/ })).toBeDisabled()
    expect(screen.getByRole('option', { name: /A-03, Standard, occupied/ })).toBeDisabled()
    expect(screen.getByRole('option', { name: /B-01, Reduced mobility, out of service/ })).toBeDisabled()
    expect(screen.getByText('Level 1')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('option', { name: /A-01/ }))
    expect(onSelect).toHaveBeenCalledWith(spaces[0])
  })
})

describe('ReservationCard', () => {
  const base = {
    id: 7, start_time: '2026-12-18T08:00:00Z', end_time: '2026-12-18T10:30:00Z', total_price: '7.50',
    space: { id: 1, code: 'M-01', level: 0, space_type: 'STANDARD' },
    location: { id: 2, name: 'Parking Marina', address: 'Port', city: 'Monastir' },
    vehicle_plate: '123 TUN 4567',
  }
  it('shows local times, price and a cancel button for an upcoming booking', async () => {
    const onCancel = vi.fn()
    render(<MemoryRouter><ReservationCard reservation={{ ...base, status: 'CONFIRMED' }} onCancel={onCancel} /></MemoryRouter>)
    expect(screen.getByText('09:00')).toBeInTheDocument() // 08:00 UTC = 09:00 Tunis
    expect(screen.getByText('2 h 30 min')).toBeInTheDocument()
    expect(screen.getByText(/7,50/)).toBeInTheDocument()
    expect(screen.getByText('Confirmed')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /cancel/i }))
    expect(onCancel).toHaveBeenCalled()
  })
  it('has no cancel button once the booking has started', () => {
    render(<MemoryRouter><ReservationCard reservation={{ ...base, status: 'ACTIVE' }} onCancel={() => {}} /></MemoryRouter>)
    expect(screen.queryByRole('button', { name: /cancel/i })).toBeNull()
    expect(screen.getByText('In progress')).toBeInTheDocument()
  })
})

describe('API error messages', () => {
  it('turns API and network failures into readable messages', async () => {
    const { errorMessage } = await vi.importActual('../api/client')
    expect(errorMessage({ response: { status: 409, data: { detail: 'already reserved' } } })).toBe('already reserved')
    expect(errorMessage({ response: { status: 500, data: {} } })).toMatch(/Unexpected server error/)
    expect(errorMessage({ code: 'ERR_NETWORK' })).toMatch(/Cannot reach the server/)
  })
})
