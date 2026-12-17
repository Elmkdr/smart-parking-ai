import { shortTime } from './datetime'

const money = new Intl.NumberFormat('fr-TN', { style: 'currency', currency: 'TND', minimumFractionDigits: 2 })
export const formatMoney = (value) => money.format(Number(value ?? 0))

export const formatPercent = (rate, digits = 0) => `${(Number(rate ?? 0) * 100).toFixed(digits)}%`

export const formatDistance = (km) =>
  km == null ? '' : km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1)} km`

export function openingHours(location) {
  return location.is_24h ? 'Open 24/7' : `${shortTime(location.opening_time)} – ${shortTime(location.closing_time)}`
}

export const SPACE_TYPE_LABELS = {
  STANDARD: 'Standard',
  PMR: 'Reduced mobility',
  EV: 'EV charging',
  MOTO: 'Motorcycle',
}

export const VEHICLE_TYPE_LABELS = {
  CAR: 'Car',
  MOTORCYCLE: 'Motorcycle',
  VAN: 'Van',
  EV: 'Electric vehicle',
}

export const RESERVATION_STATUS = {
  PENDING: { label: 'Pending', tone: 'amber' },
  CONFIRMED: { label: 'Confirmed', tone: 'blue' },
  ACTIVE: { label: 'In progress', tone: 'green' },
  COMPLETED: { label: 'Completed', tone: 'slate' },
  CANCELLED: { label: 'Cancelled', tone: 'red' },
}

/** Availability level of a location, for colour coding. */
export function availabilityLevel(availability) {
  const { total_spaces: total, free_spaces: free } = availability
  if (!total || free === 0) return 'full'
  const ratio = free / total
  if (ratio < 0.15) return 'low'
  return 'good'
}
