import { Link } from 'react-router-dom'
import { CalendarDays, Car, MapPin, XCircle } from 'lucide-react'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import { formatDate, formatDayLabel, formatDuration, formatTime } from '../../utils/datetime'
import { formatMoney, RESERVATION_STATUS } from '../../utils/format'

export function StatusBadge({ status }) {
  const { label, tone } = RESERVATION_STATUS[status] ?? { label: status, tone: 'slate' }
  return <Badge tone={tone}>{label}</Badge>
}

/** Clients may cancel before arrival only (the API enforces the same rule). */
export const canCancel = (r) => ['PENDING', 'CONFIRMED'].includes(r.status)

export default function ReservationCard({ reservation: r, onCancel }) {
  const duration = new Date(r.end_time) - new Date(r.start_time)
  return (
    <article className="flex flex-col gap-4 rounded-2xl border border-navy-100 bg-white p-4 shadow-card sm:flex-row sm:items-center">
      <div className="flex shrink-0 flex-col items-center justify-center rounded-xl bg-navy-50 px-4 py-3 text-center sm:w-24">
        <span className="text-xs font-semibold uppercase text-navy-500">{formatDayLabel(r.start_time)}</span>
        <span className="text-2xl font-bold text-navy-950">{formatTime(r.start_time)}</span>
        <span className="text-xs text-navy-500">{formatDuration(duration)}</span>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <Link to={`/parkings/${r.location.id}`} className="truncate font-semibold text-navy-950 hover:text-brand">
            {r.location.name}
          </Link>
          <StatusBadge status={r.status} />
        </div>
        <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-navy-600">
          <span className="inline-flex items-center gap-1"><MapPin className="size-3.5" /> Space {r.space.code}</span>
          <span className="inline-flex items-center gap-1"><CalendarDays className="size-3.5" /> {formatDate(r.start_time)}, {formatTime(r.start_time)}–{formatTime(r.end_time)}</span>
          {r.vehicle_plate && <span className="inline-flex items-center gap-1"><Car className="size-3.5" /> {r.vehicle_plate}</span>}
        </div>
        <p className="mt-1 text-xs text-navy-400">Booking #{r.id}</p>
      </div>
      <div className="flex items-center justify-between gap-3 sm:flex-col sm:items-end">
        <span className="text-lg font-bold text-navy-950">{formatMoney(r.total_price)}</span>
        {onCancel && canCancel(r) && (
          <Button variant="danger-ghost" size="sm" icon={XCircle} onClick={() => onCancel(r)}>
            Cancel
          </Button>
        )}
      </div>
    </article>
  )
}
