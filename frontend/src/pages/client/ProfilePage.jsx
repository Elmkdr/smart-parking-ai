import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { Car, KeyRound, Pencil, Plus, Save, Trash2, UserRound } from 'lucide-react'
import PageHeader from '../../components/ui/PageHeader'
import Button from '../../components/ui/Button'
import Badge from '../../components/ui/Badge'
import Card, { CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import Modal, { ConfirmDialog } from '../../components/ui/Modal'
import { EmptyState, ErrorState, InlineError } from '../../components/ui/States'
import { usersApi, vehiclesApi } from '../../api/endpoints'
import { useAsync } from '../../hooks/useAsync'
import { useAuth } from '../../context/AuthContext'
import { useToast } from '../../context/ToastContext'
import { formatDate } from '../../utils/datetime'
import { VEHICLE_TYPE_LABELS } from '../../utils/format'
import { passwordProblem } from '../public/AuthPages'

function ProfileForm() {
  const { user, setUser } = useAuth()
  const toast = useToast()
  const [form, setForm] = useState({ full_name: user.full_name, phone: user.phone ?? '' })
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const dirty = form.full_name !== user.full_name || form.phone !== (user.phone ?? '')

  const submit = async (e) => {
    e.preventDefault()
    if (form.full_name.trim().length < 2) return setError('Enter your full name')
    setSaving(true)
    setError(null)
    try {
      setUser(await usersApi.updateMe({ full_name: form.full_name.trim(), phone: form.phone.trim() || null }))
      toast.success('Profile updated.')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <CardHeader title="Personal information" icon={UserRound} subtitle={`Member since ${formatDate(user.created_at)}`} />
      <form onSubmit={submit} className="space-y-4 px-5 py-4">
        <Input label="E-mail" value={user.email} disabled hint="Your e-mail is your login and cannot be changed." />
        <Input label="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        <Input label="Phone" type="tel" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        <InlineError>{error}</InlineError>
        <div className="flex justify-end">
          <Button type="submit" icon={Save} loading={saving} disabled={!dirty}>Save changes</Button>
        </div>
      </form>
    </Card>
  )
}

function PasswordForm() {
  const toast = useToast()
  const empty = { current: '', next: '', confirm: '' }
  const [form, setForm] = useState(empty)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [saving, setSaving] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    const errs = {}
    if (!form.current) errs.current = 'Enter your current password'
    const p = passwordProblem(form.next)
    if (p) errs.next = p
    if (form.confirm !== form.next) errs.confirm = 'Passwords do not match'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    setServerError(null)
    try {
      await usersApi.changePassword(form.current, form.next)
      setForm(empty)
      toast.success('Password changed.')
    } catch (err) {
      setServerError(err.message)
    } finally {
      setSaving(false)
    }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <Card>
      <CardHeader title="Password" icon={KeyRound} subtitle="Use at least 8 characters with a letter and a digit." />
      <form onSubmit={submit} noValidate className="space-y-4 px-5 py-4">
        <Input label="Current password" type="password" autoComplete="current-password" value={form.current} error={errors.current} onChange={set('current')} />
        <Input label="New password" type="password" autoComplete="new-password" value={form.next} error={errors.next} onChange={set('next')} />
        <Input label="Confirm new password" type="password" autoComplete="new-password" value={form.confirm} error={errors.confirm} onChange={set('confirm')} />
        <InlineError>{serverError}</InlineError>
        <div className="flex justify-end">
          <Button type="submit" variant="dark" icon={KeyRound} loading={saving}>Change password</Button>
        </div>
      </form>
    </Card>
  )
}

const PLATE_RE = /^[A-Za-z0-9][A-Za-z0-9 -]{1,18}[A-Za-z0-9]$/
const EMPTY_VEHICLE = { plate_number: '', brand: '', model: '', color: '', vehicle_type: 'CAR' }

function VehicleDialog({ open, vehicle, onClose, onSaved }) {
  const toast = useToast()
  const [form, setForm] = useState(EMPTY_VEHICLE)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    if (open) {
      setForm(vehicle ? { ...EMPTY_VEHICLE, ...Object.fromEntries(Object.entries(vehicle).map(([k, v]) => [k, v ?? ''])) } : EMPTY_VEHICLE)
      setError(null)
    }
  }, [open, vehicle])

  const save = async (e) => {
    e?.preventDefault()
    if (!PLATE_RE.test(form.plate_number.trim())) return setError('Plate number: 3–20 letters, digits, spaces or dashes.')
    setSaving(true)
    setError(null)
    const payload = {
      plate_number: form.plate_number.trim(),
      brand: form.brand.trim() || null,
      model: form.model.trim() || null,
      color: form.color.trim() || null,
      vehicle_type: form.vehicle_type,
    }
    try {
      if (vehicle) await vehiclesApi.update(vehicle.id, payload)
      else await vehiclesApi.create(payload)
      toast.success(vehicle ? 'Vehicle updated.' : 'Vehicle added.')
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={vehicle ? 'Edit vehicle' : 'Add a vehicle'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button onClick={save} loading={saving} icon={Save}>Save</Button>
        </>
      }
    >
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Input className="sm:col-span-2" label="Plate number" placeholder="e.g. 123 TUN 4567" value={form.plate_number} onChange={set('plate_number')} />
        <Input label="Brand" value={form.brand} onChange={set('brand')} />
        <Input label="Model" value={form.model} onChange={set('model')} />
        <Input label="Colour" value={form.color} onChange={set('color')} />
        <Select label="Type" value={form.vehicle_type} onChange={set('vehicle_type')}>
          {Object.entries(VEHICLE_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <div className="sm:col-span-2"><InlineError>{error}</InlineError></div>
        <button type="submit" hidden />
      </form>
    </Modal>
  )
}

function Vehicles() {
  const toast = useToast()
  const { data, error, loading, reload } = useAsync(() => vehiclesApi.list(), [])
  const [editing, setEditing] = useState(undefined) // undefined: closed, null: new, object: edit
  const [deleting, setDeleting] = useState(null)
  const [busy, setBusy] = useState(false)

  const remove = async () => {
    setBusy(true)
    try {
      await vehiclesApi.remove(deleting.id)
      toast.success('Vehicle removed.')
      setDeleting(null)
      reload({ silent: true })
    } catch (err) {
      toast.error(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card id="vehicles">
      <CardHeader title="My vehicles" icon={Car} subtitle="Attach a vehicle to your bookings." action={<Button size="sm" icon={Plus} onClick={() => setEditing(null)}>Add</Button>} />
      {error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : loading && !data ? (
        <div className="space-y-2 p-5">{[0, 1].map((i) => <div key={i} className="h-14 animate-pulse rounded-lg bg-navy-50" />)}</div>
      ) : data.length === 0 ? (
        <EmptyState icon={Car} title="No vehicle yet" description="Add your car to speed up your bookings." />
      ) : (
        <ul className="divide-y divide-navy-100">
          {data.map((v) => (
            <li key={v.id} className="flex items-center gap-4 px-5 py-3">
              <span className="rounded-md border-2 border-navy-900 px-2 py-0.5 font-mono text-sm font-bold tracking-wide text-navy-950">{v.plate_number}</span>
              <div className="min-w-0 flex-1 text-sm">
                <p className="truncate font-medium text-navy-900">{[v.brand, v.model].filter(Boolean).join(' ') || 'Vehicle'}</p>
                <p className="text-navy-500">{[VEHICLE_TYPE_LABELS[v.vehicle_type], v.color].filter(Boolean).join(' · ')}</p>
              </div>
              <Badge tone="slate" className="hidden sm:inline-flex">{VEHICLE_TYPE_LABELS[v.vehicle_type]}</Badge>
              <button onClick={() => setEditing(v)} className="rounded-md p-2 text-navy-500 hover:bg-navy-50 hover:text-navy-900" aria-label={`Edit ${v.plate_number}`}><Pencil className="size-4" /></button>
              <button onClick={() => setDeleting(v)} className="rounded-md p-2 text-red-600 hover:bg-red-50" aria-label={`Delete ${v.plate_number}`}><Trash2 className="size-4" /></button>
            </li>
          ))}
        </ul>
      )}
      <VehicleDialog open={editing !== undefined} vehicle={editing} onClose={() => setEditing(undefined)} onSaved={() => { setEditing(undefined); reload({ silent: true }) }} />
      <ConfirmDialog
        open={!!deleting}
        onClose={() => !busy && setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        danger
        title="Remove this vehicle?"
        confirmLabel="Remove"
        message={deleting && `${deleting.plate_number} will be removed from your account. Past bookings are kept.`}
      />
    </Card>
  )
}

export default function ProfilePage() {
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) setTimeout(() => document.querySelector(hash)?.scrollIntoView({ behavior: 'smooth' }), 100)
  }, [hash])
  return (
    <>
      <PageHeader eyebrow="Account" title="Profile & vehicles" subtitle="Manage your personal details, password and vehicles." />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <ProfileForm />
          <PasswordForm />
        </div>
        <Vehicles />
      </div>
    </>
  )
}
