import { useEffect, useState } from 'react'
import { MapContainer, Marker, TileLayer, useMapEvents } from 'react-leaflet'
import L from 'leaflet'
import { Save } from 'lucide-react'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import { Input } from '../ui/Field'
import { InlineError } from '../ui/States'
import { DEFAULT_CENTER } from '../parking/ParkingMap'
import { shortTime } from '../../utils/datetime'

const EMPTY = {
  name: '', description: '', address: '', city: 'Monastir', latitude: DEFAULT_CENTER[0], longitude: DEFAULT_CENTER[1],
  hourly_rate: '1.00', is_24h: false, opening_time: '07:00', closing_time: '22:00', image_url: '', is_active: true,
}

const pin = L.divIcon({
  className: '',
  iconSize: [0, 0],
  html: '<div style="position:absolute;transform:translate(-50%,-100%);width:22px;height:22px;border-radius:50% 50% 50% 0;rotate:-45deg;background:#0b1f4b;border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35)"></div>',
})

function ClickToPlace({ onPick }) {
  useMapEvents({ click: (e) => onPick(e.latlng) })
  return null
}

/** Client-side checks mirroring the API (the API remains the authority). */
export function validateLocation(f) {
  const e = {}
  if (f.name.trim().length < 2) e.name = 'At least 2 characters'
  if (f.address.trim().length < 3) e.address = 'At least 3 characters'
  if (f.city.trim().length < 2) e.city = 'Required'
  const lat = Number(f.latitude), lng = Number(f.longitude)
  if (!Number.isFinite(lat) || lat < -90 || lat > 90) e.latitude = 'Between -90 and 90'
  if (!Number.isFinite(lng) || lng < -180 || lng > 180) e.longitude = 'Between -180 and 180'
  const rate = Number(f.hourly_rate)
  if (!/^\d+(\.\d{1,2})?$/.test(String(f.hourly_rate)) || rate > 1000) e.hourly_rate = 'A price such as 1.50 (max 1000)'
  if (!f.is_24h) {
    if (!f.opening_time || !f.closing_time) e.closing_time = 'Opening and closing times are required'
    else if (f.closing_time <= f.opening_time) e.closing_time = 'Must be after the opening time'
  }
  return e
}

export default function LocationFormDialog({ open, location, onClose, onSave }) {
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open) return
    setErrors({})
    setServerError(null)
    setForm(
      location
        ? {
            ...EMPTY,
            ...location,
            description: location.description ?? '',
            image_url: location.image_url ?? '',
            opening_time: shortTime(location.opening_time) || '07:00',
            closing_time: shortTime(location.closing_time) || '22:00',
          }
        : EMPTY,
    )
  }, [open, location])

  const set = (k) => (e) => {
    const v = e.target.type === 'checkbox' ? e.target.checked : e.target.value
    setForm((f) => ({ ...f, [k]: v }))
    // the message disappears once the field is edited; it is re-checked on submit
    setErrors(({ [k]: _drop, ...rest }) => rest)
  }

  const submit = async (e) => {
    e?.preventDefault()
    const errs = validateLocation(form)
    setErrors(errs)
    if (Object.keys(errs).length) return
    const payload = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      address: form.address.trim(),
      city: form.city.trim(),
      latitude: Number(form.latitude),
      longitude: Number(form.longitude),
      hourly_rate: Number(form.hourly_rate).toFixed(2),
      is_24h: form.is_24h,
      opening_time: form.is_24h ? null : form.opening_time,
      closing_time: form.is_24h ? null : form.closing_time,
      image_url: form.image_url.trim() || null,
      is_active: form.is_active,
    }
    setSaving(true)
    setServerError(null)
    try {
      await onSave(payload)
    } catch (err) {
      setServerError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const position = [Number(form.latitude) || DEFAULT_CENTER[0], Number(form.longitude) || DEFAULT_CENTER[1]]
  return (
    <Modal
      open={open}
      onClose={onClose}
      size="lg"
      title={location ? `Edit ${location.name}` : 'New parking location'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button icon={Save} loading={saving} onClick={submit}>{location ? 'Save changes' : 'Create location'}</Button>
        </>
      }
    >
      <form onSubmit={submit} noValidate className="grid gap-4 sm:grid-cols-2">
        <Input className="sm:col-span-2" label="Name" value={form.name} error={errors.name} onChange={set('name')} />
        <Input className="sm:col-span-2" label="Address" value={form.address} error={errors.address} onChange={set('address')} />
        <Input label="City" value={form.city} error={errors.city} onChange={set('city')} />
        <Input label="Hourly rate (TND)" inputMode="decimal" value={form.hourly_rate} error={errors.hourly_rate} onChange={set('hourly_rate')} />
        <div className="sm:col-span-2">
          <p className="mb-1.5 text-sm font-medium text-navy-800">Position <span className="font-normal text-navy-500">— click on the map or type the coordinates</span></p>
          <div className="h-48 overflow-hidden rounded-lg ring-1 ring-navy-200">
            {open && (
              <MapContainer center={position} zoom={14} className="size-full">
                <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                <ClickToPlace onPick={({ lat, lng }) => setForm((f) => ({ ...f, latitude: lat.toFixed(6), longitude: lng.toFixed(6) }))} />
                <Marker position={position} icon={pin} />
              </MapContainer>
            )}
          </div>
        </div>
        <Input label="Latitude" inputMode="decimal" value={form.latitude} error={errors.latitude} onChange={set('latitude')} />
        <Input label="Longitude" inputMode="decimal" value={form.longitude} error={errors.longitude} onChange={set('longitude')} />
        <label className="flex items-center gap-2 text-sm font-medium text-navy-800 sm:col-span-2">
          <input type="checkbox" className="size-4 accent-brand" checked={form.is_24h} onChange={set('is_24h')} /> Open 24 hours a day
        </label>
        {!form.is_24h && (
          <>
            <Input label="Opening time" type="time" value={form.opening_time} onChange={set('opening_time')} />
            <Input label="Closing time" type="time" value={form.closing_time} error={errors.closing_time} onChange={set('closing_time')} />
          </>
        )}
        <Input className="sm:col-span-2" label="Description (optional)" value={form.description} onChange={set('description')} />
        <label className="flex items-center gap-2 text-sm font-medium text-navy-800 sm:col-span-2">
          <input type="checkbox" className="size-4 accent-brand" checked={form.is_active} onChange={set('is_active')} />
          Active (visible to clients and bookable)
        </label>
        <div className="sm:col-span-2"><InlineError>{serverError}</InlineError></div>
        <button type="submit" hidden />
      </form>
    </Modal>
  )
}
