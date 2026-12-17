import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Lock, LogIn, Mail, Phone, User, UserPlus } from 'lucide-react'
import Button from '../../components/ui/Button'
import { Input } from '../../components/ui/Field'
import { InlineError } from '../../components/ui/States'
import Logo from '../../components/layout/Logo'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** Same rules as the API (min 8 chars, a letter and a digit, max 72 bytes). */
export function passwordProblem(pw) {
  if (pw.length < 8) return 'At least 8 characters'
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return 'Use at least one letter and one digit'
  if (new TextEncoder().encode(pw).length > 72) return 'At most 72 bytes'
  return null
}

function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col justify-center px-4 py-12 sm:px-12">
        <div className="mx-auto w-full max-w-sm">
          <Logo />
          <h1 className="mt-10 text-2xl font-bold tracking-tight text-navy-950">{title}</h1>
          <p className="mt-1.5 text-navy-500">{subtitle}</p>
          <div className="mt-8">{children}</div>
          <p className="mt-8 text-center text-sm text-navy-600">{footer}</p>
        </div>
      </div>
      <div className="relative hidden overflow-hidden bg-navy-950 lg:block">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(56,189,248,0.25),transparent_55%),radial-gradient(ellipse_at_bottom_left,rgba(29,78,216,0.45),transparent_55%)]" />
        <div className="absolute inset-0 opacity-[0.07] [background-image:linear-gradient(white_1px,transparent_1px),linear-gradient(90deg,white_1px,transparent_1px)] [background-size:48px_48px]" />
        <div className="relative flex h-full flex-col justify-end p-12 text-white">
          <p className="max-w-md text-3xl font-bold leading-snug">“Know where you will park before you leave home.”</p>
          <p className="mt-4 max-w-md text-navy-300">Live availability, guaranteed bookings and AI-assisted parking management.</p>
        </div>
      </div>
    </div>
  )
}

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const [form, setForm] = useState({ email: '', password: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [loading, setLoading] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    const errs = {}
    if (!EMAIL_RE.test(form.email.trim())) errs.email = 'Enter a valid e-mail address'
    if (!form.password) errs.password = 'Enter your password'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setLoading(true)
    setServerError(null)
    try {
      const user = await login(form.email.trim(), form.password)
      toast.success(`Welcome back, ${user.full_name.split(' ')[0]}!`)
      const from = location.state?.from?.pathname
      navigate(from || (user.role === 'ADMIN' ? '/admin' : '/parkings'), { replace: true })
    } catch (err) {
      setServerError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell
      title="Log in"
      subtitle="Welcome back. Enter your details to continue."
      footer={<>No account yet? <Link to="/register" state={location.state} className="font-semibold text-brand hover:underline">Create one</Link></>}
    >
      <form onSubmit={submit} noValidate className="space-y-4">
        <Input label="E-mail" type="email" autoComplete="email" icon={Mail} value={form.email} error={errors.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <Input label="Password" type="password" autoComplete="current-password" icon={Lock} value={form.password} error={errors.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <InlineError>{serverError}</InlineError>
        <Button type="submit" size="lg" className="w-full" icon={LogIn} loading={loading}>Log in</Button>
      </form>
    </AuthShell>
  )
}

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [loading, setLoading] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    const errs = {}
    if (form.full_name.trim().length < 2) errs.full_name = 'Enter your full name'
    if (!EMAIL_RE.test(form.email.trim())) errs.email = 'Enter a valid e-mail address'
    if (form.phone && !/^\+?[0-9 ()-]{6,20}$/.test(form.phone.trim())) errs.phone = 'Enter a valid phone number'
    const pw = passwordProblem(form.password)
    if (pw) errs.password = pw
    if (form.confirm !== form.password) errs.confirm = 'Passwords do not match'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setLoading(true)
    setServerError(null)
    try {
      const { confirm: _confirm, ...payload } = form
      const user = await register({ ...payload, email: payload.email.trim(), phone: payload.phone.trim() || null })
      toast.success(`Account created. Welcome, ${user.full_name.split(' ')[0]}!`)
      navigate(location.state?.from?.pathname || '/parkings', { replace: true })
    } catch (err) {
      setServerError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell
      title="Create your account"
      subtitle="Book parking spaces and follow your reservations."
      footer={<>Already registered? <Link to="/login" state={location.state} className="font-semibold text-brand hover:underline">Log in</Link></>}
    >
      <form onSubmit={submit} noValidate className="space-y-4">
        <Input label="Full name" autoComplete="name" icon={User} value={form.full_name} error={errors.full_name} onChange={set('full_name')} />
        <Input label="E-mail" type="email" autoComplete="email" icon={Mail} value={form.email} error={errors.email} onChange={set('email')} />
        <Input label="Phone (optional)" type="tel" autoComplete="tel" icon={Phone} value={form.phone} error={errors.phone} onChange={set('phone')} />
        <Input label="Password" type="password" autoComplete="new-password" icon={Lock} value={form.password}
          error={errors.password} hint="At least 8 characters, with a letter and a digit." onChange={set('password')} />
        <Input label="Confirm password" type="password" autoComplete="new-password" icon={Lock} value={form.confirm} error={errors.confirm} onChange={set('confirm')} />
        <InlineError>{serverError}</InlineError>
        <Button type="submit" size="lg" className="w-full" icon={UserPlus} loading={loading}>Create account</Button>
      </form>
    </AuthShell>
  )
}
